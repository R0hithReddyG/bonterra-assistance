# Time, limitations and next steps

## Time spent

| | |
|---|---|
| AI working time, from the session log | about 75 minutes |
| Human active time (reading, prompting, reviewing) | 1 to 2 hours, my estimate |

The first complete version took about 45 of the AI minutes. The edge-case review and its fixes came after it.

## Known limitations

- **Identity is selected, not proven.** Whoever starts the server chooses who they are. Section 11 of the specification describes the production design.
- **The overspending guarantee relies on SQLite** allowing one writer at a time. Another database needs the fund row locked during approval.
- **A busy database fails after 5 seconds** with `INTERNAL_ERROR`. Nothing changes and a retry works. There is no automatic retry.
- **A retried submission creates a second Pending request.** It reserves nothing, and a manager can reject it.
- **Lists are not paged.** Fine for this data, not for thousands of requests.
- **Refused attempts are not recorded.** Each request keeps who created, decided and paid it, and when.

## Deferred, in priority order

1. Settle the open questions with the business, especially Q2 (payment retries) and Q3 (duplicate submissions).
2. An idempotency key on submission, if Q3 needs it.
3. Paging for lists.
4. HTTP hosting with OAuth, on a database built for many writers.
5. An audit log that includes refused attempts.
