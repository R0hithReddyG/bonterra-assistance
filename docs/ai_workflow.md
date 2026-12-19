# AI workflow

Claude Code was used for the specification, code and tests. Prompts are quoted as typed.

## 1. Requirements: rules nobody needed

- **Prompt:** the assignment's "Create a specification before coding" section, plus "keep it as simple as possible".
- **AI suggestion:** [v1.0](history/specification-v1.0.md) included a rule that nobody may approve their own request (A4, AC14), payment idempotency keys, reject reasons and a $1,000,000 cap.
- **Check:** v1.0 also says each user has exactly one role, so a case worker can never approve anything. The rule could not trigger. The other three are not in the assignment.
- **Change:** the rule went in v1.1 and the rest in v1.3, each with its reason in the revision table. A payment happens once per request, so the request ID already makes a retry safe.

## 2. Implementation: one copy of the money rules

- **Prompt:** "look at the code amd keep it as minimal as possible at the code end".
- **AI suggestion:** the lifecycle and overspending rules were checked in Python and again in SQL triggers. Keep only the trigger, and make each action a single `UPDATE`.
- **Decision:** accepted. The code went from 655 to 298 lines, and no code path can skip the rules.
- **Check:** the risk was losing protection against competing approvals. With the trigger's funds check moved into Python, the race test fails. With the real code, exactly the affordable approvals succeed. SQLite's `EXPLAIN` output shows the write lock is taken first.

## 3. Verification: a test that could not fail

- **Prompt:** "Start Phase 4", whose brief says to keep protocol output separate from logging.
- **AI suggestion:** a test that runs the real server and checks that stdout carries only protocol messages. It passed the first time.
- **Check:** the server was changed on purpose to print its startup message to stdout. The test **still passed**.
- **Correction:** Python was holding the stray text in a buffer, where the test could not see it. The test now runs the server with `PYTHONUNBUFFERED=1`. The same break then fails the test, and the real server passes.
