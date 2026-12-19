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

The last command deletes `data/community-bridge.db` and rebuilds it with sample data. Run it again any time to start over. Starting the server never does this.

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

## Run

An MCP client starts the server itself and talks to it over stdio. Example configuration for Claude Desktop:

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

`COMMUNITY_BRIDGE_USER` selects who you are. Without a known identity the server refuses to start.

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
