# Community Bridge: specification

Version 3.0, 2026-12-30. The [original v1.0](history/specification-v1.0.md) was saved before any code was written; section 12 lists what changed and why. Tasks, gates and AI delegation are in [implementation_plan.md](implementation_plan.md).

## 1. Purpose and scope

Community Bridge pays for emergency rent, utilities and transportation from grant funds with fixed allocations. This system replaces its spreadsheets, so staff always know how much of each fund is committed, paid and available. AI assistants reach it over MCP, and people through a web app. Both use the same tools and rules.

**Users:** case workers submit requests for existing participants, program managers approve or reject them, and finance records the simulated payment. All three look up participants, funds, requests and summaries.

**Not building:** real payments, OAuth, hosting, an AI agent, participant intake, partial payments, cancellations, refunds, or editing a request.

## 2. Requirements

| ID | Requirement |
|---|---|
| REQ-001 | A case worker submits a request: participant, fund, purpose, amount. It starts as Pending and reserves nothing. |
| REQ-002 | A program manager approves a Pending request, which reserves its full amount. |
| REQ-003 | A program manager rejects a Pending request and must say why. The reason is kept with the request. Funding is unchanged. |
| REQ-004 | Finance records one full payment of an Approved request. The amount moves from committed to paid. |
| REQ-005 | Staff retrieve requests and their statuses. |
| REQ-006 | Staff retrieve funding summaries, for one fund or the whole nonprofit. |
| REQ-007 | Staff look up participants and funds. |
| REQ-008 | Staff see the history of their nonprofit's requests: every step, and every refused attempt. |
| FIN-001 | A fund can never be overspent, even by competing approvals. |
| FIN-002 | A repeated approval or payment has no second financial effect. |
| FIN-003 | Money is exact, positive, whole US cents. No floating point. |
| FIN-004 | An action that fails changes nothing. |
| SEC-001 | Staff only reach records of their own nonprofit. |
| SEC-002 | Each write needs its role. All three roles can read. |
| SEC-003 | Identity comes from trusted configuration. Missing or unknown identities are refused. |
| SEC-004 | Tool arguments, prompts and stored text never grant permissions. |
| SEC-005 | Clients never see internal errors. |
| NFR-001 | Data persists locally. Starting the server never creates, resets or erases it. |
| NFR-002 | The server speaks MCP over stdio. Logs go to stderr only. |
| WEB-001 | People sign in to the web app with a staff ID and password. A session ends at sign-out or after 8 hours. |
| WEB-002 | The web app calls the MCP tools and has no business rules of its own. |
| WEB-003 | Another web site cannot act through a signed-in person's browser. |
| NFR-003 | Dependencies are pinned. Setup, reset, tests and demo are one command each. |
| NFR-004 | An older database can be upgraded without losing its records. |

## 3. Request lifecycle

```
Pending ──approve──> Approved ──pay──> Paid
   └─────reject────> Rejected
```

No other transition is allowed.

## 4. Funding rules

```
committed = sum of Approved requests      paid = sum of Paid requests
available = allocation − committed − paid
```

Balances are calculated from the requests, never stored. Changing a request's status **is** the reservation or the payment, so the two cannot disagree. An approval needs `amount <= available`, so a fund may reach exactly $0.

## 5. Validation

The first failure is returned, in this order: input, identity, role, ownership, state, funds.

- `amount_cents` and `request_id`: whole numbers above 0 that fit 64 bits. `10.5` and `"300"` are refused.
- `purpose` and `reason`: 1 to 200 characters after trimming.
- Participant and fund must exist in the caller's nonprofit.

## 6. Retries and competing calls

A request can be approved once and paid once, so its ID is enough to make a retry safe. A repeat fails with `INVALID_STATE`, changes nothing, and reports the current status, which tells a caller that lost a response that the first call worked. This is not exactly-once delivery: a call may arrive twice, but only one takes effect.

Approve, reject and pay are each **one SQL `UPDATE`**. A trigger inside it checks the transition and the available money. SQLite takes its single write lock before the statement reads anything, so a competing approval waits and then sees the new balance. If a check fails, the whole statement is rolled back. After 5 seconds of waiting, a call fails with `INTERNAL_ERROR` and can be retried.

## 7. Data model

| Table | Columns |
|---|---|
| `nonprofits` | `id`, `name` |
| `staff` | `id` (the fixture identity), `nonprofit_id`, `name`, `role` |
| `participants` | `id`, `nonprofit_id`, `name` |
| `funds` | `id`, `nonprofit_id`, `name`, `allocation_cents` (>= 0) |
| `logins` | `staff_id`, `password_hash` (salted scrypt) |
| `sessions` | `token_hash`, `staff_id`, `expires_at` |
| `refusals` | `at`, `nonprofit_id`, `staff_id`, `action`, `request_id`, `code` |
| `assistance_requests` | `id`, `nonprofit_id`, `participant_id`, `fund_id`, `purpose`, `amount_cents` (> 0), `status`, `created_by/at`, `decided_by/at`, `reject_reason`, `paid_by/at` |

- **Money** is `INTEGER` cents in `STRICT` tables, so SQLite itself refuses fractions.
- **Ownership:** foreign keys on `(participant_id, nonprofit_id)` and `(fund_id, nonprofit_id)` make a request that mixes two nonprofits impossible to store.
- **Reasons:** a `CHECK` makes `reject_reason` present on every Rejected request and absent on all others.
- **History** is the view `activity`: the steps already stored on each request, plus `refusals`. Nothing is recorded twice.
- **One copy of each rule:** the view `fund_summary` calculates balances, and the triggers `check_transition` and `no_edits` hold the lifecycle, overspending and no-editing rules.

## 8. MCP interface

| Tool | Role | Input | Output | Description and side effect |
|---|---|---|---|---|
| `list_participants` | any | `search?` (part of a name) | Participant list | People the nonprofit can assist |
| `list_funds` | any | none | Funding list | All funds with balances |
| `get_funding_summary` | any | `fund_id?` (omit for the whole nonprofit) | Funding | One balance, or the total |
| `list_assistance_requests` | any | `status?` | Request list, newest first | Requests and their statuses |
| `get_assistance_request` | any | `request_id` | Request | One request |
| `list_activity` | any | `request_id?` | Activity list, newest first, at most 200 | Who did or tried what |
| `create_assistance_request` | case_worker | `participant_id`, `fund_id`, `purpose`, `amount_cents` | Request | Adds a Pending request |
| `approve_assistance_request` | program_manager | `request_id` | Request | Reserves the amount |
| `reject_assistance_request` | program_manager | `request_id`, `reason` | Request | Closes it and keeps the reason; funding unchanged |
| `record_payment` | finance | `request_id` | Request | Committed becomes paid |

The first six change nothing and are marked read-only.

- **Participant:** `id, name`
- **Funding:** `fund_id` (null for the whole nonprofit), `name, allocation_cents, committed_cents, paid_cents, available_cents`
- **Request:** `id, participant_id, fund_id, purpose, amount_cents, status, created_by, created_at, decided_by, decided_at, paid_by, paid_at`, and `reject_reason` (null unless Rejected)

- **Activity:** `at, staff_id, action, request_id, result`. The action is submit, approve, reject or pay. The result is `done` or the refusal code. `request_id` is null for a refused submission.

Failure returns `isError: true` with the text `<CODE>: <message>`:

| Code | Meaning |
|---|---|
| `INVALID_INPUT` | An argument failed validation; the message names it |
| `UNAUTHENTICATED` | Missing or unknown identity |
| `FORBIDDEN` | The caller's role may not do this |
| `NOT_FOUND` | No such record, **or it belongs to another nonprofit** (same answer, so nothing leaks) |
| `INVALID_STATE` | The request is not in the state this action needs; the message gives its status |
| `INSUFFICIENT_FUNDS` | The fund cannot cover the approval |
| `INTERNAL_ERROR` | Unexpected fault. Details go to the stderr log only |

## 9. Identity and authorization

1. The launcher sets `COMMUNITY_BRIDGE_USER` to a staff ID. The server refuses to start if it is missing or unknown.
2. On **every call**, one function looks that ID up to get the role and nonprofit, and checks the role the tool needs.
3. Every query on business records filters by that nonprofit.
4. No tool takes a role, staff or nonprofit argument. Undeclared arguments are ignored.

**Web app.** Step 1 becomes a sign-in; steps 2 to 4 are unchanged.

- A correct password creates a random session token. The browser keeps it in a cookie that scripts cannot read, and the database keeps only its hash.
- A wrong password and an unknown staff ID get the same answer. After 5 failures, that ID is refused for a minute.
- Every change must come from the app's own address, and the page runs only its own scripts.
- Refusals use the codes in section 8 with a matching HTTP status: 401, 403, 404, 409 (state or funds), 422 (input) or 500.

## 10. Acceptance criteria

Each has an automated test with the same number in its name. Every refused action must also leave all requests unchanged.

| # | Given → when | Then |
|---|---|---|
| AC1 | A case worker requests $300 from the $10,000 fund | Pending; available $10,000 |
| AC2 | A manager approves it | $300 committed, $0 paid, $9,700 available |
| AC3 | Finance pays it | $0 committed, $300 paid, $9,700 available |
| AC4 | A manager rejects a Pending request | Rejected; funding unchanged |
| AC5 | Any transition not in section 3, including repeats | `INVALID_STATE` |
| AC6 | $200.00 available, approve $200.01 | `INSUFFICIENT_FUNDS`; still Pending |
| AC7 | $200.00 available, approve $200.00 | Approved; $0 available |
| AC8 | 10 approvals of $200 at once on a $500 fund; also 4 from separate processes | Exactly 2 succeed |
| AC9 | 10 payments of one request at once | Exactly 1 succeeds |
| AC10 | Each write by each wrong role; each read by every role | `FORBIDDEN`; reads work |
| AC11 | Nonprofit B reads, changes or uses A's records | `NOT_FOUND`; B's lists show only B |
| AC12 | Missing, blank or unknown identity | `UNAUTHENTICATED`; server will not start |
| AC13 | Amount `0`, `-5`, `10.5`, `"300"`; blank purpose; missing argument | `INVALID_INPUT` |
| AC14 | A case worker claims to be a manager in an argument or in `purpose` | `FORBIDDEN` |
| AC15 | The database fails unexpectedly during a call | `INTERNAL_ERROR`, no details; logged to stderr |
| AC16 | Summary without `fund_id` | Equals the sum of the nonprofit's funds |
| AC17 | Start with no database; restart after a write | Refuses and creates nothing; data is still there |
| AC18 | Discover, create, approve, pay, summarize over stdio as three identities | Same numbers as AC3 |
| AC19 | Approve and reject one request at once | One wins; balances match the winner |
| AC20 | The database fails, is locked, or the process dies during an approval or payment | Nothing changes; a retry works |
| AC21 | The change is saved but the response is lost, then retried | `INVALID_STATE` with the current status |
| AC22 | Change a submitted request directly in the database | Refused |
| AC23 | Reject with a reason; with none, a blank one, or over 200 characters | Every role can read the reason; otherwise `INVALID_INPUT`, still Pending |
| AC24 | Submit, approve, pay, then try to pay again | The history shows three steps and one refusal; other nonprofits see none of it |
| AC25 | Wrong password; unknown ID; right password after 5 failures | The same refusal for the first two; the third must wait |
| AC26 | A call with no session, or after sign-out or expiry | 401; nothing changes |
| AC27 | A change sent from another web site with a valid session | 403; nothing changes |
| AC28 | AC1 to AC3 through the web app, and a wrong role | Same numbers; `FORBIDDEN` |
| AC29 | Upgrade a v2.1 database that holds requests | All records and balances kept; a backup is left beside it |

## 11. Production security (proposal, not implemented)

The web app authenticates with its own passwords. The MCP server takes one fixture identity per process from an environment variable, which identifies but does not authenticate. An HTTP-hosted MCP server would be an OAuth resource server behind the existing provider and would never issue tokens:

1. On every request it verifies the bearer token's signature against the provider's published keys, and checks that `iss` is the provider, `aud` is this server, and the token has not expired. Any failure returns 401.
2. The verified `iss` and `sub` select a row in `staff`, which holds the nonprofit and role. Permissions come from our database, not from token claims. No row means no access, and OAuth scopes can only narrow a role.
3. From there section 9 is unchanged: the same role check and nonprofit filter on every call.
4. It would also need HTTPS, rate limits, an audit log and a database built for many writers. In PostgreSQL the approval must lock the fund row, because the guarantee in section 6 is specific to SQLite.

## 12. Assumptions, open questions and revisions

| # | Question for the business | Assumption for now |
|---|---|---|
| Q1 | Can one person hold several roles or work for several nonprofits? | No: one role, one nonprofit |
| Q2 | Should a retried payment return the original result instead of an error? | An error, since a payment "can succeed only once" |
| Q3 | A retried submission creates a second Pending request. Is that acceptable? | Yes: it reserves nothing and can be rejected |
| Q4 | Must a rejection carry a reason? | Yes, as free text (2.2) |
| Q5 | Should purpose be a fixed list, for reporting? | Free text |
| Q6 | Do funds expire, or have a limit per request or participant? | No |
| Q7 | How do managers find requests to review? The brief names no list tool. | `list_assistance_requests`, the one tool we added |

| Version | Significant change | Reason |
|---|---|---|
| 1.0 | Initial specification, before any code | Required |
| 1.1 | Fixture identity replaced bearer tokens; stdio only; unreachable self-approval rule removed | Matches the implementation brief |
| 1.2 | TypeScript replaced by Python with SQL | Chosen language |
| 1.3 | Payment keys, payments table, notes, reject reasons, amount cap and paging removed; money rules moved into one trigger | Not asked for; one copy of each rule |
| 2.0 | New IDs, tool and table names; participant search; nonprofit summary; two error codes. Written while v1.3 code existed, so it guided a rework | Full review against the assignment |
| 2.1 | Repeats report the current status; the database refuses edits; unexpected constraint errors no longer reach the client; reset works while servers run | Found by an edge-case review |
| 2.2 | A rejection must carry a reason (REQ-003, AC23). An existing database must be reset once, because there are no migrations | Requirement change: Q4 answered yes |
| 3.0 | Web app with sign-in (WEB-001 to WEB-003); activity history (REQ-008); upgrade that keeps data (NFR-004) | Client feedback: they did not like the first version |
