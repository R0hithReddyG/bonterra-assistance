"""Roles, nonprofit isolation and identity."""

import pytest

from bonterra.service import ServiceError

CREATE = ("create_assistance_request", "part-harbor-1", "fund-harbor-rent", "rent", 100)


def writes(desk):
    pending, approved = desk.request("Pending"), desk.request("Approved")
    return {
        "case_worker": [CREATE],
        "program_manager": [
            ("approve_assistance_request", pending),
            ("reject_assistance_request", pending, "Not eligible"),
        ],
        "finance": [("record_payment", approved)],
    }


def test_ac10_each_write_is_refused_for_every_other_role(desk):
    sessions = {"case_worker": desk.worker, "program_manager": desk.manager, "finance": desk.finance}
    for role, calls in writes(desk).items():
        for other in sessions.keys() - {role}:
            for tool, *args in calls:
                with desk.refused("FORBIDDEN"):
                    getattr(sessions[other], tool)(*args)


@pytest.mark.parametrize("staff_id", ["harbor-caseworker", "harbor-manager", "harbor-finance"])
def test_ac10_every_role_can_read(desk, staff_id):
    staff = desk.login(staff_id)
    pending, approved = desk.request("Pending"), desk.request("Approved")
    assert [p["name"] for p in staff.list_participants()] == ["Ana Torres", "Ben Okafor"]
    assert [p["name"] for p in staff.list_participants("OKA")] == ["Ben Okafor"]
    assert [f["fund_id"] for f in staff.list_funds()] == ["fund-harbor-rent", "fund-harbor-transit"]
    assert [r["id"] for r in staff.list_assistance_requests()] == [approved, pending]
    assert [r["id"] for r in staff.list_assistance_requests("Pending")] == [pending]
    assert staff.get_assistance_request(pending)["id"] == pending
    assert staff.get_funding_summary("fund-harbor-rent")["committed_cents"] == 30_000


def test_ac11_another_nonprofits_records_look_missing(desk):
    river = {role: desk.login(f"river-{role}") for role in ("caseworker", "manager", "finance")}
    pending, approved = desk.request("Pending"), desk.request("Approved")
    for staff, tool, *args in [
        ("manager", "get_assistance_request", pending),
        ("manager", "approve_assistance_request", pending),
        ("manager", "reject_assistance_request", pending, "Not eligible"),
        ("manager", "get_funding_summary", "fund-harbor-rent"),
        ("finance", "record_payment", approved),
        ("caseworker", "create_assistance_request", "part-river-1", "fund-harbor-rent", "rent", 100),
        ("caseworker", "create_assistance_request", "part-harbor-1", "fund-river-general", "rent", 100),
    ]:
        with desk.refused("NOT_FOUND"):
            getattr(river[staff], tool)(*args)


def test_ac11_lists_and_totals_show_only_your_own_nonprofit(desk):
    desk.request("Approved")
    river = desk.login("river-manager")
    assert river.list_assistance_requests() == []
    assert [p["id"] for p in river.list_participants()] == ["part-river-1", "part-river-2"]
    assert [f["fund_id"] for f in river.list_funds()] == ["fund-river-general", "fund-river-utility"]
    assert river.get_funding_summary()["committed_cents"] == 0


@pytest.mark.parametrize("staff_id", [None, "", " ", "nobody"])
def test_ac12_missing_or_unknown_identity_is_refused(desk, staff_id):
    stranger = desk.login(staff_id)
    with desk.refused("UNAUTHENTICATED"):
        stranger.list_funds()
    with desk.refused("UNAUTHENTICATED"):
        stranger.create_assistance_request(*CREATE[1:])


def test_ac11_guessing_an_id_does_not_reveal_whether_it_exists(desk):
    river, messages = desk.login("river-manager"), []
    for request_id in (desk.request(), 999):  # Harbor's real request, and one that does not exist
        with pytest.raises(ServiceError) as refusal:
            river.get_assistance_request(request_id)
        messages.append(str(refusal.value))
    assert messages[0] == messages[1]
