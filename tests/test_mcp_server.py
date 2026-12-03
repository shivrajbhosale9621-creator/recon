"""MCP server tests: tool registration and tool behavior.

Run: python tests/test_mcp_server.py   (needs requirements.txt, mcp SDK v2)
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from mcp.server.mcpserver.exceptions import ToolError

import mcp_server


def test_tools_registered_with_schemas():
    tools = asyncio.run(mcp_server.mcp.list_tools())
    by_name = {t.name: t for t in tools}
    assert set(by_name) == {"check_action", "get_rule"}, by_name
    assert by_name["check_action"].input_schema["required"] == ["request"]
    assert by_name["get_rule"].input_schema["required"] == ["topic"]


def test_check_action_maya_flags():
    result = mcp_server.check_action(
        "How do I release on Friday? Can I just merge to main?", "2026-12-04"
    )
    assert result.verdict == "flag", result
    assert "sign-off" in result.reason.lower(), result


def test_check_action_blank_request_is_tool_error():
    try:
        mcp_server.check_action("   ")
    except ToolError as exc:
        assert "blank" in str(exc)
    else:
        raise AssertionError("blank request should raise ToolError")


def test_check_action_invalid_today_is_tool_error():
    try:
        mcp_server.check_action("Release on Tuesday", "not-a-date")
    except ToolError as exc:
        assert "ISO date" in str(exc)
    else:
        raise AssertionError("invalid today should raise ToolError")


def test_get_rule_rejects_path_traversal():
    result = mcp_server.get_rule("../README")
    assert "Available topics" in result
    assert "agent harness that keeps AI use aligned" not in result


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"{len(tests)} tests passed.")
