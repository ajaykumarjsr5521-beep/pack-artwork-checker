"""Brings the database schema up to date by running Alembic migrations. Safe to run on every start."""

from alembic import command
from alembic.config import Config

from app.config import BASE_DIR
from app.db import engine


def alembic_config() -> Config:
    return Config(str(BASE_DIR / "alembic.ini"))


def init_db() -> None:
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
