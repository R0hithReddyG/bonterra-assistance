"""Creating requests and moving them through the lifecycle."""

import pytest

ACTIONS = {
    "approve": lambda desk, request_id: desk.manager.approve_assistance_request(request_id),
    "reject": lambda desk, request_id: desk.manager.reject_assistance_request(request_id),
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


def test_decision_and_payment_record_who_did_them(desk):
    request = desk.worker.get_assistance_request(desk.request("Paid"))
    assert (request["decided_by"], request["paid_by"]) == ("harbor-manager", "harbor-finance")
    assert request["decided_at"] and request["paid_at"]
