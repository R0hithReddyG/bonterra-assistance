"""Real races: every thread has its own connection and starts at the same instant."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from bonterra.service import Service, ServiceError

TRANSIT = "fund-harbor-transit"  # $500.00
ROUNDS = 10  # a race may only show up sometimes


def race(path, *attempts):
    """Run (staff_id, tool, *arguments) attempts together. Returns each new status or error code, sorted."""
    barrier = Barrier(len(attempts))

    def run(attempt):
        staff_id, tool, *arguments = attempt
        staff = Service(path, staff_id)
        try:
            barrier.wait()
            return getattr(staff, tool)(*arguments)["status"]
        except ServiceError as error:
            return str(error).split(":")[0]
        finally:
            staff.db.close()

    with ThreadPoolExecutor(len(attempts)) as pool:
        return sorted(pool.map(run, attempts))


def approve(request_id):
    return "harbor-manager", "approve_assistance_request", request_id


def reject(request_id):
    return "harbor-manager", "reject_assistance_request", request_id, "Not eligible"


def test_ac8_competing_approvals_cannot_overspend(desk):
    for _ in range(ROUNDS):
        desk.manager.db.execute("DELETE FROM assistance_requests")
        requests = [desk.request("Pending", 20_000, TRANSIT) for _ in range(10)]
        results = race(desk.path, *map(approve, requests))
        assert results == ["Approved"] * 2 + ["INSUFFICIENT_FUNDS"] * 8
        assert desk.balance(TRANSIT) == (40_000, 0, 10_000)


def test_ac8_two_300_dollar_requests_compete_for_500_dollars(desk):
    for _ in range(ROUNDS):
        desk.manager.db.execute("DELETE FROM assistance_requests")
        requests = [desk.request("Pending", 30_000, TRANSIT) for _ in range(2)]
        assert race(desk.path, *map(approve, requests)) == ["Approved", "INSUFFICIENT_FUNDS"]
        assert desk.balance(TRANSIT) == (30_000, 0, 20_000)


def test_ac9_competing_payments_pay_once(desk):
    payment = ("harbor-finance", "record_payment", desk.request("Approved"))
    assert race(desk.path, *[payment] * 10) == ["INVALID_STATE"] * 9 + ["Paid"]
    assert desk.balance() == (0, 30_000, 970_000)


def test_ac9_competing_approvals_of_one_request_reserve_once(desk):
    assert race(desk.path, *[approve(desk.request())] * 10) == ["Approved"] + ["INVALID_STATE"] * 9
    assert desk.balance() == (30_000, 0, 970_000)


def test_ac19_approving_and_rejecting_one_request_together_has_one_winner(desk):
    for _ in range(ROUNDS):
        desk.manager.db.execute("DELETE FROM assistance_requests")
        request_id = desk.request()
        results = race(desk.path, *[approve(request_id), reject(request_id)] * 5)
        (winner,) = [result for result in results if result != "INVALID_STATE"]
        assert desk.worker.get_assistance_request(request_id)["status"] == winner
        assert desk.balance() == ((30_000, 0, 970_000) if winner == "Approved" else (0, 0, 1_000_000))


def test_simultaneous_approvals_all_succeed_when_there_is_enough_money(desk):
    requests = [desk.request() for _ in range(10)]
    assert race(desk.path, *map(approve, requests)) == ["Approved"] * 10
    assert desk.balance() == (300_000, 0, 700_000)


def test_simultaneous_submissions_are_all_stored(desk):
    submit = ("harbor-caseworker", "create_assistance_request", "part-harbor-1", TRANSIT, "bus pass", 100)
    assert race(desk.path, *[submit] * 10) == ["Pending"] * 10
    assert len({row["id"] for row in desk.rows()}) == 10
