"""Business operations for one staff member. Knows nothing about MCP.

The public methods become the MCP tools: the signature is the input schema, the return type is the
output schema, the docstring is the description. Lifecycle and money rules are in schema.sql.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal, TypedDict

from pydantic import Field, StrictInt, StringConstraints

from bonterra.database import connect

Role = Literal["case_worker", "program_manager", "finance"]
Status = Literal["Pending", "Approved", "Rejected", "Paid"]
Action = Literal["submit", "approve", "reject", "pay"]
RequestId = Annotated[StrictInt, Field(gt=0, lt=2**63)]  # 2**63 is SQLite's integer limit
Cents = Annotated[StrictInt, Field(gt=0, lt=2**63, description="Whole US cents: $300.00 is 30000")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Participant(TypedDict):
    id: str
    name: str


class Funding(TypedDict):
    fund_id: str | None
    name: str
    allocation_cents: int
    committed_cents: int
    paid_cents: int
    available_cents: int


class Request(TypedDict):
    id: int
    participant_id: str
    fund_id: str
    purpose: str
    amount_cents: int
    status: Status
    created_by: str
    created_at: str
    decided_by: str | None
    decided_at: str | None
    paid_by: str | None
    paid_at: str | None
    reject_reason: str | None


class Activity(TypedDict):
    at: str
    staff_id: str
    action: Action
    request_id: int | None
    result: str


# Select exactly what the output schemas declare.
FUNDING_COLUMNS = ", ".join(Funding.__annotations__)
REQUEST_COLUMNS = ", ".join(Request.__annotations__)
ACTIVITY_COLUMNS = ", ".join(Activity.__annotations__)


class ServiceError(Exception):
    """A refusal that is safe to show the caller. The text is always '<CODE>: <message>'."""


class Service:
    def __init__(self, db_path: Path, staff_id: str | None):
        self.db = connect(db_path)
        self.staff_id = staff_id

    def authorize(self, role: Role | None = None) -> dict:
        """The only identity and role check. Looked up on every call, never taken from arguments."""
        staff = self.db.execute("SELECT * FROM staff WHERE id = ?", (self.staff_id,)).fetchone()
        if not staff:
            raise ServiceError("UNAUTHENTICATED: COMMUNITY_BRIDGE_USER is missing or unknown.")
        if role and staff["role"] != role:
            raise ServiceError(f"FORBIDDEN: this needs the {role} role.")
        return staff

    @contextmanager
    def _refusals_recorded(self, action: Action, request_id: int | None = None):
        """Keep a record of every attempt that is refused, then refuse it as usual."""
        try:
            yield
        except ServiceError as refusal:
            self.db.execute(
                "INSERT INTO refusals (nonprofit_id, staff_id, action, request_id, code)"
                " SELECT nonprofit_id, id, ?, ?, ? FROM staff WHERE id = ?",
                (action, request_id, str(refusal).split(":")[0], self.staff_id),
            )
            raise

    def _move(
        self,
        request_id: int,
        role: Role,
        status: Status,
        step: Literal["decided", "paid"],
        reject_reason: str | None = None,
    ) -> Request:
        """Change a request's status in one atomic UPDATE, checked by the check_transition trigger."""
        staff = self.authorize(role)
        try:
            self.db.execute(
                f"UPDATE assistance_requests SET status = ?, reject_reason = ?, {step}_by = ?,"
                f" {step}_at = CURRENT_TIMESTAMP WHERE id = ? AND nonprofit_id = ?",
                (status, reject_reason, staff["id"], request_id, staff["nonprofit_id"]),
            )
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_TRIGGER:
                raise  # not one of our rules, so not safe to show
            current = self.get_assistance_request(request_id)["status"]  # tells a retry what happened
            raise ServiceError(f"{error} This request is {current}.") from None
        return self.get_assistance_request(request_id)  # NOT_FOUND if the UPDATE matched nothing

    def list_participants(self, search: str = "") -> list[Participant]:
        """List the people your nonprofit can assist, optionally only names containing the search text. Any role."""
        return self.db.execute(
            "SELECT id, name FROM participants"
            " WHERE nonprofit_id = ? AND instr(lower(name), lower(?)) ORDER BY id",
            (self.authorize()["nonprofit_id"], search),
        ).fetchall()

    def list_funds(self) -> list[Funding]:
        """List your nonprofit's funds with allocation, committed, paid and available cents. Any role."""
        return self.db.execute(
            f"SELECT {FUNDING_COLUMNS} FROM fund_summary WHERE nonprofit_id = ? ORDER BY fund_id",
            (self.authorize()["nonprofit_id"],),
        ).fetchall()

    def get_funding_summary(self, fund_id: str | None = None) -> Funding:
        """Get allocation, committed, paid and available cents for one fund, or for all funds together. Any role."""
        funds = self.list_funds()
        if fund_id is None:
            columns = ("allocation_cents", "committed_cents", "paid_cents", "available_cents")
            totals = {column: sum(fund[column] for fund in funds) for column in columns}
            return {"fund_id": None, "name": "All funds", **totals}
        for fund in funds:
            if fund["fund_id"] == fund_id:
                return fund
        raise ServiceError("NOT_FOUND: no such fund.")

    def list_activity(self, request_id: RequestId | None = None) -> list[Activity]:
        """List who did or tried what, newest first, for one request or all of them. At most 200. Any role."""
        return self.db.execute(
            f"SELECT {ACTIVITY_COLUMNS} FROM activity WHERE nonprofit_id = ? AND (? IS NULL OR request_id = ?)"
            " ORDER BY at DESC, step DESC LIMIT 200",
            (self.authorize()["nonprofit_id"], request_id, request_id),
        ).fetchall()

    def list_assistance_requests(self, status: Status | None = None) -> list[Request]:
        """List your nonprofit's requests, newest first, optionally only those with one status. Any role."""
        # shortcut: returns every match, add paging when a nonprofit has thousands of requests
        return self.db.execute(
            f"SELECT {REQUEST_COLUMNS} FROM assistance_requests"
            " WHERE nonprofit_id = ? AND status = IFNULL(?, status) ORDER BY id DESC",
            (self.authorize()["nonprofit_id"], status),
        ).fetchall()

    def get_assistance_request(self, request_id: RequestId) -> Request:
        """Get one assistance request and its status. Any role."""
        request = self.db.execute(
            f"SELECT {REQUEST_COLUMNS} FROM assistance_requests WHERE id = ? AND nonprofit_id = ?",
            (request_id, self.authorize()["nonprofit_id"]),
        ).fetchone()
        if not request:
            raise ServiceError("NOT_FOUND: no such request.")
        return request

    def create_assistance_request(
        self, participant_id: str, fund_id: str, purpose: ShortText, amount_cents: Cents
    ) -> Request:
        """Submit a request. It starts as Pending and reserves no money. Case workers only."""
        with self._refusals_recorded("submit"):
            return self._create(participant_id, fund_id, purpose, amount_cents)

    def _create(self, participant_id: str, fund_id: str, purpose: str, amount_cents: int) -> Request:
        staff = self.authorize("case_worker")
        try:
            new = self.db.execute(
                "INSERT INTO assistance_requests"
                " (nonprofit_id, participant_id, fund_id, purpose, amount_cents, created_by)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (staff["nonprofit_id"], participant_id, fund_id, purpose, amount_cents, staff["id"]),
            )
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                raise
            raise ServiceError("NOT_FOUND: no such participant or fund.") from None
        return self.get_assistance_request(new.lastrowid)

    def approve_assistance_request(self, request_id: RequestId) -> Request:
        """Approve a Pending request, reserving its full amount in the fund. Program managers only."""
        with self._refusals_recorded("approve", request_id):
            return self._move(request_id, "program_manager", "Approved", "decided")

    def reject_assistance_request(self, request_id: RequestId, reason: ShortText) -> Request:
        """Reject a Pending request and record why. Funding is unchanged. Program managers only."""
        with self._refusals_recorded("reject", request_id):
            return self._move(request_id, "program_manager", "Rejected", "decided", reason)

    def record_payment(self, request_id: RequestId) -> Request:
        """Record the simulated full payment of an Approved request. Works once per request. Finance only."""
        with self._refusals_recorded("pay", request_id):
            return self._move(request_id, "finance", "Paid", "paid")
