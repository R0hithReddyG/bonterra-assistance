# Community Bridge: emergency assistance funding over MCP

A headless MCP server that tracks assistance requests and fund balances for two fictional nonprofits.
Python, SQLite and the official MCP SDK. All data is synthetic.

| Document | What it covers |
|---|---|
| [Specification](docs/specification.md) | Requirements, rules, tools, security, open questions, revisions ([original v1.0](docs/history/specification-v1.0.md)) |
| [Implementation plan](docs/implementation_plan.md) | Design decisions, tasks and gates, delegating to an AI agent |
| [Requirement traceability](docs/requirement_traceability.md) | Requirement to code to test, actual results, competing approvals |
| [Edge cases](docs/edge_cases.md) | Each edge case, its test, and results per category |
| [AI workflow](docs/ai_workflow.md) | Three examples with evidence |
| [Limitations](docs/limitations.md) | Time spent, known limits, next priorities |

## How MCP is used

MCP (Model Context Protocol) is a standard way for an AI application to find and call the functions of another program. Here the AI application is the **client** and this project is the **server**. The server has no screen and contains no AI. It offers nine tools, and it alone decides whether an action is allowed.

```
AI application ── JSON-RPC over stdio ──> server.py ──> service.py ──> SQLite
(MCP client, for example                  tools,        identity,      lifecycle and
Claude Desktop)                           error codes   role checks    money rules
```

1. **Start.** The client launches `python -m bonterra.server` as its own process, with `COMMUNITY_BRIDGE_USER` saying which staff member it acts for. Messages travel over stdin and stdout, so logs go to stderr.
2. **Discover.** The client sends `tools/list`. Each tool comes back with a name, a description, and input and output schemas. The MCP SDK builds these from a method in `service.py`: its signature, return type and docstring. Nothing is written twice.
3. **Call.** The AI picks a tool from its description, and the client sends `tools/call`. The server checks the arguments against the schema before the method runs.
4. **Answer.** Success returns structured data that matches the output schema. A refusal returns `isError: true` with a code and a reason the AI can explain or act on.

A program manager approves request 1, then repeats the call (shortened):

```
→ tools/call  {"name": "approve_assistance_request", "arguments": {"request_id": 1}}
← {"structuredContent": {"id": 1, "amount_cents": 30000, "status": "Approved", …}, "isError": false}

→ the same call again
← {"content": [{"type": "text", "text": "INVALID_STATE: only Pending to Approved or Rejected, and Approved to Paid,
   are allowed. This request is Approved."}], "isError": true}
```

| Who | Tools |
|---|---|
| Any role (marked read-only) | `list_participants`, `list_funds`, `get_funding_summary`, `list_assistance_requests`, `get_assistance_request` |
| Case worker | `create_assistance_request` |
| Program manager | `approve_assistance_request`, `reject_assistance_request` |
| Finance | `record_payment` |

**The AI is not trusted.** No tool accepts a role, staff or nonprofit argument. The server looks those up on every call from the identity it was started with, so nothing in a prompt, an argument or a stored note can grant extra access.

Only MCP tools are used: no resources or prompts. Inputs, outputs and error codes are in [section 8 of the specification](docs/specification.md#8-mcp-interface). Section 11 describes a hosted version with OAuth, which is not built.

## Set up

Needs Python 3.12 or newer. In PowerShell, from this folder (on macOS or Linux use `python3.12` and `.venv/bin/python`):

```powershell
py -3.12 -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -e ".[dev]" -c requirements.txt
```

```powershell
.venv\Scripts\python scripts\reset_database.py
```

The last command erases everything in `data/community-bridge.db` and rebuilds it with sample data. Run it again any time to start over. Starting the server never does this.

## Demonstrate

```powershell
.venv\Scripts\python scripts\demo_client.py
```

An MCP client discovers the tools, then submits, approves and pays a $300 request as three staff members, each with its own server process. It ends with $0 committed, $300 paid and $9,700 available. It uses a throwaway database.

## Test

```powershell
.venv\Scripts\python -m pytest
```

Tests use temporary databases, never the one in `data/`.

## Connect an AI application

You do not start the server yourself; the MCP client does. Example configuration for Claude Desktop:

```json
{
  "mcpServers": {
    "community-bridge": {
      "command": "C:\\path\\to\\bonterra\\.venv\\Scripts\\python.exe",
      "args": ["-m", "bonterra.server"],
      "env": { "COMMUNITY_BRIDGE_USER": "harbor-manager" }
    }
  }
}
```

`COMMUNITY_BRIDGE_USER` selects who you are. Without a known identity the server refuses to start. To act as several people, add one entry per person, each with its own name. Then ask, for example: *"List the funds, then show me the pending requests."*

| Nonprofit | Case worker | Program manager | Finance |
|---|---|---|---|
| Harbor Light Community | `harbor-caseworker` | `harbor-manager` | `harbor-finance` |
| Riverside Neighbors | `river-caseworker` | `river-manager` | `river-finance` |

`COMMUNITY_BRIDGE_DB` optionally points to a different database file. Logs go to stderr.

## Code

| File | What it holds |
|---|---|
| [schema.sql](src/bonterra/schema.sql) | Tables, the balance view, and the trigger with the lifecycle and money rules |
| [service.py](src/bonterra/service.py) | The nine operations, with identity, role and nonprofit checks |
| [server.py](src/bonterra/server.py) | MCP tools, error codes, startup |
| [database.py](src/bonterra/database.py), [seed.sql](src/bonterra/seed.sql) | Connection, reset and sample data |
| [scripts/](scripts) | Database reset, and the demo MCP client |
| [tests/](tests) | One file per area: requests, funding, authorization, competing calls, database, and MCP (in memory and over stdio) |
