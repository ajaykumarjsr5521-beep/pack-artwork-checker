"""Phase 3: settings validation, request IDs, security headers, login throttling, readiness (NFR-001, NFR-005)."""

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_production_refuses_default_secret_and_missing_database():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(app_env="production", secret_key="dev-only-change-me", database_url="postgresql://x")
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(app_env="production", secret_key="x" * 40, database_url="")


def test_production_accepts_safe_settings():
    s = Settings(app_env="production", secret_key="x" * 40, database_url="postgres://u:p@host/db")
    assert s.sqlalchemy_url().startswith("postgresql+psycopg://")


def test_every_response_has_request_id_and_security_headers(client):
    r = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["X-Request-ID"] == "abc-123"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


def test_unsafe_request_id_is_replaced(client):
    r = client.get("/health", headers={"X-Request-ID": "<script>"})
    assert r.headers["X-Request-ID"] != "<script>"


def test_docs_page_still_loads_without_csp(client):
    r = client.get("/docs")
    assert r.status_code == 200 and "Content-Security-Policy" not in r.headers


def test_ready_reports_schema_revision(client):
    body = client.get("/ready").json()
    assert body["status"] == "ready" and body["schema_revision"]


def test_repeated_failed_logins_are_throttled(client):
    wrong = {"email": "designer@example.com", "password": "wrong"}
    for _ in range(5):
        assert client.post("/api/login", json=wrong).status_code == 401
    r = client.post("/api/login", json=wrong)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    # Even the right password waits until the pause is over.
    right = {"email": "designer@example.com", "password": "test-password"}
    assert client.post("/api/login", json=right).status_code == 429


def test_successful_login_clears_failures(client):
    wrong = {"email": "brand@example.com", "password": "wrong"}
    for _ in range(4):
        client.post("/api/login", json=wrong)
    assert (
        client.post("/api/login", json={"email": "brand@example.com", "password": "test-password"}).status_code == 200
    )
    for _ in range(4):
        assert client.post("/api/login", json=wrong).status_code == 401


def test_app_link_comes_from_render_when_not_set(monkeypatch):
    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://pack-artwork-checker.onrender.com")
    assert Settings().app_base_url == "https://pack-artwork-checker.onrender.com"
