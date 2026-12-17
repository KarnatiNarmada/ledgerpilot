import os

# Tests always use a throwaway SQLite file, never your real database.
os.environ["DATABASE_URL"] = "sqlite:///data/pytest.db"
