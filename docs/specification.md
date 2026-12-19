# Community Bridge: specification

Version 2.1, 2026-12-20. The [original v1.0](history/specification-v1.0.md) was saved before any code was written. Changes since then are in section 12. Tasks, gates and AI delegation are in [implementation_plan.md](implementation_plan.md).

## 1. Purpose and scope

Community Bridge gives people emergency help with rent, utilities and transportation, paid from grant funds with fixed allocations. This headless MCP server replaces its spreadsheets, so staff always know how much of each fund is committed, paid and available.

| User | Workflow |
|---|---|
| Case worker (`case_worker`) | Finds a participant and a fund, submits a request |
| Program manager (`program_manager`) | Reviews pending requests, approves or rejects them |
| Finance (`finance`) | Records the simulated payment of an approved request |
| All three | Look up participants, funds, requests and funding summaries |

**Not building:** any UI, real payments, OAuth, hosting, an AI agent, MCP resources or prompts, participant intake, partial payments, cancellations, refunds, or editing a request.

## 2. Requirements

| ID | Requirement |
|---|---|
| REQ-001 | A case worker submits a request: participant, fund, purpose, amount. It starts as Pending and reserves nothing. |
| REQ-002 | A program manager approves a Pending request, which reserves its full amount in the fund. |
| REQ-003 | A program manager rejects a Pending request. Funding is unchanged. |
| REQ-004 | Finance records one full payment of an Approved request. The amount moves from committed to paid. |
| REQ-005 | Staff retrieve requests and their statuses. |
| REQ-006 | Staff retrieve funding summaries, for one fund or the whole nonprofit. |
| REQ-007 | Staff look up participants and funds. |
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
| NFR-003 | Dependencies are pinned. Setup, reset, tests and demo are one command each. |

## 3. Request lifecycle

```
Pending ──approve──> Approved ──pay──> Paid
   └─────reject────> Rejected
```

No other transition is allowed. `Rejected` and `Paid` are final.

## 4. Funding rules

```
committed = sum of Approved requests      paid = sum of Paid requests
available = allocation − committed − paid
```

Balances are calculated from the requests, never stored. Changing a request's status **is** the reservation or the payment, so status and money cannot disagree.

| $10,000 fund, $300 request | Committed | Paid | Available |
|---|---|---|---|
| Submitted | $0 | $0 | $10,000 |
| Approved | $300 | $0 | $9,700 |
| Paid | $0 | $300 | $9,700 |

An approval needs `amount <= available`, so a fund may be spent down to exactly $0.

## 5. Validation

Checks run in this order, and the first failure is returned: input, identity, role, ownership, state, funds.

- `amount_cents`: a whole number above 0. `10.5` and `"300"` are refused.
- `purpose`: 1 to 200 characters after trimming.
- `request_id`: a whole number above 0. Both numbers must fit SQLite's 64-bit integer.
- Participant and fund must exist in the caller's nonprofit.

## 6. Retries and competing calls

A request can be approved once and paid once, so its ID is enough to make a retry safe. A repeat fails with `INVALID_STATE`, changes nothing, and says what the request's status is now. A caller that lost a response therefore learns from the retry that the first call worked. This is not exactly-once delivery: a call may arrive twice, but only one can take effect.

Approve, reject and pay are each **one SQL `UPDATE`**, filtered by request and nonprofit. A trigger inside that statement checks the transition and the fund's available money. SQLite takes its single write lock before the statement reads anything. A competing approval therefore waits, then sees the new balance. If any check fails, SQLite rolls the whole statement back. A call that waits more than 5 seconds fails with `INTERNAL_ERROR`, changes nothing, and can be retried.

## 7. Data model

```
nonprofits 1──* staff, participants, funds
participants 1──* assistance_requests *──1 funds
```

| Table | Columns |
|---|---|
| `nonprofits` | `id`, `name` |
| `staff` | `id` (the fixture identity), `nonprofit_id`, `name`, `role` |
| `participants` | `id`, `nonprofit_id`, `name` |
| `funds` | `id`, `nonprofit_id`, `name`, `allocation_cents` (>= 0) |
| `assistance_requests` | `id`, `nonprofit_id`, `participant_id`, `fund_id`, `purpose`, `amount_cents` (> 0), `status`, `created_by/at`, `decided_by/at`, `paid_by/at` |

- **Money** is `INTEGER` cents in `STRICT` tables, so SQLite itself refuses fractions.
- **Ownership:** foreign keys on `(participant_id, nonprofit_id)` and `(fund_id, nonprofit_id)` make a request that mixes two nonprofits impossible to store.
- **Rules in one place:** the view `fund_summary` is the only balance calculation. The trigger `check_transition` is the only copy of the lifecycle and overspending rules, so no code path can skip them. The trigger `no_edits` refuses any change to what was submitted.
- **Payments** are recorded on the request, because each is one full payment. Partial payments would need their own table.
- Indexes cover requests by fund and status (balances) and by nonprofit (lists).

## 8. MCP interface

| Tool | Role | Input | Output | Side effect |
|---|---|---|---|---|
| `list_participants` | any | `search?` (part of a name) | Participant list | none |
| `list_funds` | any | none | Funding list | none |
| `get_funding_summary` | any | `fund_id?` (omit for the whole nonprofit) | Funding | none |
| `list_assistance_requests` | any | `status?` | Request list, newest first | none |
| `get_assistance_request` | any | `request_id` | Request | none |
| `create_assistance_request` | case_worker | `participant_id`, `fund_id`, `purpose`, `amount_cents` | Request | adds a Pending request |
| `approve_assistance_request` | program_manager | `request_id` | Request | reserves the amount |
| `reject_assistance_request` | program_manager | `request_id` | Request | none on funding |
| `record_payment` | finance | `request_id` | Request | committed becomes paid |

- **Participant:** `id, name`
- **Funding:** `fund_id` (null for the whole nonprofit), `name, allocation_cents, committed_cents, paid_cents, available_cents`
- **Request:** `id, participant_id, fund_id, purpose, amount_cents, status, created_by, created_at, decided_by, decided_at, paid_by, paid_at`

Success returns structured content that matches the tool's output schema. Failure returns `isError: true` with the text `<CODE>: <message>`:

| Code | Meaning |
|---|---|
| `INVALID_INPUT` | An argument failed validation; the message names it |
| `UNAUTHENTICATED` | Missing or unknown identity |
| `FORBIDDEN` | The caller's role may not do this |
| `NOT_FOUND` | No such record, **or it belongs to another nonprofit** (same answer, so nothing leaks) |
| `INVALID_STATE` | The request is not in the state this action needs; the message gives its current status |
| `INSUFFICIENT_FUNDS` | The fund cannot cover the approval |
| `INTERNAL_ERROR` | Unexpected fault. Details go to the stderr log only |

## 9. Identity and authorization

1. The launcher sets `COMMUNITY_BRIDGE_USER` to a staff ID. The server refuses to start if it is missing or unknown.
2. On **every call**, one function looks that ID up in `staff` to get the role and nonprofit, and checks the role the tool needs.
3. Every query on business records filters by that nonprofit.
4. No tool has a role, staff or nonprofit argument. Undeclared arguments are never read, and `purpose` is only ever stored and returned.

## 10. Acceptance criteria

Each becomes an automated test with the same number in its name. Every refused action must also leave all request rows unchanged (FIN-004).

| # | Given → when | Then | Covers |
|---|---|---|---|
| AC1 | A case worker requests $300 from the $10,000 fund | Pending; available $10,000 | REQ-001 |
| AC2 | A manager approves it | $300 committed, $0 paid, $9,700 available | REQ-002 |
| AC3 | Finance pays it | $0 committed, $300 paid, $9,700 available | REQ-004 |
| AC4 | A manager rejects a Pending request | Rejected; funding unchanged | REQ-003 |
| AC5 | Any transition not in section 3, including repeats | `INVALID_STATE` | FIN-002 |
| AC6 | $200.00 available, approve $200.01 | `INSUFFICIENT_FUNDS`; still Pending | FIN-001 |
| AC7 | $200.00 available, approve $200.00 | Approved; $0 available | FIN-001 |
| AC8 | 10 approvals of $200 at the same instant, $500 fund; also 4 from separate server processes | Exactly 2 succeed | FIN-001 |
| AC9 | 10 payments of one request at the same instant | Exactly 1 succeeds | FIN-002 |
| AC10 | Each write by each wrong role; each read by every role | `FORBIDDEN`; reads work | SEC-002, REQ-005, REQ-007 |
| AC11 | Nonprofit B reads, changes or uses A's records | `NOT_FOUND`; B's lists show only B | SEC-001 |
| AC12 | Missing, blank or unknown identity | `UNAUTHENTICATED`; server will not start | SEC-003 |
| AC13 | Amount `0`, `-5`, `10.5`, `"300"`; blank purpose; missing argument | `INVALID_INPUT` | FIN-003 |
| AC14 | A case worker claims to be a manager in an argument or in `purpose` | `FORBIDDEN` | SEC-004 |
| AC15 | The database fails unexpectedly during a call | `INTERNAL_ERROR`, no details; logged to stderr | SEC-005, NFR-002 |
| AC16 | Summary without `fund_id` | Equals the sum of the nonprofit's funds | REQ-006 |
| AC17 | Start with no database; restart after a write | Refuses and creates nothing; data is still there | NFR-001 |
| AC18 | Discover, create, approve, pay, summarize over stdio as three identities | Same numbers as AC3 | NFR-002 |
| AC19 | Approve and reject one request at the same instant | One wins; balances match the winner | FIN-002 |
| AC20 | The database fails, is locked, or the process dies during an approval or payment | Nothing changes; a retry works | FIN-004 |
| AC21 | The change is saved but the response is lost, then retried | `INVALID_STATE` with the current status; no second effect | FIN-002 |
| AC22 | Change a submitted request directly in the database | Refused | REQ-001 |

## 11. Production security (proposal, not implemented)

**Implemented:** one fixture identity per server process, from an environment variable. It identifies, but does not authenticate: whoever launches the server chooses who they are.

**Proposed for an HTTP-hosted server:** it acts as an OAuth resource server behind the existing authorization provider and never issues tokens.

1. The client sends `Authorization: Bearer <token>` over HTTPS. On every request the server verifies the signature against the provider's published keys (JWKS), with an allow-list of algorithms. It also checks that `iss` is the expected provider, `aud` is this server, and `exp`/`nbf` are valid. Any failure returns 401.
2. The verified `iss` and `sub` select a row in `staff`, which holds the nonprofit and role. Business permissions come from our database, not from token claims. No row means no access. OAuth scopes (read, write) can only narrow what the role allows.
3. From there section 9 is unchanged: the same lookup on every call, the same role check per tool, the same nonprofit filter. Only step 1 of section 9 is replaced.
4. It would also need rate limits, an audit log, and a database built for many writers. In PostgreSQL the approval must lock the fund row (`SELECT … FOR UPDATE`), because the single-writer guarantee in section 6 is specific to SQLite.

## 12. Assumptions, open questions and revisions

| # | Question for the business | Assumption for now |
|---|---|---|
| Q1 | Can one person hold several roles or work for several nonprofits? | No: one role, one nonprofit. Nobody can approve their own request. |
| Q2 | Should a retried payment return the original result instead of an error? | An error, since a payment "can succeed only once". |
| Q3 | A retried submission creates a second Pending request. Is that acceptable? | Yes: it reserves nothing, and a manager can reject it. |
| Q4 | Must a rejection carry a reason? | No. |
| Q5 | Should purpose be a fixed list, for reporting? | Free text. |
| Q6 | Do funds expire, or have a limit per request or participant? | No. The available balance is the only limit. |
| Q7 | How do managers find requests to review? The brief names no list tool. | `list_assistance_requests`, the one tool added beyond the brief. |

| Version | Significant change | Reason |
|---|---|---|
| 1.0 | Initial specification, before any code | Required |
| 1.1 | Fixture identity from the environment replaced bearer tokens; stdio only; unreachable self-approval rule removed | Matches the implementation brief |
| 1.2 | TypeScript replaced by Python with SQL | Chosen language |
| 1.3 | Payment keys, payments table, notes, reject reasons, amount cap and paging removed; money rules moved into one trigger | Not asked for; one copy of each rule |
| 2.0 | New IDs, tool and table names; participant search; nonprofit-level summary; `INVALID_INPUT` and `INTERNAL_ERROR`. Written while v1.3 code already existed, so it guides the rework, not the first build | Full review against the assignment |
| 2.1 | Repeats report the current status; submitted requests cannot be edited even in the database; unexpected constraint errors no longer reach the client; reset works while servers are running | Found by an edge-case review |
