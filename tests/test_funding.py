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
