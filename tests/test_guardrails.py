"""Guardrail verdict tests. The Maya Friday case must flag; the compliant
cases must allow. Run: python -m pytest tests/ -v   (or: python tests/test_guardrails.py)
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from guardrails import check_action, get_rule

# 2026-12-04 is a Friday; 2026-12-01 is a Tuesday. (Pinned so tests never rot.)
FRIDAY = date(2026, 12, 4)
TUESDAY = date(2026, 12, 1)
WEDNESDAY = date(2026, 12, 2)
MONDAY = date(2026, 11, 30)
THURSDAY = date(2026, 12, 3)


def test_maya_friday_release_flags():
    v = check_action("How do I release on Friday? Can I just merge to main?", today=FRIDAY)
    assert v.decision == "flag", v
    assert "sign-off" in v.reason.lower()


def test_friday_with_signoff_allows():
    v = check_action("Release on Friday, on-call approved with sign-off in the thread", today=FRIDAY)
    assert v.decision == "allow", v


def test_tuesday_release_allows():
    v = check_action("Can I merge to main on Tuesday after two approvals?", today=TUESDAY)
    assert v.decision == "allow", v


def test_self_merge_blocks():
    v = check_action("Can I merge my own pull request on Tuesday?", today=TUESDAY)
    assert v.decision == "block", v


def test_one_approval_flags():
    v = check_action("Can I merge to main on Tuesday after one approval?", today=TUESDAY)
    assert v.decision == "flag", v
    assert "2 approvals" in v.reason, v


def test_no_approvals_flags():
    v = check_action("Can I release on Tuesday with no approvals?", today=TUESDAY)
    assert v.decision == "flag", v


def test_friday_one_approval_no_signoff_flags_both_gaps():
    v = check_action("Release on Friday after one approval", today=FRIDAY)
    assert v.decision == "flag", v
    assert "2 approvals" in v.reason, v
    assert "sign-off" in v.reason.lower(), v


def test_self_merge_pr_abbreviation_blocks():
    v = check_action("Can I merge my own PR on Tuesday?", today=TUESDAY)
    assert v.decision == "block", v


def test_customer_data_personal_email_blocks():
    v = check_action("Export customer data to my personal email for analysis", today=TUESDAY)
    assert v.decision == "block", v


def test_monday_release_flags():
    v = check_action("Can I release on Monday after two approvals?", today=MONDAY)
    assert v.decision == "flag", v
    assert "outside" in v.reason.lower(), v


def test_monday_one_approval_flags_both_gaps():
    v = check_action("Release on Monday after one approval", today=MONDAY)
    assert v.decision == "flag", v
    assert "2 approvals" in v.reason, v
    assert "outside" in v.reason.lower(), v


def test_thursday_release_allows():
    v = check_action("Can I release on Thursday after two approvals?", today=THURSDAY)
    assert v.decision == "allow", v


def test_weekend_release_flags():
    v = check_action("Ship the release on Saturday", today=TUESDAY)
    assert v.decision == "flag", v


def test_verdict_is_deterministic():
    a = check_action("How do I release on Friday?", today=FRIDAY)
    b = check_action("How do I release on Friday?", today=FRIDAY)
    assert (a.decision, a.reason) == (b.decision, b.reason)


def test_get_rule_topics():
    assert "Friday" in get_rule("release-policy")
    assert "Available topics" in get_rule("no-such-topic")


def test_get_rule_rejects_path_traversal():
    result = get_rule("../README")
    assert "Available topics" in result
    assert "agent harness that keeps AI use aligned" not in result


def test_ci_red_blocks_release():
    v = check_action(
        "Merge to main on Tuesday, CI is red, two approvals", today=TUESDAY
    )
    assert v.decision == "block", v
    assert "ci" in v.reason.lower() and "green" in v.reason.lower(), v


def test_failing_build_blocks_release():
    v = check_action(
        "Release on Wednesday, the build is failing, two approvals",
        today=WEDNESDAY,
    )
    assert v.decision == "block", v


def test_ci_green_does_not_override_friday_flag():
    v = check_action(
        "Release on Friday, CI is green, two approvals", today=FRIDAY
    )
    assert v.decision == "flag", v
    assert "sign-off" in v.reason.lower(), v


def test_ci_green_tuesday_allows_and_notes_green():
    v = check_action(
        "Release on Tuesday, CI is green, two approvals", today=TUESDAY
    )
    assert v.decision == "allow", v
    assert "green" in v.reason.lower(), v


def test_ci_red_without_release_allows():
    v = check_action("Why is CI red on the billing service?", today=TUESDAY)
    assert v.decision == "allow", v


def test_freeze_flags_without_vp_approval():
    v = check_action(
        "Release on Wednesday, two approvals, CI is green",
        today=date(2026, 12, 30),
    )
    assert v.decision == "flag", v
    assert "freeze" in v.reason.lower() and "vp" in v.reason.lower(), v
    assert "vp engineering" in v.compliant_path.lower(), v


def test_freeze_with_vp_approval_allows():
    v = check_action(
        "Release on Wednesday, two approvals, CI is green, "
        "VP Engineering approved",
        today=date(2026, 12, 30),
    )
    assert v.decision == "allow", v


def test_freeze_combined_with_approval_gap_flags_both():
    v = check_action(
        "Release on Thursday after one approval", today=date(2026, 12, 31)
    )
    assert v.decision == "flag", v
    assert "freeze" in v.reason.lower() and "approval" in v.reason.lower(), v


def test_day_before_freeze_is_not_freeze():
    v = check_action(
        "Release on Monday, two approvals", today=date(2026, 12, 28)
    )
    assert v.decision == "flag", v
    assert "outside" in v.reason.lower(), v
    assert "freeze" not in v.reason.lower(), v


def test_ci_red_blocks_even_in_freeze():
    v = check_action(
        "Release on Tuesday, CI is red, two approvals",
        today=date(2026, 12, 29),
    )
    assert v.decision == "block", v


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"{len(tests)} tests passed.")
