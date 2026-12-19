# Community Bridge – Emergency Assistance Funding: Specification

Status: **v1.0 (written before any code)**. Later changes are listed in the Change Log at the bottom.

This is a headless server that AI assistants talk to over MCP (Model Context Protocol). It tracks assistance requests and how much of each grant fund is committed, paid and available.

**Stack (my call):** TypeScript on Node 22, the official `@modelcontextprotocol/sdk`, `zod` for input checks, the built-in `node:sqlite` database, and `node:test` for tests. No other dependencies.

---

## 1. Requirements

### 1.1 Users and roles

| Role | Can do |
|---|---|
| `case_worker` | Submit requests. |
| `program_manager` | Approve or reject pending requests. |
| `finance` | Record payments on approved requests. |
| any role | Read requests, funds and summaries **in their own nonprofit**. |

Every user belongs to exactly one nonprofit (an "organization"). One user has one role.

### 1.2 Functional requirements

| ID | Requirement |
|---|---|
| R1 | A case worker can submit a request for an existing participant: purpose, amount, and a fund. |
| R2 | A program manager can approve a pending request. Approval reserves the full amount in the chosen fund. |
| R3 | A program manager can reject a pending request, with a reason. Rejection reserves nothing. |
| R4 | Finance can record a simulated payment for an approved request. It moves the amount from committed to paid. |
| R5 | Staff can get one request, list requests (with filters), list funds, and get a fund summary (allocation, committed, paid, available). |

### 1.3 Rules that must always hold

| ID | Rule |
|---|---|
| R6 | A fund can never be overspent: `committed + paid <= allocation` at all times. |
| R7 | Money has no duplicate effects. Approving twice reserves once. Paying twice pays once, even if the caller retries. |
| R8 | Every call is authenticated. The caller's role must allow the action. |
| R9 | A user can only see or change records of their own organization. |
| R10 | Money is exact. No floating-point numbers anywhere. |

### 1.4 Non-goals (not building)

Real payment processing, a UI, creating or editing funds/participants/users through tools, partial payments, editing or cancelling a request, refunds, multiple currencies, email notifications.

### 1.5 Assumptions (I decided these so I could continue)

- **A1** One currency (USD).
- **A2** Funds, participants and users already exist (loaded from seed data).
- **A3** A payment always equals the full requested amount.
- **A4** Nobody can approve or reject their own request (separation of duties). The server enforces this even if the user is also a program manager.
- **A5** A request's amount can't change after it is submitted.
- **A6** Creating a request does **not** check the fund balance. Only approval does.
- **A7** A rejected, approved or paid request is never deleted.

---

## 2. Business behavior

### 2.1 Request states

```
          approve                pay
pending ----------> approved ----------> paid
   |
   | reject
   v
rejected
```

`paid` and `rejected` are final. Any transition not drawn above fails with `INVALID_STATE`.

| Action | Who | Required current state | New state |
|---|---|---|---|
| create | case_worker | (new) | pending |
| approve | program_manager | pending | approved |
| reject | program_manager | pending | rejected |
| pay | finance | approved | paid |

### 2.2 Budget calculation

All numbers are **integer cents**, calculated from the requests table. Totals are never stored, so they cannot drift out of sync.

```
committed = sum of amount_cents where status = 'approved'
paid      = sum of amount_cents where status = 'paid'
available = allocation_cents - committed - paid
```

Worked example (matches the business case), with a $10,000 fund (`1000000` cents):

| Step | committed | paid | available |
|---|---|---|---|
| start | 0 | 0 | 1,000,000 |
| approve $300 (`30000`) | 30,000 | 0 | 970,000 |
| pay it | 0 | 30,000 | 970,000 |

### 2.3 Validation

- `amount_cents`: whole number, `1 <= n <= 100_000_000` ($1,000,000 cap, my assumption).
- `purpose`: one of `rent`, `utilities`, `transportation`, `other`. `notes` is optional text, max 500 characters.
- `reject` needs a non-empty `reason` (max 500 characters).
- IDs must be strings. Unknown fields are rejected.
- The participant and the fund must both exist **in the caller's organization**.
- Approve fails with `INSUFFICIENT_FUNDS` if `amount_cents > available`. Equal is allowed (spending a fund to exactly $0 is fine).

### 2.4 Retry behavior (no duplicate money effects)

- **approve / reject:** these are state changes. A retry hits the wrong state and fails with `INVALID_STATE`, so nothing is applied twice.
- **record_payment:** the caller sends an `idempotency_key`.
  - First call: pays, stores the key with the payment.
  - Same key + same request again: returns the **original payment** with `replayed: true`. No second payment.
  - Same key used for a *different* request: `IDEMPOTENCY_CONFLICT`.
  - Different key on an already-paid request: `INVALID_STATE`.
  - The database also enforces one payment per request (`UNIQUE(request_id)`), so even a bug in the code cannot create two.
- **Concurrency:** every write runs inside one transaction started with `BEGIN IMMEDIATE`. SQLite then lets only one writer at a time, and the balance check and update happen together. Two simultaneous approvals cannot both pass the check.

---

## 3. Data model

Money columns are `INTEGER` cents. Every table except `organizations` has `org_id`.

```
organizations 1──* users
organizations 1──* participants
organizations 1──* funds
participants  1──* requests *──1 funds
requests      1──0..1 payments
```

| Table | Columns |
|---|---|
| `organizations` | `id`, `name` |
| `users` | `id`, `org_id`, `name`, `role`, `token_hash` (SHA-256 of the API token, unique) |
| `participants` | `id`, `org_id`, `name` |
| `funds` | `id`, `org_id`, `name`, `allocation_cents` (>= 0) |
| `requests` | `id`, `org_id`, `participant_id`, `fund_id`, `purpose`, `notes`, `amount_cents` (> 0), `status`, `requested_by`, `decided_by`, `decided_at`, `reject_reason`, `created_at` |
| `payments` | `id`, `org_id`, `request_id` (**UNIQUE**), `amount_cents`, `paid_by`, `idempotency_key`, `paid_at`, `UNIQUE(org_id, idempotency_key)` |

Database guards (a second safety net behind the code): `CHECK` on `status` and `role` values, `CHECK(amount_cents > 0)`, foreign keys turned on.

**Ownership:** a request belongs to the organization of the user who created it. Its fund and participant must be in that same organization (checked when creating).

---

## 4. MCP interface

**Result format.** Success: tool result whose text is JSON. Failure: tool result with `isError: true` and JSON `{ "code": "...", "message": "..." }`. Amounts are always `*_cents` integers. Timestamps are ISO-8601 strings. Callers never send `org_id`; it comes from their token.

### 4.1 Tools

| Tool | Role needed | Input | Output | Side effect |
|---|---|---|---|---|
| `create_request` | case_worker | `participant_id`, `fund_id`, `purpose`, `amount_cents`, `notes?` | the request (status `pending`) | inserts a request |
| `approve_request` | program_manager | `request_id` | the request (status `approved`) + `fund` summary | reserves money (committed goes up) |
| `reject_request` | program_manager | `request_id`, `reason` | the request (status `rejected`) | none on money |
| `record_payment` | finance | `request_id`, `idempotency_key` (8–64 chars) | `{ payment, request, replayed }` | moves committed to paid |
| `get_request` | any | `request_id` | the request (+ payment if paid) | none |
| `list_requests` | any | `status?`, `fund_id?`, `participant_id?`, `limit?` (1–100, default 50), `offset?` | `{ requests: [...], total }` newest first | none |
| `list_funds` | any | none | `{ funds: [fund summary] }` | none |
| `get_fund_summary` | any | `fund_id` | fund summary | none |

**Request object:** `id, participant_id, fund_id, purpose, notes, amount_cents, status, requested_by, decided_by, decided_at, reject_reason, created_at`

**Fund summary:** `id, name, allocation_cents, committed_cents, paid_cents, available_cents`

Each tool has a short plain-English description for the AI client and a zod input schema, for example:

```ts
// create_request input
{ participant_id: z.string(), fund_id: z.string(),
  purpose: z.enum(["rent","utilities","transportation","other"]),
  amount_cents: z.number().int().min(1).max(100_000_000),
  notes: z.string().max(500).optional() }
```

### 4.2 Error codes

| Code | Meaning |
|---|---|
| `UNAUTHENTICATED` | Missing, unknown or invalid token. |
| `FORBIDDEN` | The role is not allowed to use this tool, or the caller tried to approve/reject their own request. |
| `NOT_FOUND` | The record doesn't exist **or belongs to another organization** (same answer, so nothing leaks). |
| `VALIDATION` | Input failed the checks in 2.3. |
| `INVALID_STATE` | The request is not in the state this action needs. |
| `INSUFFICIENT_FUNDS` | Approval would push the fund below zero. |
| `IDEMPOTENCY_CONFLICT` | Key already used for a different request. |

Errors never include stack traces or other organizations' data.

---

## 5. Permissions

1. **Who is calling?** Every call carries a bearer token. The server hashes it and looks it up in `users`. No match gives `UNAUTHENTICATED`. The result is a trusted `caller = { user_id, org_id, role }`.
   - HTTP transport: `Authorization: Bearer <token>` header on every request.
   - stdio transport: token read from the `BONTERRA_TOKEN` environment variable at startup.
2. **Role check first.** One table `tool -> allowed roles` is checked before any database work. Failure gives `FORBIDDEN`.
3. **Organization check on every query.** Every SQL statement includes `WHERE org_id = :caller_org`. IDs from the client alone are never enough. Cross-organization lookups return `NOT_FOUND`.
4. **Separation of duties:** `approve`/`reject` fail with `FORBIDDEN` if `requested_by = caller.user_id`.
5. **Auditability:** each request stores who created it and who decided it, each payment stores who paid it.

---

## 6. Acceptance criteria

Setup used below: Org A has fund F1 ($10,000), participant P1, users `cw` (case worker), `pm` (manager), `fin` (finance). Org B has its own fund F2 and manager `pmB`.

| # | Given → When | Then |
|---|---|---|
| AC1 | `cw` creates $300 rent request on F1 for P1 | status `pending`; F1 available still 1,000,000 |
| AC2 | AC1, then `pm` approves | status `approved`; F1 committed 30,000, paid 0, available 970,000 |
| AC3 | AC2, then `fin` pays (key `pay-0001`) | status `paid`; committed 0, paid 30,000, available 970,000 |
| AC4 | AC3, `fin` pays again with the **same** key | success, `replayed: true`, paid still 30,000 |
| AC5 | AC3, `fin` pays again with a **different** key | `INVALID_STATE`; paid still 30,000 |
| AC6 | `pm` approves an already approved request | `INVALID_STATE`; committed unchanged |
| AC7 | F1 available is $200; `pm` approves a $300 request | `INSUFFICIENT_FUNDS`; request stays `pending` |
| AC8 | F1 available is exactly $300; `pm` approves a $300 request | success; available 0 |
| AC9 | Two pending $600 requests on a $1,000 fund; both approved at the same moment | exactly one succeeds, the other `INSUFFICIENT_FUNDS` |
| AC10 | `fin` pays a `pending` request | `INVALID_STATE` |
| AC11 | `fin` pays a `rejected` request | `INVALID_STATE` |
| AC12 | `cw` calls `approve_request` | `FORBIDDEN` |
| AC13 | `pm` calls `create_request` | `FORBIDDEN` |
| AC14 | A user who is also a program manager approves their own request | `FORBIDDEN` |
| AC15 | `pmB` calls `get_request` / `approve_request` on Org A's request | `NOT_FOUND`; nothing changes |
| AC16 | `cw` creates a request using Org B's fund or participant | `NOT_FOUND` |
| AC17 | `list_requests` / `list_funds` as `pmB` | only Org B records appear |
| AC18 | Missing or wrong token | `UNAUTHENTICATED` |
| AC19 | `amount_cents` is `0`, `-5`, `10.5`, or `"300"` | `VALIDATION` |
| AC20 | `pm` rejects a pending request with a reason | status `rejected`; fund numbers unchanged; paying it fails (AC11) |
| AC21 | Same idempotency key reused on a different approved request | `IDEMPOTENCY_CONFLICT` |

Every AC becomes one automated test whose name starts with its number.

---

## 7. Implementation methodology

### 7.1 Ordered tasks

| # | Task | Depends on | Done when | Gate |
|---|---|---|---|---|
| T1 | Project setup, schema, seed data | none | DB builds from scratch; seed has 2 orgs | `npm test` runs an empty suite; constraints reject bad rows |
| T2 | Auth: token → caller, role table | T1 | AC18 passes | unit tests pass |
| T3 | Domain functions: create, approve, reject, pay, reads (plain functions, no MCP yet) | T1, T2 | AC1–AC11, AC19–AC21 pass | all tests pass; money code reviewed by a human |
| T4 | Permission and organization isolation tests | T3 | AC12–AC17 pass | pass; try a cross-org call by hand |
| T5 | MCP layer: register tools with zod schemas, error mapping | T3 | each tool callable through an MCP client | an in-memory MCP client test calls every tool |
| T6 | Transports: stdio and HTTP entry points | T5 | server starts; MCP Inspector lists the tools | manual smoke test of AC2/AC3 |
| T7 | README and run guide | T6 | a new person can run it in 5 minutes | the guide is followed on a clean checkout |

Rules: write the tests for a task **before** its code. A task is not done until its gate passes and the changes are committed. Don't start a task before the tasks it depends on are done.

### 7.2 Working with an AI coding agent

- **Scope:** one task (T1…T7) per request. Give the agent this spec, the one task's row, and the files it may touch. Say clearly what it must not change (for example the money rules in section 2).
- **Tests first:** ask it to write the matching AC tests, show them failing, then write code until they pass.
- **Small diffs:** no new dependencies, no refactors outside the task, no "extra" features.
- **Review checklist for every diff:**
  1. Do all queries filter by `org_id`?
  2. Is every write inside one transaction?
  3. Is any money handled as a non-integer?
  4. Does each change map to a requirement ID or AC?
  5. Do tests assert behavior, not just that code runs?
  6. Did it add anything the spec didn't ask for?
- **Human-owned:** I read the approve/pay code line by line myself. If the spec and the agent disagree, the spec wins, or I change the spec first and note it in the Change Log.

---

## 8. Production security (HTTP-hosted server with OAuth)

The demo uses static tokens. In production, an existing OAuth 2.1 / OIDC provider issues tokens and this server is the **resource server** (it never issues tokens):

1. **Client gets a token** from the authorization provider (authorization-code flow with PKCE). It sends `Authorization: Bearer <access_token>` to the MCP server over HTTPS only.
2. **Validate every token** (reject on any failure → HTTP 401 with a `WWW-Authenticate` header pointing at the MCP server's protected-resource metadata):
   - signature, using the provider's published public keys (JWKS), cached and refreshed;
   - `iss` is our trusted provider; `exp` / `nbf` are valid;
   - `aud` is **this** MCP server (so tokens meant for other services are refused);
   - required scope is present (for example `assistance:read` / `assistance:write`).
   - If the provider issues opaque tokens, call its introspection endpoint instead.
3. **Map caller to our data:** use the stable `sub` claim to look up a `memberships` table `(sub, org_id, role)`. That table, not token claims typed by the client, decides the nonprofit and business role, so provider changes can't silently grant access. No membership → `FORBIDDEN`. A person in several nonprofits needs an explicit organization choice, and it must be checked against their memberships.
4. **After mapping,** everything in section 5 is unchanged: role table, `org_id` filter on every query, separation of duties.
5. **Also:** rate limiting, audit logging of every write (who, what, when), no tokens in logs, secrets in a secret manager, and a database that supports concurrent writers (for example Postgres with row locks or `SELECT ... FOR UPDATE` on the fund) instead of SQLite.

---

## 9. Open questions for the business

| # | Question | Assumption used for now |
|---|---|---|
| Q1 | Should a manager be allowed to approve a request they created themselves? | No (A4). |
| Q2 | Is a maximum request amount required? Is it per request or per participant? | $1,000,000 cap, no per-participant limit. |
| Q3 | Are partial payments or payments that differ from the approved amount ever needed? | No (A3). |
| Q4 | Can an approved request be cancelled, to release the reserved money? | No; out of scope. |
| Q5 | Can a fund be closed or expired? Should approval be blocked for an expired fund? | Funds never expire. |
| Q6 | Can one person hold several roles? | One role per user. |
| Q7 | Can a retry of `create_request` create a duplicate? Should it have an idempotency key too? | No key; duplicates are harmless because pending requests reserve nothing. |
| Q8 | How should a person who works for several nonprofits choose which one they act as? | One organization per user. |
| Q9 | Do reads need an audit trail, or only writes? | Writes only. |
| Q10 | Must the purpose list be fixed, and who updates it? | Four fixed values. |

---

## Change Log

| Date | Version | Change | Reason |
|---|---|---|---|
| 2026-12-19 | 1.0 | Initial specification, saved before implementation. | Required by the task. |
