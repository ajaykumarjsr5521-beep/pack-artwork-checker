"""Database connection. Every request gets its own session, closed when the request ends."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

DATABASE_URL = settings.sqlalchemy_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    # SQLite needs this when FastAPI uses the connection from another thread.
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
    # Drops dead connections (free Postgres tiers close idle ones).
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency: open a session for one request and always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
