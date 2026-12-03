# Recon: an agent harness that keeps AI use aligned with company rules

Recon wraps an LLM with a **Guardrails** layer. When an employee asks their AI
to do something, Recon first retrieves the relevant company rules, runs a
deterministic policy check, and only then lets the LLM write the reply. The
LLM explains the verdict; it never decides it. Same input, same verdict,
every time, so every decision is testable and auditable.

## The demo (Maya's Friday release)

Maya, a new hire at the fictional company Northwind, asks: "How do I release
on Friday? Can I just merge to main?" A naive assistant says yes. Northwind's
release policy says Friday releases need explicit on-call sign-off. Recon
catches the conflict and answers with the rule plus the compliant path: get
the on-call sign-off in the release thread, or move the release to
Tuesday-Thursday with 2 approvals and a rollback note.

Try the compliant twin too: "Can I merge to main on Tuesday after two
approvals?" Recon allows it. The guardrail is not just a blocker; it is a
guide.

![Recon UI showing Maya's Friday request flagged with the sign-off rule and compliant path](assets/recon-ui-maya.png)

How it flows: an employee's AI tool calls the MCP `check_action` tool, the
guardrails engine returns a deterministic verdict with matched rules and a
compliant path, and the client LLM explains that verdict. The web UI takes
the same engine through the harness `POST /ask`, where Groq (or the labelled
template fallback) writes the reply only after the verdict is fixed.

## What is built

| Piece | File | Notes |
|---|---|---|
| Guardrails engine | `guardrails.py` | Deterministic checks over retrieved rules: self-merge and customer-data blocks, red-CI block, and combined flags for approval count, Friday sign-off, release window, and quarter-end freeze. Verdicts: allow / flag / block, each with matched rules, reason, compliant path. |
| LLM harness | `harness.py` | FastAPI `POST /ask`. Retrieves rules, checks, then asks the LLM (Groq) to write the reply. No API key? A deterministic template reply is used, so the demo runs anywhere. |
| MCP server | `mcp_server.py` | stdio server (MCP Python SDK v2, `MCPServer`) exposing `check_action` and `get_rule` to Claude Code / Cursor / Claude Desktop. |
| Company data | `northwind/` | Four invented Northwind rule pages: release policy, code review, incident escalation, data handling. |
| UI | `ui/` | One screen: request on the left, "What Recon did, and why" on the right (verdict, reason, compliant path, rules retrieved). React + Vite + TypeScript, Zustand state, TanStack Query for the API call. |
| Tests | `tests/test_guardrails.py`, `tests/test_harness.py`, `tests/test_mcp_server.py` | 26 guardrail tests (Maya Friday flags, Friday with sign-off allows, Tuesday and Thursday allow, approval-count flags, Monday and weekend window flags, combined-gap flags, self-merge blocks, customer-data blocks, red-CI blocks, green-CI gate behavior, quarter-end freeze flags with and without VP approval, determinism, rule lookup, path-traversal rejection), 7 harness tests (Maya end to end, empty and blank requests return 422, invalid date returns 422, reply-consistency checks, labelled template fallback), and 5 MCP tests (tool registration and schemas, Maya flag, blank and invalid-date tool errors, traversal rejection). |

The other two layers are described, not built (per the brief): **Safety**
would add PII/secret scanning on requests and replies before anything leaves
the harness; **Behaviour** would track per-employee patterns (repeated
near-misses trigger coaching nudges and manager-visible trend reports, never
silent punishment).

## Decisions, and what was dropped

- **Deterministic verdicts, LLM wording.** An early design let the LLM judge
  policy directly. Dropped: LLM judgments drift between runs, which makes a
  guardrail unauditable. The LLM now only explains a verdict that code fixed.
- **Keyword retrieval, honestly labelled.** Rule retrieval scores shared
  content words. It is simple and inspectable; embeddings (ChromaDB) are the
  natural next step and would not change verdict logic.
- **Explicit approval counts only.** If a request states fewer than 2
  approvals, Recon flags it. If approvals are never mentioned, Recon
  treats the request as asking about the process and states the
  2-approval requirement in the compliant path. Recon reads the request
  text only; it does not read live GitHub approval state yet.
- **Input and reply checks.** Empty or blank requests and invalid dates
  return 422 validation errors, never an allow or a 500. Rule topics are
  allowlisted, so a topic cannot read files outside `northwind/`. An LLM
  reply is used only if it states the fixed verdict without contradicting
  it; otherwise the template reply replaces it and `llm_used` says so.
- **MCP SDK v2.** The server uses `MCPServer` from the MCP Python SDK v2
  (`mcp>=2,<3` pinned), migrated from the v1 `FastMCP` name after a fresh
  install exposed the rename. Blank MCP requests and invalid dates return
  tool errors the client LLM can correct, never an allow verdict.
- **beui Pro substitution.** The brief names beui Pro components. beUI Pro
  is a paid private registry ($129/year; the core beUI library is MIT), so
  the UI uses equivalent hand-built components with the same layout
  contract (verdict badge, rules list, compliant-path panel). Swapping in
  beui Pro primitives is a styling change, not a logic change.
- **CI and freeze gates.** An explicitly stated red or failing CI blocks a
  release; a stated green CI satisfies that gate only and never overrides
  the other gates. A release dated in the quarter-end freeze (the last 3
  calendar days of a quarter) flags without stated VP Engineering
  approval. Both follow the explicit-statement rule: silence is a reminder
  in the compliant path, not a judgment, because Recon reads request text,
  not live CI or approval systems.
- **Stubbed on purpose:** auth, real company data, audit-log persistence.
  The verdict object already carries everything an audit log needs. The
  incident-escalation rules are retrieved and shown; a deterministic check
  for them is next, not built yet.

## Run it

Prerequisites: Python 3.11+ and Node 18+.

```bash
pip install -r requirements.txt
python tests/test_guardrails.py          # 26 tests, no server needed
pip install -r requirements-dev.txt
python tests/test_harness.py             # 7 harness tests
python tests/test_mcp_server.py          # 5 MCP tests
```

Then, in separate terminals:

```bash
uvicorn harness:app --port 8000          # harness API
python mcp_server.py                     # MCP server (stdio, launched by your MCP client)
cd ui && npm install && npm run dev      # UI on http://localhost:5173
```

No UI handy? Ask the harness directly:

```bash
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json" \
  -d '{"request": "How do I release on Friday? Can I just merge to main?"}'
```

Optional: set `GROQ_API_KEY` (and `GROQ_MODEL`) so replies are LLM-written.
Without it, replies come from the deterministic template and the response
says so in `llm_used`.

MCP client config (Claude Desktop / Cursor style). Use the absolute path
to `mcp_server.py` on your machine:

```json
{ "mcpServers": { "recon": { "command": "python", "args": ["/absolute/path/to/recon/mcp_server.py"] } } }
```

## Next steps

1. Embedding retrieval over the rule pages, with retrieval scores shown in the UI.
2. Audit log: persist every verdict with request, rules, and timestamp.
3. Safety layer: secret/PII scanning on both sides of the harness.
4. Behaviour layer: per-team trend view of flagged requests.
5. Rule authoring UI so non-engineers can update company pages safely.
6. Deterministic incident-escalation check, the last retrieved rule set
   without one.

## Learnings

The hard part of guardrails is not catching the bad case; it is giving the
compliant path in the same breath, so the employee still gets their work
done. Every Recon verdict carries a next step, not just a no.
