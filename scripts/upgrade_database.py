"""Bring an older local database up to date without losing its records."""

from bonterra.database import DB_PATH, upgrade

backup = upgrade(DB_PATH)
print(f"Upgraded {DB_PATH}. The old version is at {backup}" if backup else "Already up to date.")
