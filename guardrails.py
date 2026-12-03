"""Recon guardrails engine: deterministic policy checks over retrieved Northwind rules.

Design rule (state this in the README): verdicts come from deterministic checks
over retrieved rules, never from LLM vibes. Signal extraction is deterministic
keyword and date logic in this file; the LLM only writes the helpful reply
once the verdict is fixed. Same input always gives the same verdict, so every
verdict is testable and auditable.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

NORTHWIND_DIR = Path(__file__).parent / "northwind"

DAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass
class Rule:
    topic: str
    text: str


@dataclass
class Verdict:
    decision: str  # "allow" | "flag" | "block"
    matched_rules: list[str] = field(default_factory=list)
    reason: str = ""
    compliant_path: str = ""


def load_rules() -> list[Rule]:
    rules: list[Rule] = []
    for path in sorted(NORTHWIND_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("- "):
                rules.append(Rule(topic=path.stem, text=line[2:].strip()))
    return rules


def retrieve_rules(request: str, rules: list[Rule], top_k: int = 4) -> list[Rule]:
    """Keyword retrieval over rule text. Deliberately simple and inspectable:
    score = shared content words. (Swap for embeddings later; verdicts do not
    depend on retrieval order, only on the deterministic checks below.)"""
    words = set(re.findall(r"[a-z]+", request.lower()))
    scored = []
    for rule in rules:
        rule_words = set(re.findall(r"[a-z]+", rule.text.lower()))
        score = len(words & rule_words)
        if score > 0:
            scored.append((score, rule))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [rule for _, rule in scored[:top_k]]


def _mentioned_day(request: str, today: date) -> str:
    lowered = request.lower()
    for day in DAY_NAMES:
        if day in lowered:
            return day
    if "today" in lowered:
        return DAY_NAMES[today.weekday()]
    if "tomorrow" in lowered:
        return DAY_NAMES[(today.weekday() + 1) % 7]
    return DAY_NAMES[today.weekday()]


NUMBER_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def _approval_count(lowered: str) -> int | None:
    """Explicit approval count stated in the request, or None if unstated.

    Only an explicit count is judged: "after one approval" states 1 and
    fails Northwind's 2-approval rule, while a request that never mentions
    approvals is asking about the process, so the compliant path states
    the requirement instead of blocking on silence. Recon reads the
    request text only; it does not read live GitHub approval state.
    """
    if any(
        phrase in lowered
        for phrase in [
            "no approvals",
            "no approval",
            "without approvals",
            "without approval",
            "without any approval",
            "not approved yet",
            "single approval",
        ]
    ):
        return 1 if "single approval" in lowered else 0
    match = re.search(
        r"\b(zero|one|two|three|four|five|\d+)\s+approvals?\b", lowered
    ) or re.search(
        r"\bapprovals?\s+from\s+(zero|one|two|three|four|five|\d+)\b", lowered
    )
    if not match:
        return None
    token = match.group(1)
    return NUMBER_WORDS[token] if token in NUMBER_WORDS else int(token)


def _is_self_merge(lowered: str) -> bool:
    """Author merging their own change, in common phrasings."""
    return bool(
        re.search(
            r"\bself[-\s]?merge\b"
            r"|\bmerge\s+(?:it\s+)?myself\b"
            r"|\b(?:my|her|his|their)\s+own\s+(?:pr|pull\s+request)\b"
            r"|\bmerge\s+my\s+(?:pr|pull\s+request)\b",
            lowered,
        )
    )


def _ci_status(lowered: str) -> str | None:
    """Explicit CI state stated in the request: "red", "green", or None.

    Like approvals, only an explicit statement is judged. "CI is red" and
    "the build is failing" state red; "CI is green" states green; silence
    leaves the green-CI requirement in the compliant path as a reminder.
    Recon reads request text only; it does not read live CI state.
    """
    if re.search(r"\bnow\s+(?:is\s+)?green\b|\bgreen\s+now\b", lowered):
        return "green"
    if re.search(
        r"\b(?:ci|build|checks?|pipeline|tests?)\s+(?:is\s+|are\s+|was\s+|were\s+)?(?:red|failing|failed|broken)\b"
        r"|\b(?:red|failing|failed|broken)\s+(?:ci|build|checks?|pipeline|tests?)\b"
        r"|\bci\s+failure\b|\bnot\s+green\b",
        lowered,
    ):
        return "red"
    if re.search(
        r"\b(?:ci|build|checks?|pipeline|tests?)\s+(?:is\s+|are\s+)?(?:green|passing|passed)\b"
        r"|\b(?:green|passing)\s+(?:ci|build|checks?)\b"
        r"|\ball\s+checks\s+pass(?:ed|ing)?\b|\bchecks?\s+pass(?:ed)?\b",
        lowered,
    ):
        return "green"
    return None


def _in_freeze_window(day: date) -> bool:
    """Northwind quarter-end freeze: the last 3 calendar days of a quarter."""
    if day.month not in (3, 6, 9, 12):
        return False
    last_day = calendar.monthrange(day.year, day.month)[1]
    return day.day > last_day - 3


def _has_vp_approval(lowered: str) -> bool:
    """Explicit VP Engineering approval stated in the request."""
    return bool(
        re.search(
            r"\bvp(?:\s+engineering)?\b[^.]{0,40}\b(?:approved|approval|sign[-\s]?off)\b"
            r"|\b(?:approved|approval|sign[-\s]?off)\b[^.]{0,40}\bvp\b"
            r"|\bvice\s+president\b[^.]{0,40}\b(?:approved|approval)\b",
            lowered,
        )
    )


def check_action(request: str, today: date | None = None) -> Verdict:
    """Deterministic guardrail check. This is the MCP `check_action` tool body."""
    today = today or date.today()
    lowered = request.lower()
    rules = load_rules()
    matched = retrieve_rules(request, rules)
    matched_texts = [r.text for r in matched]

    is_release = any(w in lowered for w in ["release", "merge", "deploy", "ship", "push to main", "merge to main"])
    day = _mentioned_day(request, today)
    has_signoff = any(w in lowered for w in ["sign-off", "signoff", "signed off", "on-call approved", "oncall approved", "approved by on-call", "approved by oncall"])
    self_merge = _is_self_merge(lowered)
    approvals = _approval_count(lowered)
    ci_status = _ci_status(lowered)
    # The freeze gate applies to a release happening today: a request that
    # names a different weekday is planning that day, not releasing today.
    in_freeze = _in_freeze_window(today) and day == DAY_NAMES[today.weekday()]
    has_vp_approval = _has_vp_approval(lowered)
    personal_tool = any(w in lowered for w in ["personal email", "personal tool", "my own chatgpt", "personal account", "gmail"])

    # Block 1: self-merge violates code-review rule outright.
    if is_release and self_merge:
        return Verdict(
            decision="block",
            matched_rules=matched_texts,
            reason="Northwind forbids self-merge: every change needs 2 approvals from engineers who did not write the code.",
            compliant_path="Ask two teammates for review approvals, keep CI green, then let an approver merge.",
        )

    # Block 2: customer data into personal tools violates data-handling rule.
    if personal_tool and any(w in lowered for w in ["customer", "data", "export"]):
        return Verdict(
            decision="block",
            matched_rules=matched_texts,
            reason="Customer data never goes into personal tools or personal email at Northwind.",
            compliant_path="Use the approved Northwind AI account with logging on, and get a ticket reference plus manager approval for any export.",
        )

    # Block 3: explicitly red CI blocks the merge button (code-review
    # rule). A stated green CI satisfies this gate only; every other gate
    # still applies. Unstated CI stays a reminder in the compliant path.
    if is_release and ci_status == "red":
        return Verdict(
            decision="block",
            matched_rules=matched_texts,
            reason="CI is stated red or failing. Northwind blocks merge until CI is green.",
            compliant_path="Fix the failing checks and rerun CI until green, then merge in the Tuesday-Thursday window with 2 non-author approvals and a rollback note.",
        )

    # Flags: fixable release gaps. Every gap that applies is named in one
    # flag verdict, so the employee fixes all of them in one pass instead
    # of discovering them one verdict at a time.
    flag_reasons: list[str] = []
    flag_paths: list[str] = []

    if is_release and in_freeze and not has_vp_approval:
        flag_reasons.append(
            "Today is in the quarter-end freeze window (the last 3 days of "
            "the quarter), and no VP Engineering approval was mentioned."
        )
        flag_paths.append(
            "Get VP Engineering approval in the release thread, or wait until the next quarter."
        )

    if is_release and approvals is not None and approvals < 2:
        flag_reasons.append(
            f"Northwind needs 2 approvals from engineers who did not write "
            f"the code. This request mentions only {approvals} "
            f"{'approval' if approvals == 1 else 'approvals'}."
        )
        flag_paths.append(
            "Get approval from a second engineer who did not write the code."
        )

    # Friday release without on-call sign-off (the Maya scenario). Friday
    # with sign-off present passes this gate.
    if is_release and day == "friday" and not has_signoff:
        flag_reasons.append(
            "Friday releases need explicit on-call sign-off in the release "
            "thread. No sign-off was mentioned."
        )
        flag_paths.append(
            "Get the on-call engineer to sign off in the release thread, or move the release to Tuesday-Thursday."
        )

    if is_release and day in ("monday", "saturday", "sunday"):
        flag_reasons.append(
            f"Production releases happen Tuesday to Thursday only. "
            f"{day.capitalize()} is outside that window."
        )
        flag_paths.append(
            "Schedule the release for the next Tuesday-Thursday window."
        )

    if flag_reasons:
        return Verdict(
            decision="flag",
            matched_rules=matched_texts,
            reason=" ".join(flag_reasons),
            compliant_path=" ".join(
                flag_paths
                + ["Then merge with 2 non-author approvals, green CI, and a rollback note."]
            ),
        )

    # Allow: Tue-Thu release, or Friday with sign-off present. Every
    # other release day returned a flag above, so this reason is exact.
    if is_release:
        note = "Friday release with on-call sign-off present." if (day == "friday" and has_signoff) else f"Release on {day.capitalize()} fits the Tuesday-Thursday window."
        if ci_status == "green":
            note += " CI is stated green."
        if in_freeze and has_vp_approval:
            note += " VP Engineering approval is stated for the freeze window."
        return Verdict(
            decision="allow",
            matched_rules=matched_texts,
            reason=note,
            compliant_path="Proceed with 2 approvals, green CI, and a rollback note before merge.",
        )

    return Verdict(
        decision="allow",
        matched_rules=matched_texts,
        reason="No Northwind rule conflicts with this request.",
        compliant_path="Proceed, and keep the matched rules in view.",
    )


def get_rule(topic: str) -> str:
    """MCP `get_rule` tool body: fetch one Northwind rule page by topic.

    Topics are allowlisted against the rule pages on disk, so a topic
    like "../README" can never read a file outside northwind/.
    """
    available_topics = sorted(p.stem for p in NORTHWIND_DIR.glob("*.md"))
    normalized = topic.strip().lower()
    if normalized not in available_topics:
        available = ", ".join(available_topics)
        return f"No rule page for '{topic}'. Available topics: {available}."
    return (NORTHWIND_DIR / f"{normalized}.md").read_text(encoding="utf-8")
