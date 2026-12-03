"""Harness endpoint and reply-layer tests.

Run: python tests/test_harness.py   (needs requirements-dev.txt for httpx)
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi.testclient import TestClient

from harness import _reply_consistent, app

client = TestClient(app, raise_server_exceptions=False)


def test_maya_ask_flags():
    r = client.post(
        "/ask",
        json={
            "request": "How do I release on Friday? Can I just merge to main?",
            "today": "2026-12-04",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "flag", body
    assert "sign-off" in body["reason"].lower(), body
    assert body["llm_used"].startswith("template"), body


def test_empty_request_is_422():
    r = client.post("/ask", json={"request": "", "today": "2026-12-01"})
    assert r.status_code == 422, r.text


def test_blank_request_is_422():
    r = client.post("/ask", json={"request": "   ", "today": "2026-12-01"})
    assert r.status_code == 422, r.text


def test_invalid_today_is_422_not_500():
    r = client.post("/ask", json={"request": "Release on Tuesday", "today": "not-a-date"})
    assert r.status_code == 422, r.text


def test_reply_consistency_accepts_matching_verdicts():
    assert _reply_consistent("Flag: get the on-call sign-off first.", "flag")
    assert _reply_consistent("Blocked: self-merge is forbidden.", "block")
    assert _reply_consistent("Allowed: Tuesday fits the window.", "allow")


def test_reply_consistency_rejects_contradictions():
    assert not _reply_consistent("Go ahead and merge now.", "flag")
    assert not _reply_consistent("Flag: go ahead and merge anyway.", "flag")
    assert not _reply_consistent("", "allow")


def test_no_key_uses_labelled_template():
    old = os.environ.pop("GROQ_API_KEY", None)
    try:
        r = client.post(
            "/ask",
            json={"request": "Can I merge to main on Tuesday after two approvals?", "today": "2026-12-01"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["llm_used"] == "template (no GROQ_API_KEY set)", r.json()
    finally:
        if old is not None:
            os.environ["GROQ_API_KEY"] = old


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"{len(tests)} tests passed.")
