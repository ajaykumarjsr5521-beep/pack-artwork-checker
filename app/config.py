"""All settings come from environment variables (or a local .env file), validated at startup.

No secret ever lives in the code. In production the app refuses to start with unsafe settings.
"""

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DEV_SECRET = "dev-only-change-me"  # noqa: S105  (a placeholder that production refuses, not a real secret)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    # Postgres URL (Supabase "Session pooler" URI). Empty = local SQLite file.
    database_url: str = ""

    # Vision model used to read the artwork (Google Gemini).
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    # Used in order when the main model stays overloaded. Comma separated; empty = no fallback.
    gemini_fallback_models: str = "gemini-3.6-flash"
    # How much the model "thinks" first. Reading a label needs little; less is faster and cheaper.
    # Empty = the model's default (for models without this setting).
    gemini_thinking_level: str = "low"

    # Signs login tokens. A long random string in production.
    secret_key: str = DEV_SECRET
    # Password for the demo users (one per role), used only when the users table is empty.
    seed_user_password: str = ""

    # Failed logins allowed per email and address before a pause (NFR-001).
    login_max_failures: int = 5
    login_window_seconds: int = 300

    # "Your turn" emails (FR-042). Empty key = notifications are only logged.
    resend_api_key: str = ""
    notify_from: str = ""
    # Link used in emails. On Render it is picked up from RENDER_EXTERNAL_URL automatically.
    app_base_url: str = Field(
        "http://127.0.0.1:8000", validation_alias=AliasChoices("APP_BASE_URL", "RENDER_EXTERNAL_URL")
    )

    @model_validator(mode="after")
    def safe_in_production(self) -> "Settings":
        if self.app_env == "production":
            problems = []
            if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
                problems.append("SECRET_KEY must be set to a random string of at least 32 characters")
            if not self.database_url:
                problems.append("DATABASE_URL must point to Postgres")
            if problems:
                raise ValueError("Unsafe production settings: " + "; ".join(problems))
        return self

    def sqlalchemy_url(self) -> str:
        url = self.database_url.strip()
        if not url:
            return f"sqlite:///{BASE_DIR / 'local.db'}"
        # Supabase gives "postgresql://..."; tell SQLAlchemy to use the psycopg 3 driver.
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


settings = Settings()
