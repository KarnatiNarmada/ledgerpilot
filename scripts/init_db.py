"""Create all tables. Run once: python -m scripts.init_db

Week 2 replaces this with Alembic migrations, which track every schema change.
"""
from app.db import engine
from app.models import Base

if __name__ == "__main__":
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    print("Tables created:", ", ".join(sorted(Base.metadata.tables)))
