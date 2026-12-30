"""SQLite connection, and the setup, reset and upgrade that are kept separate from server startup."""

import os
import sqlite3
from contextlib import closing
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
    _rebuild(path)


def upgrade(path: Path) -> Path | None:
    """Move an older database to the current tables, keeping its records. Returns the backup, or None if current."""
    db = connect(path)
    current = db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'sessions'").fetchone()
    backup = path.with_name(f"{path.stem}.before-upgrade.db")
    if not current:
        if backup.exists():
            raise FileExistsError(f"{backup} already exists. Move it away first, so it is not overwritten.")
        with closing(sqlite3.connect(backup)) as copy:
            db.backup(copy)
    db.close()
    if current:
        return None
    _rebuild(path, keep=backup)
    return backup


def _rebuild(path: Path, keep: Path | None = None) -> None:
    schema, seed = ((HERE / name).read_text(encoding="utf-8") for name in ("schema.sql", "seed.sql"))
    with closing(sqlite3.connect(path)) as db:
        db.setconfig(sqlite3.SQLITE_DBCONFIG_RESET_DATABASE)
        db.execute("VACUUM")  # with the flag above, this erases everything
        db.setconfig(sqlite3.SQLITE_DBCONFIG_RESET_DATABASE, False)
        db.executescript(schema)
        if keep:
            db.execute("ATTACH ? AS old", (str(keep),))
            for table in ("nonprofits", "staff", "participants", "funds", "assistance_requests"):
                columns = [row[1] for row in db.execute(f"PRAGMA old.table_info({table})")]
                names = values = ", ".join(columns)
                if table == "assistance_requests" and "reject_reason" not in columns:
                    names += ", reject_reason"
                    values += ", iif(status = 'Rejected', 'No reason recorded', NULL)"
                db.execute(f"INSERT INTO main.{table} ({names}) SELECT {values} FROM old.{table}")
            db.commit()
            db.execute("DETACH old")
        db.executescript(seed)
