"""SQLite connection, and the setup/reset that is kept separate from server startup."""

import os
import sqlite3
from pathlib import Path

HERE = Path(__file__).parent
DB_PATH = Path(os.environ.get("COMMUNITY_BRIDGE_DB") or HERE.parents[1] / "data" / "community-bridge.db")


def connect(path: Path) -> sqlite3.Connection:
    """Open an existing database. mode=rw makes SQLite fail rather than create a missing one."""
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=rw", uri=True, isolation_level=None)  # autocommit
    db.row_factory = lambda cursor, row: {
        column[0]: value for column, value in zip(cursor.description, row, strict=True)
    }
    db.execute("PRAGMA foreign_keys = ON")
    return db


def reset(path: Path) -> None:
    """Empty the database and rebuild it with seed data. Done in place, so running servers can stay connected."""
    db = sqlite3.connect(path)
    db.setconfig(sqlite3.SQLITE_DBCONFIG_RESET_DATABASE)
    db.execute("VACUUM")  # with the flag above, this erases everything
    db.setconfig(sqlite3.SQLITE_DBCONFIG_RESET_DATABASE, False)
    db.executescript((HERE / "schema.sql").read_text() + (HERE / "seed.sql").read_text())
    db.close()
