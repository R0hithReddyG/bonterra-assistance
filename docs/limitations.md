# Time, limitations and next steps

## Time spent, versions 1.0 to 2.1

| | |
|---|---|
| AI working time, from the session log | about 75 minutes |
| Human active time (reading, prompting, reviewing) | 1 to 2 hours, my estimate |

Versions 2.2 and 3.0 came later and are not counted here.

## Known limitations

- **The web app is for one computer.** It listens on 127.0.0.1 only and has no HTTPS. The demo passwords are public, and there is no screen to change one.
- **The pause after failed sign-ins** is kept in memory, so a restart clears it. Someone could also use it to keep a colleague out.
- **MCP identity is selected, not proven.** Whoever starts the MCP server chooses who they are. Section 11 of the specification has the production design.
- **The overspending guarantee relies on SQLite** allowing one writer at a time. Another database needs the fund row locked during approval.
- **A busy database fails after 5 seconds** with `INTERNAL_ERROR`. Nothing changes and a retry works.
- **A retried submission creates a second Pending request.** It reserves nothing, and a manager can reject it. The page blocks double clicks.
- **Lists are not paged,** and the page loads all of them every 10 seconds. History shows the latest 200 entries.
- **The page was checked by hand,** not by automated browser tests, and not with a screen reader.

## Deferred, in priority order

1. Settle the open questions with the business, especially Q2 (payment retries) and Q3 (duplicate submissions).
2. Hosting: HTTPS, single sign-on for people, OAuth for MCP, and a database built for many writers.
3. Automated browser tests, and a screen reader check.
4. Paging for lists.
5. An idempotency key on submission, if Q3 needs it.
