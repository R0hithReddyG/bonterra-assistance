"""Creating requests and moving them through the lifecycle."""

import sqlite3

import pytest

ACTIONS = {
    "approve": lambda desk, request_id: desk.manager.approve_assistance_request(request_id),
    "reject": lambda desk, request_id: desk.manager.reject_assistance_request(request_id, "Not eligible"),
    "pay": lambda desk, request_id: desk.finance.record_payment(request_id),
}
ALLOWED = {("Pending", "approve"): "Approved", ("Pending", "reject"): "Rejected", ("Approved", "pay"): "Paid"}


def test_ac1_new_request_is_pending_and_reserves_nothing(desk):
    request = desk.worker.create_assistance_request("part-harbor-1", "fund-harbor-rent", "May rent", 30_000)
    assert (request["status"], request["amount_cents"], request["purpose"]) == ("Pending", 30_000, "May rent")
    assert request["created_by"] == "harbor-caseworker"
    assert desk.balance() == (0, 0, 1_000_000)


@pytest.mark.parametrize(
    ("participant", "fund"), [("nobody", "fund-harbor-rent"), ("part-harbor-1", "no-such-fund")]
)
def test_unknown_participant_or_fund_is_refused(desk, participant, fund):
    with desk.refused("NOT_FOUND"):
        desk.worker.create_assistance_request(participant, fund, "May rent", 30_000)


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("status", ["Pending", "Approved", "Rejected", "Paid"])
def test_ac4_ac5_only_the_allowed_transitions_work(desk, status, action):
    """All 12 combinations, so this includes repeated approvals, rejections and payments."""
    request_id = desk.request(status)
    if (status, action) in ALLOWED:
        assert ACTIONS[action](desk, request_id)["status"] == ALLOWED[status, action]
    else:
        with desk.refused("INVALID_STATE", f"This request is {status}."):  # a retry learns what happened
            ACTIONS[action](desk, request_id)


def test_ac23_every_role_can_read_why_a_request_was_rejected(desk):
    rejected, paid = desk.request("Rejected"), desk.request("Paid")
    for staff in (desk.worker, desk.manager, desk.finance):
        assert staff.get_assistance_request(rejected)["reject_reason"] == "Not eligible"
        assert staff.get_assistance_request(paid)["reject_reason"] is None


@pytest.mark.parametrize("change", ["status = 'Rejected'", "status = 'Approved', reject_reason = 'why'"])
def test_ac23_the_database_ties_a_reason_to_every_rejection_and_nothing_else(desk, change):
    desk.request()
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        desk.manager.db.execute(f"UPDATE assistance_requests SET {change}")
    assert desk.rows()[0]["status"] == "Pending"


def test_ac24_history_shows_every_step_and_every_refused_attempt(desk):
    request_id = desk.request("Paid")
    with desk.refused("INVALID_STATE"):
        desk.finance.record_payment(request_id)
    with desk.refused("FORBIDDEN"):
        desk.finance.create_assistance_request("part-harbor-1", "fund-harbor-rent", "x", 1)
    with desk.refused("NOT_FOUND"):
        desk.manager.approve_assistance_request(999)
    history = [(a["staff_id"], a["action"], a["result"]) for a in desk.worker.list_activity(request_id)]
    assert sorted(history) == [
        ("harbor-caseworker", "submit", "done"),
        ("harbor-finance", "pay", "INVALID_STATE"),
        ("harbor-finance", "pay", "done"),
        ("harbor-manager", "approve", "done"),
    ]
    assert len(desk.worker.list_activity()) == 6
    assert desk.login("river-manager").list_activity() == []


def test_decision_and_payment_record_who_did_them(desk):
    request = desk.worker.get_assistance_request(desk.request("Paid"))
    assert (request["decided_by"], request["paid_by"]) == ("harbor-manager", "harbor-finance")
    assert request["decided_at"] and request["paid_at"]
