-- Money is INTEGER cents; STRICT makes SQLite refuse anything else.
CREATE TABLE nonprofits (id TEXT PRIMARY KEY, name TEXT NOT NULL);

CREATE TABLE staff (
  id TEXT PRIMARY KEY,
  nonprofit_id TEXT NOT NULL REFERENCES nonprofits(id),
  name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('case_worker', 'program_manager', 'finance'))
);

CREATE TABLE participants (
  id TEXT PRIMARY KEY,
  nonprofit_id TEXT NOT NULL REFERENCES nonprofits(id),
  name TEXT NOT NULL,
  UNIQUE (id, nonprofit_id)
);

CREATE TABLE funds (
  id TEXT PRIMARY KEY,
  nonprofit_id TEXT NOT NULL REFERENCES nonprofits(id),
  name TEXT NOT NULL,
  allocation_cents INTEGER NOT NULL CHECK (allocation_cents >= 0),
  UNIQUE (id, nonprofit_id)
) STRICT;

CREATE TABLE assistance_requests (
  id INTEGER PRIMARY KEY,
  nonprofit_id TEXT NOT NULL,
  participant_id TEXT NOT NULL,
  fund_id TEXT NOT NULL,
  purpose TEXT NOT NULL,
  amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
  status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Paid')),
  created_by TEXT NOT NULL REFERENCES staff(id),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  decided_by TEXT REFERENCES staff(id),
  decided_at TEXT,
  paid_by TEXT REFERENCES staff(id),
  paid_at TEXT,
  reject_reason TEXT,
  CHECK ((status = 'Rejected') = (reject_reason IS NOT NULL)),
  -- Matching on nonprofit_id too means a request can't use another nonprofit's participant or fund.
  FOREIGN KEY (participant_id, nonprofit_id) REFERENCES participants(id, nonprofit_id),
  FOREIGN KEY (fund_id, nonprofit_id) REFERENCES funds(id, nonprofit_id)
) STRICT;

CREATE INDEX requests_by_fund ON assistance_requests(fund_id, status);
CREATE INDEX requests_by_nonprofit ON assistance_requests(nonprofit_id);

-- The only balance calculation. Balances are never stored.
CREATE VIEW fund_summary AS
SELECT *, allocation_cents - committed_cents - paid_cents AS available_cents
FROM (
  SELECT f.id AS fund_id, f.nonprofit_id, f.name, f.allocation_cents,
    IFNULL(SUM(r.amount_cents) FILTER (WHERE r.status = 'Approved'), 0) AS committed_cents,
    IFNULL(SUM(r.amount_cents) FILTER (WHERE r.status = 'Paid'), 0) AS paid_cents
  FROM funds f LEFT JOIN assistance_requests r ON r.fund_id = f.id
  GROUP BY f.id
);

-- The only copy of the lifecycle and overspending rules. It runs inside the UPDATE, under SQLite's
-- single write lock, so two approvals can never both see the same available money.
CREATE TRIGGER check_transition BEFORE UPDATE OF status ON assistance_requests
BEGIN
  SELECT RAISE(ABORT, 'INVALID_STATE: only Pending to Approved or Rejected, and Approved to Paid, are allowed.')
  WHERE (OLD.status, NEW.status) NOT IN (VALUES ('Pending', 'Approved'), ('Pending', 'Rejected'), ('Approved', 'Paid'));

  SELECT RAISE(ABORT, 'INSUFFICIENT_FUNDS: the fund does not have enough available money.')
  WHERE NEW.status = 'Approved'
    AND NEW.amount_cents > (SELECT available_cents FROM fund_summary WHERE fund_id = NEW.fund_id);
END;

CREATE TRIGGER no_edits BEFORE UPDATE OF
  id, nonprofit_id, participant_id, fund_id, purpose, amount_cents, created_by, created_at ON assistance_requests
BEGIN
  SELECT RAISE(ABORT, 'INVALID_STATE: a submitted request cannot be edited.');
END;

-- Refused attempts. Steps that worked are already on the request itself.
CREATE TABLE refusals (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  nonprofit_id TEXT NOT NULL REFERENCES nonprofits(id),
  staff_id TEXT NOT NULL REFERENCES staff(id),
  action TEXT NOT NULL CHECK (action IN ('submit', 'approve', 'reject', 'pay')),
  request_id INTEGER, -- as typed by the caller, so it may not exist
  code TEXT NOT NULL
) STRICT;

CREATE VIEW activity AS
SELECT nonprofit_id, created_at AS at, 1 AS step, created_by AS staff_id, 'submit' AS action, id AS request_id, 'done' AS result
  FROM assistance_requests
UNION ALL
SELECT nonprofit_id, decided_at, 2, decided_by, iif(status = 'Rejected', 'reject', 'approve'), id, 'done'
  FROM assistance_requests WHERE decided_at IS NOT NULL
UNION ALL
SELECT nonprofit_id, paid_at, 3, paid_by, 'pay', id, 'done' FROM assistance_requests WHERE paid_at IS NOT NULL
UNION ALL
SELECT nonprofit_id, at, 3 + id, staff_id, action, request_id, code FROM refusals;

-- Web app sign-in. The MCP server does not use these.
CREATE TABLE logins (staff_id TEXT PRIMARY KEY REFERENCES staff(id), password_hash TEXT NOT NULL) STRICT;
CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY,
  staff_id TEXT NOT NULL REFERENCES staff(id),
  expires_at INTEGER NOT NULL -- Unix seconds
) STRICT;
