# Implementation plan

Target: [specification.md](specification.md) v2.0. Working v1.3 code already existed, so this was a rework, not a fresh start.

## Design

```
MCP client ──stdio──> server.py ──> service.py ──> SQLite (schema.sql)
                      protocol,      identity, role,   constraints, balances,
                      error codes    nonprofit filter  lifecycle and money rules
```

| Decision | Why |
|---|---|
| Money rules live in one SQL trigger; each action is one `UPDATE` | Equivalent to `BEGIN IMMEDIATE` with separate steps, but there is no gap between check and write and no rollback code to get wrong. Already built, and proven by breaking it on purpose. |
| Balances are a view, not stored counters | Nothing to keep in sync |
| Service methods are registered directly as MCP tools | Each signature is written once. `service.py` does not import MCP, so it is tested without it. |
| One override in `server.py` maps every failure to an error code | No tool can leak an internal error |

```
src/bonterra/   database.py  schema.sql  seed.sql  service.py  server.py
scripts/        reset_database.py  demo_client.py
tests/          test_requests.py  test_funding.py  test_authorization.py  test_concurrency.py
                test_database.py  test_mcp.py  test_mcp_e2e.py
docs/           specification, plan, traceability, edge cases, AI workflow, limitations
```

**Smaller than the suggested structure, on purpose.** The logic is about 150 lines, so `config`, `models`, `schemas`, `auth`, three service files and three tool files would mostly hold imports. Seeding is part of reset, because seeding a filled database can only fail.

## Tasks

| # | Task | Needs | Done when (gate) |
|---|---|---|---|
| 1 | Specification and plan | – | Every assignment requirement has an ID and an acceptance criterion |
| 2 | `pyproject.toml`, schema, seed, reset, service; tests AC1–AC12, AC16 | 1 | Tests pass without importing MCP; Ruff is clean |
| 3 | Server: registration, error codes, startup checks; tests AC13–AC15. Break each rule once in a copy | 2 | An MCP client discovers and calls all 9 tools; every break is caught by a test |
| 4 | Demo client; tests AC17, AC18 and a race between server processes, over stdio | 3 | Full suite passes |
| 5 | README, traceability, AI workflow, limitations, time | 4 | README steps work from a clean copy of the folder |

All five gates passed. Actual results are in [requirement_traceability.md](requirement_traceability.md).

Task 2 carries over the v1.3 code and renames it to match v2.0. New behavior is only: participant search, nonprofit-level summary, the two error codes, indexes, and a second Riverside fund.

## Delegating to an AI coding agent

- **Scope:** one task at a time, with the spec, its acceptance criteria and the files it may touch.
- **Off limits without a spec change first:** the trigger, the balance view, and the identity lookup.
- **Review each diff:** Does every query filter by nonprofit? Is each check in the same statement as the write it protects? Is any money not an integer? Does it map to a requirement ID? Was anything added that nobody asked for?
- **Evidence over claims:** run the tests yourself, and break the rule to see its test fail.
