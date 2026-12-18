"""Create (or upgrade) the tables with Alembic migrations: python -m scripts.init_db

This is safe to run on a database that already has data: it only applies
migrations that have not run yet. To wipe everything and start over, use
data_gen.generate_ledger, which resets the database first.
"""
from pathlib import Path

from alembic import command
from alembic.config import Config

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    command.upgrade(Config(str(root / "alembic.ini")), "head")
    print("Database is at the latest migration.")
