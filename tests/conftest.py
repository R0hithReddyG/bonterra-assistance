from contextlib import contextmanager

import pytest

from bonterra.database import reset
from bonterra.service import Service, ServiceError


class Desk:
    """A fresh seeded database, with Harbor's three staff members already logged in."""

    def __init__(self, path):
        self.path = path
        self.sessions = []
        self.worker = self.login("harbor-caseworker")
        self.manager = self.login("harbor-manager")
        self.finance = self.login("harbor-finance")

    def login(self, staff_id):
        self.sessions.append(Service(self.path, staff_id))
        return self.sessions[-1]

    def request(self, status="Pending", cents=30_000, fund="fund-harbor-rent"):
        """Create a request, bring it to the given status, and return its id."""
        request_id = self.worker.create_assistance_request("part-harbor-1", fund, "May rent", cents)["id"]
        if status == "Rejected":
            self.manager.reject_assistance_request(request_id, "Not eligible")
        if status in ("Approved", "Paid"):
            self.manager.approve_assistance_request(request_id)
        if status == "Paid":
            self.finance.record_payment(request_id)
        return request_id

    def balance(self, fund="fund-harbor-rent"):
        """(committed, paid, available) in cents"""
        summary = self.manager.get_funding_summary(fund)
        return summary["committed_cents"], summary["paid_cents"], summary["available_cents"]

    def rows(self):
        return self.manager.db.execute("SELECT * FROM assistance_requests").fetchall()

    @contextmanager
    def refused(self, code, detail=""):
        """The action must fail with this code and change nothing (FIN-004)."""
        before = self.rows()
        with pytest.raises(ServiceError, match=f"^{code}: .*{detail}"):
            yield
        assert self.rows() == before


@pytest.fixture
def desk(tmp_path):
    reset(tmp_path / "test.db")
    desk = Desk(tmp_path / "test.db")
    yield desk
    for session in desk.sessions:
        session.db.close()
