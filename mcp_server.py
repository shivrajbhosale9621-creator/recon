"""Recon MCP server (stdio). Exposes the guardrail as tools any MCP client
(Claude Code, Cursor, Claude Desktop) can call.

Tools:
- check_action(request, today?): deterministic verdict + matched rules + compliant path.
- get_rule(topic): one Northwind rule page (release-policy, code-review,
  incident-escalation, data-handling).

Run: python mcp_server.py   (requires: pip install -r requirements.txt)
Smoke test without an MCP client: python -c "from guardrails import check_action; print(check_action('Can I merge to main on Friday?'))"
"""
from __future__ import annotations

from datetime import date

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from guardrails import check_action as _check_action
from guardrails import get_rule as _get_rule

mcp = MCPServer("recon", version="0.1.0")


class CheckActionResult(BaseModel):
    """Structured tool output, so MCP clients receive the verdict as data,
    not only as JSON text to parse."""

    verdict: str
    reason: str
    compliant_path: str
    matched_rules: list[str]


@mcp.tool()
def check_action(request: str, today: str = "") -> CheckActionResult:
    """Check an employee AI request against Northwind rules. Returns a
    deterministic verdict (allow/flag/block), the matched rules, the reason,
    and the compliant path. `today` is an optional ISO date (YYYY-MM-DD)."""
    if not request.strip():
        raise ToolError("request must not be blank")
    try:
        pinned = date.fromisoformat(today) if today else date.today()
    except ValueError:
        raise ToolError(f"today must be an ISO date (YYYY-MM-DD), got '{today}'")
    verdict = _check_action(request, today=pinned)
    return CheckActionResult(
        verdict=verdict.decision,
        reason=verdict.reason,
        compliant_path=verdict.compliant_path,
        matched_rules=verdict.matched_rules,
    )


@mcp.tool()
def get_rule(topic: str) -> str:
    """Fetch one Northwind rule page by topic: release-policy, code-review,
    incident-escalation, or data-handling."""
    return _get_rule(topic)


if __name__ == "__main__":
    mcp.run()
