"""Delete the local database and rebuild it with seed data."""

from bonterra.database import DB_PATH, reset

reset(DB_PATH)
print(f"Database ready at {DB_PATH}")
