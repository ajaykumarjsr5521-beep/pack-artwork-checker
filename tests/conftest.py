import os
import sys
from pathlib import Path

import pytest

# Tests always use a fresh SQLite file, never the real database.
TEST_DB = Path(__file__).parent / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.db import Base, engine
    from app.main import app

    Base.metadata.drop_all(engine)
    with TestClient(app) as c:  # "with" runs the startup code (tables + seed)
        yield c


@pytest.fixture()
def db(client):
    from app.db import SessionLocal

    with SessionLocal() as session:
        yield session
