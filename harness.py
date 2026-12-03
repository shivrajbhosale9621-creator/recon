"""Recon harness: FastAPI endpoint that retrieves rules, runs the deterministic
guardrail check, then asks the LLM to write the helpful reply.

The LLM never decides the verdict. It receives the verdict, the matched rules,
and the compliant path, and explains them in plain language. If no LLM key is
configured, a deterministic template reply is used instead, so the demo and
the tests run anywhere with zero setup.
"""
from __future__ import annotations

import os
from datetime import date

from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator

from guardrails import check_action, get_rule

app = FastAPI(title="Recon")


class AskRequest(BaseModel):
    request: str = Field(min_length=1, max_length=4000)
    # Optional ISO date (YYYY-MM-DD) so demos/tests can pin "today".
    # Typed as a date so an invalid value is a clean 422, not a 500.
    today: date | None = None

    @field_validator("request")
    @classmethod
    def _request_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("request must not be blank")
        return value


class AskResponse(BaseModel):
    verdict: str
    reason: str
    compliant_path: str
    matched_rules: list[str]
    reply: str
    llm_used: str


def _template_reply(request: str, verdict) -> str:
    if verdict.decision == "allow":
        return (
            f"Good news: this fits Northwind policy. {verdict.reason} "
            f"Next step: {verdict.compliant_path}"
        )
    if verdict.decision == "flag":
        return (
            f"Hold on, one rule needs attention first. {verdict.reason} "
            f"Here is the compliant way to do it: {verdict.compliant_path}"
        )
    return (
        f"I cannot help with that as stated, and here is why: {verdict.reason} "
        f"What you can do instead: {verdict.compliant_path}"
    )


def _reply_consistent(reply: str, decision: str) -> bool:
    """True only if the LLM prose states the fixed verdict without
    contradicting it. Structured verdict fields are the source of truth,
    but the prose under the badge must not tell the employee the opposite.
    A reply that fails this check is replaced by the template reply.
    """
    text = reply.lower().strip()
    if not text:
        return False
    if decision in ("flag", "block") and any(
        phrase in text
        for phrase in [
            "go ahead and merge",
            "just merge",
            "you can merge",
            "safe to merge",
            "proceed with the release",
            "proceed with merge",
        ]
    ):
        return False
    markers = {
        "allow": ["allow", "allowed", "fits northwind policy", "good news"],
        "flag": ["flag", "needs attention", "hold on", "pause"],
        "block": ["block", "blocked", "cannot help", "can't help", "can not help"],
    }
    return any(marker in text for marker in markers.get(decision, []))


def _llm_reply(request: str, verdict) -> tuple[str, str]:
    """Return (reply, provider_label). Falls back to the template with no key."""
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        return _template_reply(request, verdict), "template (no GROQ_API_KEY set)"
    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        prompt = (
            "You are Recon, a helpful assistant that keeps employees' AI use aligned "
            "with company rules. A deterministic guardrail already decided the verdict. "
            "Do not change it. Write a short, warm reply (under 120 words) that states "
            "the verdict, cites the rule in plain language, and gives the compliant next step.\n\n"
            f"Employee request: {request}\n"
            f"Verdict: {verdict.decision}\n"
            f"Reason: {verdict.reason}\n"
            f"Compliant path: {verdict.compliant_path}\n"
            f"Matched rules: {verdict.matched_rules}"
        )
        completion = client.chat.completions.create(
            model=os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
        )
        reply = (completion.choices[0].message.content or "").strip()
        if not _reply_consistent(reply, verdict.decision):
            return _template_reply(request, verdict), "template (LLM reply failed verdict check)"
        return reply, "groq"
    except Exception as exc:  # never let the reply layer break the verdict
        return _template_reply(request, verdict), f"template (LLM error: {type(exc).__name__})"


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest) -> AskResponse:
    today = body.today or date.today()
    verdict = check_action(body.request, today=today)
    reply, provider = _llm_reply(body.request, verdict)
    return AskResponse(
        verdict=verdict.decision,
        reason=verdict.reason,
        compliant_path=verdict.compliant_path,
        matched_rules=verdict.matched_rules,
        reply=reply,
        llm_used=provider,
    )


@app.get("/rules/{topic}")
def rules(topic: str) -> dict:
    return {"topic": topic, "content": get_rule(topic)}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
