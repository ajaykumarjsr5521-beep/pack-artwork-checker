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
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


# Vision model used to read the text on the artwork (step 3).
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
# How much the model "thinks" before answering. Reading a label needs little, and less is faster and
# cheaper. Set to empty to leave it to the model's default (for models without this setting).
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip()

# Signs login tokens. Must be a long random string in production.
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")

# Password given to the demo users (one per role) when the users table is empty.
SEED_USER_PASSWORD = os.getenv("SEED_USER_PASSWORD", "").strip()
