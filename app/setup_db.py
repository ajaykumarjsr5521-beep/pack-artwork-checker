"""Creates the tables and applies Postgres-only protections. Safe to run more than once."""

from sqlalchemy import text

from app import models  # noqa: F401  (imports the tables so create_all can see them)
from app.config import BASE_DIR
from app.db import IS_SQLITE, Base, engine


def init_db() -> None:
    Base.metadata.create_all(engine)
    if not IS_SQLITE:
        sql = (BASE_DIR / "db" / "postgres_audit_guard.sql").read_text()
        with engine.begin() as conn:
            conn.execute(text(sql))
