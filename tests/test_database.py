"""What the database does when something goes wrong underneath the service."""

import sqlite3
import subprocess
import sys

import pytest
from test_mcp import call, error

from bonterra.database import connect, reset, upgrade
from bonterra.service import Service

STEPS = [  # (status before, who acts, tool, status after, balance after)
    ("Pending", "manager", "approve_assistance_request", "Approved", (30_000, 0, 970_000)),
    ("Approved", "finance", "record_payment", "Paid", (0, 30_000, 970_000)),
]
UNEXPECTED = "INTERNAL_ERROR: the server could not complete this call."


@pytest.mark.parametrize(("before", "who", "tool", "after", "balance"), STEPS)
def test_ac20_a_fault_halfway_rolls_everything_back(desk, before, who, tool, after, balance):
    """The fault hits after the row has been changed, inside the same statement."""
    request_id = desk.request(before)
    rows, money = desk.rows(), desk.balance()
    desk.manager.db.execute(
        "CREATE TRIGGER fault AFTER UPDATE ON assistance_requests"
        " BEGIN INSERT INTO nonprofits VALUES ('harbor', 'duplicate id'); END"
    )
    assert error(getattr(desk, who), tool, request_id=request_id) == UNEXPECTED
    assert (desk.rows(), desk.balance()) == (rows, money)
    desk.manager.db.execute("DROP TRIGGER fault")
    assert call(getattr(desk, who), tool, request_id=request_id)["status"] == after
    assert desk.balance() == balance


@pytest.mark.parametrize(("before", "who", "tool", "after", "balance"), STEPS)
def test_ac20_a_locked_database_changes_nothing_and_can_be_retried(desk, before, who, tool, after, balance):
    request_id = desk.request(before)
    rows, staff = desk.rows(), getattr(desk, who)
    assert staff.db.execute("PRAGMA busy_timeout").fetchone() == {"timeout": 5000}
    staff.db.execute("PRAGMA busy_timeout = 50")  # the real wait, shortened for the test
    other = connect(desk.path)
    other.execute("BEGIN IMMEDIATE")
    assert error(staff, tool, request_id=request_id) == UNEXPECTED
    other.execute("ROLLBACK")
    other.close()
    assert desk.rows() == rows
    assert call(staff, tool, request_id=request_id)["status"] == after
    assert desk.balance() == balance


def test_ac20_a_process_that_dies_before_committing_leaves_no_trace(desk):
    request_id = desk.request()
    rows = desk.rows()
    crash = (
        "import os, pathlib, sys; from bonterra.service import Service;"
        "manager = Service(pathlib.Path(sys.argv[1]), 'harbor-manager'); manager.db.execute('BEGIN');"
        "print(manager.approve_assistance_request(int(sys.argv[2]))['status'], flush=True); os._exit(1)"
    )
    died = subprocess.run(
        [sys.executable, "-c", crash, str(desk.path), str(request_id)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert (died.returncode, died.stdout.strip()) == (1, "Approved")  # it got that far, then died
    assert desk.rows() == rows
    assert desk.manager.approve_assistance_request(request_id)["status"] == "Approved"


@pytest.mark.parametrize(
    "change",
    [
        "amount_cents = 1",
        "purpose = 'x'",
        "fund_id = 'fund-harbor-transit'",
        "participant_id = 'part-harbor-2'",
    ],
)
@pytest.mark.parametrize("status", ["Pending", "Approved"])
def test_ac22_a_submitted_request_cannot_be_edited(desk, status, change):
    """No tool can edit a request. The database refuses it too, so no future code can."""
    desk.request(status)
    before = desk.rows()
    with pytest.raises(sqlite3.IntegrityError, match="cannot be edited"):
        desk.manager.db.execute(f"UPDATE assistance_requests SET {change}")
    assert desk.rows() == before


def test_a_staff_identity_cannot_exist_twice(desk):
    with pytest.raises(sqlite3.IntegrityError):
        desk.manager.db.execute("INSERT INTO staff VALUES ('harbor-manager', 'river', 'Impostor', 'finance')")


def test_reset_restores_the_sample_data_even_while_servers_are_connected(desk):
    desk.request("Paid")
    reset(desk.path)
    for staff in (desk.manager, desk.login("harbor-finance")):  # connected before, and after
        assert staff.list_assistance_requests() == []
        assert staff.get_funding_summary()["available_cents"] == 1_050_000


OLD_TABLES = """
DROP VIEW activity; DROP TABLE refusals; DROP TABLE sessions; DROP TABLE logins;
CREATE TABLE plain AS SELECT * FROM assistance_requests;
ALTER TABLE plain DROP COLUMN reject_reason;
PRAGMA foreign_keys = OFF; DROP VIEW fund_summary; DROP TABLE assistance_requests;
ALTER TABLE plain RENAME TO assistance_requests;
"""


def test_ac29_upgrade_keeps_every_record_and_leaves_a_backup(desk):
    for status in ("Pending", "Approved", "Rejected", "Paid"):
        desk.request(status)
    rows, money = desk.rows(), desk.balance()
    desk.manager.db.executescript(OLD_TABLES)  # what a v2.1 database held
    backup = upgrade(desk.path)
    expected = [
        {**row, "reject_reason": "No reason recorded" if row["reject_reason"] else None} for row in rows
    ]
    manager = desk.login("harbor-manager")
    assert manager.db.execute("SELECT * FROM assistance_requests").fetchall() == expected
    assert desk.balance() == money
    assert manager.approve_assistance_request(1)["status"] == "Approved"
    assert backup.exists()
    assert upgrade(desk.path) is None  # a second run does nothing
    assert len(desk.rows()) == 4


def test_ac29_upgrade_never_overwrites_an_earlier_backup(desk):
    desk.manager.db.execute("DROP TABLE sessions")
    desk.path.with_name("test.before-upgrade.db").write_text("precious")
    with pytest.raises(FileExistsError):
        upgrade(desk.path)
    assert desk.path.with_name("test.before-upgrade.db").read_text() == "precious"


def test_reset_repairs_a_damaged_database_file(desk, tmp_path):
    damaged = tmp_path / "damaged.db"
    damaged.write_bytes(b"This is not a SQLite file. " * 500)
    reset(damaged)
    assert len(Service(damaged, "harbor-manager").list_funds()) == 2
