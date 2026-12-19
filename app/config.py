"""All settings come from environment variables, so no secret ever lives in the code."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Reads a local .env file if there is one. On the server the variables are set in the host's settings.
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        # No database configured: use a local SQLite file.
        return f"sqlite:///{BASE_DIR / 'local.db'}"
    # Supabase gives "postgresql://..."; SQLAlchemy needs to be told to use the psycopg 3 driver.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url
