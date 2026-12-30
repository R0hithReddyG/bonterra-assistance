# AI workflow

Claude Code wrote the specification, code, tests and documents, and ran the checks below. I directed it: I chose Python with SQL, had the code cut down, started each phase, supplied the edge-case list, and asked for the web app after client feedback. Prompts are quoted as typed.

## 1. Requirements: rules nobody needed

- **Prompt:** the assignment's "Create a specification before coding" section, plus "keep it as simple as possible".
- **AI suggestion:** [v1.0](history/specification-v1.0.md) said nobody may approve their own request, and added payment idempotency keys, reject reasons and a $1,000,000 cap.
- **Check and change:** each user has one role, so a case worker can never approve anything and the first rule could not trigger. The others are not in the assignment. All were removed, with reasons in the revision table.

## 2. Implementation: one copy of the money rules

- **Prompt:** "look at the code amd keep it as minimal as possible at the code end".
- **AI suggestion:** the rules were checked in Python and again in SQL triggers. Keep only the trigger, and make each action a single `UPDATE`.
- **Check and change:** accepted; the code went from 655 to 298 lines. The risk was losing protection against competing approvals, so the check was moved into Python as an experiment. The race test failed, and it passes with the real code.

## 3. Verification: a test that could not fail

- **Prompt:** "Start Phase 4", whose brief says to keep protocol output separate from logging.
- **AI suggestion:** a test that runs the real server and checks that stdout carries only protocol messages. It passed the first time.
- **Check and change:** with the server changed on purpose to print to stdout, the test **still passed**, because Python was buffering the stray text. The test now runs the server unbuffered, and the same break fails it.
- **It happened again in 3.0:** of 14 deliberate breaks to the new code, two passed unnoticed. The sign-out test had expired every session first, and the oversized message was also malformed. Both tests were fixed and now catch their break.
