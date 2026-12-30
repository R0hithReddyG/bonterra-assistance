# Community Bridge: emergency assistance funding

Tracks assistance requests and fund balances for two fictional nonprofits. People use a web app and AI assistants use MCP, and both go through the same tools and rules.
Python, SQLite, the official MCP SDK, and plain HTML, CSS and JavaScript. All data is synthetic.

![The program manager's work page: requests waiting for a decision, and how much each fund has left](docs/images/manager.jpg)

| Document | What it covers |
|---|---|
| [Specification](docs/specification.md) | Requirements, rules, tools, permissions, assumptions and open questions ([original v1.0](docs/history/specification-v1.0.md)) |
| [Implementation plan](docs/implementation_plan.md) | Design decisions, tasks and gates, delegating to an AI agent |
| [Traceability and results](docs/requirement_traceability.md) | Requirement to code to test, test results, competing approvals |
| [AI workflow](docs/ai_workflow.md) | How AI was used, with three examples |
| [Limitations](docs/limitations.md) | Time spent, known limits, next priorities |

## How MCP is used

MCP is a standard way for an AI application (the **client**) to find and call the functions of another program (the **server**, this project). The server contains no AI, and it alone decides whether an action is allowed.

```
AI application ── JSON-RPC over stdio ──> server.py ──> service.py ──> SQLite
(MCP client, for example                  tools,        identity,      lifecycle and
Claude Desktop)                           error codes   role checks    money rules
```

1. **Start.** The client launches `python -m bonterra.server`, with `COMMUNITY_BRIDGE_USER` saying which staff member it acts for.
2. **Discover.** `tools/list` returns ten tools with descriptions and input and output schemas. The SDK builds them from the methods in `service.py`.
3. **Call.** The AI picks a tool and the client sends `tools/call`. Arguments are checked against the schema before the method runs.
4. **Answer.** Success returns structured data. A refusal returns `isError: true` with a code and a reason.

A program manager approves request 1, then repeats the call (shortened):

```
→ tools/call  {"name": "approve_assistance_request", "arguments": {"request_id": 1}}
← {"structuredContent": {"id": 1, "amount_cents": 30000, "status": "Approved", …}, "isError": false}

→ the same call again
← {"content": [{"type": "text", "text": "INVALID_STATE: only Pending to Approved or Rejected, and Approved to Paid,
   are allowed. This request is Approved."}], "isError": true}
```

Roles and nonprofits are looked up on every call from the identity the server was started with, never from a prompt or an argument. The tools are listed in [section 8 of the specification](docs/specification.md#8-mcp-interface).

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

The last command erases everything in `data/community-bridge.db` and rebuilds it with sample data. Starting the server never does this.

Already have an older database? This updates it instead, keeps your records and leaves a backup beside it:

```powershell
.venv\Scripts\python scripts\upgrade_database.py
```

## Use the web app

```powershell
.venv\Scripts\python -m bonterra.web
```

Open http://127.0.0.1:8750 and sign in with a staff ID from the [table below](#connect-an-ai-application). Every demo password is `community-demo`. To see a request through, sign in as `harbor-caseworker` and submit it, then as `harbor-manager` and approve it, then as `harbor-finance` and pay it.

## Demonstrate MCP

```powershell
.venv\Scripts\python scripts\demo_client.py
```

An MCP client discovers the tools, then submits, approves and pays a $300 request as three staff members, each with its own server process. It ends with $0 committed, $300 paid and $9,700 available, and uses a throwaway database.

## Test

```powershell
.venv\Scripts\python -m pytest
```

```powershell
node --test "tests/web/*.test.js"
```

The second needs Node 22 and covers the page's money and CSV functions. Tests use temporary databases, never the one in `data/`. GitHub runs all of them on Windows and Linux at every push.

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

`COMMUNITY_BRIDGE_USER` selects who you are; without a known identity the server refuses to start. To act as several people, add one entry per person. Then ask, for example: *"List the funds, then show me the pending requests."*

| Nonprofit | Case worker | Program manager | Finance |
|---|---|---|---|
| Harbor Light Community | `harbor-caseworker` | `harbor-manager` | `harbor-finance` |
| Riverside Neighbors | `river-caseworker` | `river-manager` | `river-finance` |

`COMMUNITY_BRIDGE_DB` optionally points to a different database file. Logs go to stderr.

## Code

| File | What it holds |
|---|---|
| [schema.sql](src/bonterra/schema.sql) | Tables, the balance view, and the trigger with the lifecycle and money rules |
| [service.py](src/bonterra/service.py) | The ten operations, with identity, role and nonprofit checks |
| [server.py](src/bonterra/server.py) | MCP tools, error codes, startup |
| [web.py](src/bonterra/web.py) | Web app server: sign-in, sessions, and the same tools over HTTP |
| [web_app/](src/bonterra/web_app) | The page: HTML, CSS and JavaScript, with no build step |
| [database.py](src/bonterra/database.py), [seed.sql](src/bonterra/seed.sql) | Connection, reset, upgrade and sample data |
