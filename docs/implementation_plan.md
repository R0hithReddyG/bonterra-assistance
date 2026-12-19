# Implementation plan

This plan covered the rework from v1.3 to v2.0 of the [specification](specification.md). The edge-case review that led to v2.1 followed it.

## Design decisions

| Decision | Why |
|---|---|
| Money rules live in one SQL trigger; each action is one `UPDATE` | No gap between check and write, and no rollback code to get wrong |
| Balances are a view, not stored counters | Nothing to keep in sync |
| Service methods are registered directly as MCP tools | Each signature is written once, and `service.py` is tested without MCP |
| One override in `server.py` maps every failure to an error code | No tool can leak an internal error |
| Five small source files, no config, models or tools layers | The logic is about 150 lines; more files would mostly hold imports |

## Tasks

| # | Task | Needs | Done when (gate) |
|---|---|---|---|
| 1 | Specification and plan | – | Every assignment requirement has an ID and an acceptance criterion |
| 2 | Schema, seed, reset, service; tests AC1–AC12, AC16 | 1 | Tests pass without importing MCP |
| 3 | Server, error codes, startup checks; tests AC13–AC15 | 2 | An MCP client calls all 9 tools; breaking each rule in a copy fails a test |
| 4 | Demo client; tests AC17, AC18 and a race between server processes | 3 | Full suite passes over stdio |
| 5 | README, traceability, AI workflow, limitations | 4 | README steps work from a clean copy |

All gates passed; see the [results](requirement_traceability.md#results-2026-12-20).

## Delegating to an AI coding agent

- **Scope:** one task at a time, with the spec, its acceptance criteria and the files it may touch.
- **Off limits without a spec change first:** the triggers, the balance view and the identity lookup.
- **Review each diff:** Does every query filter by nonprofit? Is each check in the same statement as its write? Was anything added that nobody asked for?
- **Evidence over claims:** run the tests, and break the rule to see its test fail.
