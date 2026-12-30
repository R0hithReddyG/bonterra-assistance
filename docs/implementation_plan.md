# Implementation plan

This plan covered the rework from v1.3 to v2.0 of the [specification](specification.md). The edge-case review (v2.1), the rejection reason (v2.2) and the web app (v3.0) followed it.

## Design decisions

| Decision | Why |
|---|---|
| Money rules live in one SQL trigger; each action is one `UPDATE` | No gap between check and write, and no rollback code to get wrong |
| Balances are a view, not stored counters | Nothing to keep in sync |
| Service methods are registered directly as MCP tools | Each signature is written once, and `service.py` is tested without MCP |
| One override in `server.py` maps every failure to an error code | No tool can leak an internal error |
| The web app calls the MCP tools inside its own process | A rule cannot differ between people and AI clients |
| Plain JavaScript modules, no framework or build step | Four views and one form; nothing to install, and no packages to keep patched |
| Sessions in the database, not signed tokens | Signing out really ends the session |
| Small source files, no config, models or tools layers | More files would mostly hold imports |

## Tasks

| # | Task | Needs | Done when (gate) |
|---|---|---|---|
| 1 | Specification and plan | – | Every assignment requirement has an ID and an acceptance criterion |
| 2 | Schema, seed, reset, service; tests AC1–AC12, AC16 | 1 | Tests pass without importing MCP |
| 3 | Server, error codes, startup checks; tests AC13–AC15 | 2 | An MCP client calls all 9 tools; breaking each rule in a copy fails a test |
| 4 | Demo client; tests AC17, AC18 and a race between server processes | 3 | Full suite passes over stdio |
| 5 | README, traceability, AI workflow, limitations | 4 | README steps work from a clean copy |
| 6 | History, refused attempts, upgrade; tests AC24, AC29 | 5 | A copy of a real v2.1 database upgrades with equal balances |
| 7 | Sign-in and web server; tests AC25–AC28 | 6 | Breaking each security rule in a copy fails a test |
| 8 | The page | 7 | Every role's work done in a browser: light, dark, phone width, keyboard |

All gates passed; see the [results](requirement_traceability.md#results-2026-12-30).

## Delegating to an AI coding agent

- **Scope:** one task at a time, with the spec, its acceptance criteria and the files it may touch.
- **Off limits without a spec change first:** the triggers, the balance view and the identity lookup.
- **Review each diff:** Does every query filter by nonprofit? Is each check in the same statement as its write? Was anything added that nobody asked for?
- **Evidence over claims:** run the tests, and break the rule to see its test fail.
