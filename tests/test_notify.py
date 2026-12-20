"""FR-042: when a step becomes active, that role is told; failures never block the workflow."""

import json
from pathlib import Path

import httpx
import pytest

from app import notify
from app.config import settings

ART = Path(__file__).parent.parent / "data" / "artworks"


@pytest.fixture()
def outbox(monkeypatch):
    """Captures what would be sent to Resend."""
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append({"auth": request.headers["authorization"], **json.loads(request.content)})
        return httpx.Response(200, json={"id": "test"})

    monkeypatch.setattr(notify, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(settings, "resend_api_key", "re_test")
    monkeypatch.setattr(settings, "notify_from", "checker@example.com")
    return sent


def upload(client, headers, code, name):
    files = {"file": (name, (ART / name).read_bytes(), "image/png")}
    return client.post(f"/api/artworks/{code}/versions", headers=headers, files=files).json()["version_id"]


def actions(client, headers, code):
    return [e for e in client.get(f"/api/artworks/{code}", headers=headers).json()["history"]]


def test_design_lead_is_emailed_when_check_finishes(client, login, outbox):
    designer = login("designer")
    upload(client, designer, "A08", "A08_Hyaluronic_Moisturiser.png")
    assert len(outbox) == 1
    assert outbox[0]["to"] == ["design.lead@example.com"]
    assert outbox[0]["auth"] == "Bearer re_test"
    assert "A08 v1" in outbox[0]["subject"] and "/artworks/A08" in outbox[0]["text"]
    sent = [e for e in actions(client, designer, "A08") if e["action"] == "NOTIFICATION_SENT"]
    assert sent[0]["payload"]["channel"] == "email"


def test_next_role_is_emailed_after_approval(client, login, outbox):
    v = upload(client, login("designer"), "A12", "A12_Vitamin_C_Day_Cream.png")
    client.post(f"/api/versions/{v}/approve", headers=login("design_lead"), json={})
    assert [m["to"] for m in outbox] == [["design.lead@example.com"], ["brand@example.com"]]


def test_uploader_is_not_told_to_review_their_own_version(client, login, outbox):
    upload(client, login("design_lead"), "A01", "A01_Red_Vine_Face_Serum.png")
    assert outbox == []  # the only design lead is the uploader


def test_without_email_settings_it_is_only_logged(client, login):
    designer = login("designer")
    upload(client, designer, "A01", "A01_Red_Vine_Face_Serum.png")
    sent = [e for e in actions(client, designer, "A01") if e["action"] == "NOTIFICATION_SENT"]
    assert sent[0]["payload"]["channel"] == "log"


def test_failed_email_does_not_block_review(client, login, monkeypatch):
    def broken(request):
        return httpx.Response(500, text="down")

    monkeypatch.setattr(notify, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(broken)))
    monkeypatch.setattr(settings, "resend_api_key", "re_test")
    monkeypatch.setattr(settings, "notify_from", "checker@example.com")
    designer = login("designer")
    v = upload(client, designer, "A05", "A05_Vitamin_C_Day_Cream.png")
    assert client.get(f"/api/versions/{v}", headers=designer).json()["waiting_on"] == "design_lead"
    assert any(e["action"] == "NOTIFICATION_FAILED" for e in actions(client, designer, "A05"))
    assert client.get("/api/audit/verify", headers=designer).json()["ok"] is True


def test_screen_approval_notifies_next_role_once(client, login, outbox):
    v = upload(client, login("designer"), "A12", "A12_Vitamin_C_Day_Cream.png")
    r = client.post(
        "/login", data={"email": "design.lead@example.com", "password": "test-password"}, follow_redirects=False
    )
    client.cookies.set("session", r.cookies["session"])
    client.post(f"/versions/{v}/approve", data={"comment": ""}, follow_redirects=False)
    client.post(f"/versions/{v}/approve", data={"comment": ""}, follow_redirects=False)  # refused: not their turn now
    assert [m["to"] for m in outbox] == [["design.lead@example.com"], ["brand@example.com"]]
