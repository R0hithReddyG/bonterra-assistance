"""Balances, overspending and exact money."""

import sqlite3

import pytest

TRANSIT = "fund-harbor-transit"  # $500.00


def test_ac2_ac3_approval_reserves_and_payment_does_not_reduce_available_again(desk):
    request_id = desk.request(cents=30_000)
    desk.manager.approve_assistance_request(request_id)
    assert desk.balance() == (30_000, 0, 970_000)
    desk.finance.record_payment(request_id)
    assert desk.balance() == (0, 30_000, 970_000)


def test_ac4_rejection_leaves_funding_unchanged(desk):
    desk.request("Rejected")
    assert desk.balance() == (0, 0, 1_000_000)


def test_ac6_ac7_fund_can_be_emptied_but_not_overspent(desk):
    desk.request("Approved", 30_000, TRANSIT)
    too_much = desk.request("Pending", 20_001, TRANSIT)
    with desk.refused("INSUFFICIENT_FUNDS"):
        desk.manager.approve_assistance_request(too_much)
    desk.request("Approved", 20_000, TRANSIT)
    assert desk.balance(TRANSIT) == (50_000, 0, 0)


def test_paid_money_still_counts_against_the_fund(desk):
    desk.request("Paid", 50_000, TRANSIT)
    one_cent = desk.request("Pending", 1, TRANSIT)
    with desk.refused("INSUFFICIENT_FUNDS"):
        desk.manager.approve_assistance_request(one_cent)


def test_ac16_nonprofit_summary_is_the_sum_of_its_funds(desk):
    desk.request("Approved", 20_000, TRANSIT)
    desk.request("Paid", 30_000)
    assert desk.worker.get_funding_summary() == {
        "fund_id": None,
        "name": "All funds",
        "allocation_cents": 1_050_000,
        "committed_cents": 20_000,
        "paid_cents": 30_000,
        "available_cents": 1_000_000,
    }


@pytest.mark.parametrize("cents", [0, -1, 10.5])
def test_database_itself_refuses_amounts_that_are_not_positive_whole_cents(desk, cents):
    with pytest.raises(sqlite3.IntegrityError):
        desk.worker.create_assistance_request("part-harbor-1", "fund-harbor-rent", "May rent", cents)
    assert desk.rows() == []


def test_one_cent_is_the_smallest_request(desk):
    desk.request("Approved", 1)
    assert desk.balance() == (1, 0, 999_999)


def test_pending_requests_may_exceed_the_fund_but_approvals_may_not(desk):
    requests = [desk.request("Pending", 20_000, TRANSIT) for _ in range(5)]  # $1,000 asked of $500
    assert desk.balance(TRANSIT) == (0, 0, 50_000)
    for request_id in requests[:2]:
        desk.manager.approve_assistance_request(request_id)
    for request_id in requests[2:] * 2:  # trying again does not help either
        with desk.refused("INSUFFICIENT_FUNDS"):
            desk.manager.approve_assistance_request(request_id)
    assert desk.balance(TRANSIT) == (40_000, 0, 10_000)


def add_fund(desk, cents):
    desk.manager.db.execute("INSERT INTO funds VALUES ('new', 'harbor', 'New fund', ?)", (cents,))


def test_a_fund_with_no_allocation_approves_nothing(desk):
    add_fund(desk, 0)
    request_id = desk.request("Pending", 1, "new")
    with desk.refused("INSUFFICIENT_FUNDS"):
        desk.manager.approve_assistance_request(request_id)


def test_huge_amounts_stay_exact_to_the_cent(desk):
    huge = 2**53 + 1  # the first whole number a float cannot hold
    add_fund(desk, huge + 1)
    request_id = desk.request("Approved", huge, "new")
    assert desk.balance("new") == (huge, 0, 1)
    desk.finance.record_payment(request_id)
    assert desk.balance("new") == (0, huge, 1)
    assert desk.manager.get_funding_summary()["paid_cents"] == huge


def test_uneven_amounts_add_up_to_exactly_the_allocation(desk):
    committed = paid = 0
    for number, cents in enumerate([1, 33, 3_333, 14_286, 32_347]):  # $500.00 in total
        request_id = desk.request("Approved", cents, TRANSIT)
        committed += cents
        assert desk.balance(TRANSIT) == (committed, paid, 50_000 - committed - paid)
        if number % 2:
            desk.finance.record_payment(request_id)
            committed, paid = committed - cents, paid + cents
            assert desk.balance(TRANSIT) == (committed, paid, 50_000 - committed - paid)
    assert desk.balance(TRANSIT)[2] == 0
