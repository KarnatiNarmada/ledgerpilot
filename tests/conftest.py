import os

# Tests always use a throwaway database, never your real one.
# Default: a SQLite file. To test against Postgres: TEST_DATABASE_URL=postgresql://... python -m pytest
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite:///data/pytest.db")
