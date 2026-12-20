import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

# Tests always use a fresh SQLite file and fake settings, never the real database or keys.
HERE = Path(__file__).parent
TEST_DB = HERE / "test.db"
# Set TEST_DATABASE_URL to run the same tests against a throwaway Postgres.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{TEST_DB}"
os.environ["SEED_USER_PASSWORD"] = "test-password"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["GEMINI_API_KEY"] = ""
os.environ["APP_ENV"] = "test"
sys.path.insert(0, str(HERE.parent))

ARTWORKS = HERE.parent / "data" / "artworks"
FIXTURES = json.loads((HERE / "fixtures" / "extractions.json").read_text())


class FakeExtractor:
    """Stands in for Gemini: returns the recorded reading for each known artwork image."""

    model_name = "recorded-fixtures"

    def __init__(self):
        self.calls = 0
        self.by_hash = {}
        for path in ARTWORKS.glob("*.png"):
            code = "A02_v2" if "_v2_" in path.name else path.name[:3]
            self.by_hash[hashlib.sha256(path.read_bytes()).hexdigest()] = FIXTURES[code]

    def extract(self, image, mime_type="image/png"):
        from app.extraction.gemini import ExtractionError
        from app.extraction.schema import Extraction

        self.calls += 1
        data = self.by_hash.get(hashlib.sha256(image).hexdigest())
        if data is None:
            raise ExtractionError("no recorded reading for this image")
        return Extraction.model_validate(data)

    def same_meaning(self, claim, approved):
        from app.extraction.schema import ClaimMeaning

        return ClaimMeaning(same_meaning=False, reason="recorded: not the same")


@pytest.fixture()
def fake_extractor(monkeypatch):
    from app import checking

    fake = FakeExtractor()
    monkeypatch.setattr(checking, "extractor_factory", lambda: fake)
    return fake


@pytest.fixture()
def client(fake_extractor):
    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app import throttle
    from app.db import Base, engine
    from app.main import app

    throttle.reset()

    # Start every test from an empty database; startup then runs the migrations.
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    with TestClient(app) as c:  # "with" runs the startup code (tables, products, demo users)
        yield c


@pytest.fixture()
def db(client):
    from app.db import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture()
def login(client):
    """login('designer') -> headers for that demo user."""
    emails = {
        "designer": "designer@example.com",
        "design_lead": "design.lead@example.com",
        "brand_manager": "brand@example.com",
        "regulatory": "regulatory@example.com",
        "quality": "quality@example.com",
        "print_vendor": "print.vendor@example.com",
        "admin": "admin@example.com",
    }

    def _login(role):
        r = client.post("/api/login", json={"email": emails[role], "password": "test-password"})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return _login
