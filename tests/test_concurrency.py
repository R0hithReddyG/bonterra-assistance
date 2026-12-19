"""Real races: every thread has its own connection and starts at the same instant."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from bonterra.service import Service, ServiceError

TRANSIT = "fund-harbor-transit"  # $500.00


def race(path, staff_id, tool, request_ids):
    barrier = Barrier(len(request_ids))

    def attempt(request_id):
        staff = Service(path, staff_id)
        try:
            barrier.wait()
            return getattr(staff, tool)(request_id)["status"]
        except ServiceError as error:
            return str(error).split(":")[0]
        finally:
            staff.db.close()

    with ThreadPoolExecutor(len(request_ids)) as pool:
        return sorted(pool.map(attempt, request_ids))


def test_ac8_competing_approvals_cannot_overspend(desk):
    for _ in range(10):  # a race may only show up sometimes
        desk.manager.db.execute("DELETE FROM assistance_requests")
        requests = [desk.request("Pending", 20_000, TRANSIT) for _ in range(10)]
        results = race(desk.path, "harbor-manager", "approve_assistance_request", requests)
        assert results == ["Approved"] * 2 + ["INSUFFICIENT_FUNDS"] * 8
        assert desk.balance(TRANSIT) == (40_000, 0, 10_000)


def test_ac9_competing_payments_pay_once(desk):
    results = race(desk.path, "harbor-finance", "record_payment", [desk.request("Approved")] * 10)
    assert results == ["INVALID_STATE"] * 9 + ["Paid"]
    assert desk.balance() == (0, 30_000, 970_000)
