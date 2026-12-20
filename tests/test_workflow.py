"""The brief's review test, end to end through the API: v1 rejected twice, v2 approved by all five."""

from pathlib import Path

ART = Path(__file__).parent.parent / "data" / "artworks"


def upload(client, headers, code, filename):
    path = ART / filename
    return client.post(
        f"/api/artworks/{code}/versions", headers=headers, files={"file": (filename, path.read_bytes(), "image/png")}
    )


def test_full_review_of_a02(client, login):
    designer, lead = login("designer"), login("design_lead")
    brand, reg, qa, vendor = login("brand_manager"), login("regulatory"), login("quality"), login("print_vendor")

    # v1 is uploaded and checked (the check runs right after the response).
    r = upload(client, designer, "A02", "A02_Rosemary_Hair_Growth_Oil.png")
    assert r.status_code == 201
    v1 = r.json()["version_id"]
    detail = client.get(f"/api/versions/{v1}", headers=designer).json()
    assert detail["status"] == "IN_REVIEW" and detail["waiting_on"] == "design_lead"
    assert [f["error_type"] for f in detail["check"]["findings"] if f["severity"] == "ERROR"] == ["MRP_MISMATCH"]

    # Permissions: the designer can't approve; brand can't jump ahead of the design lead.
    assert client.post(f"/api/versions/{v1}/approve", headers=designer, json={"comment": "ok"}).status_code == 403
    assert client.post(f"/api/versions/{v1}/approve", headers=brand, json={"comment": "ok"}).status_code == 403
    # Approving over an open problem needs a comment; rejecting always needs one.
    assert client.post(f"/api/versions/{v1}/approve", headers=lead, json={}).status_code == 400
    assert client.post(f"/api/versions/{v1}/reject", headers=lead, json={"comment": " "}).status_code == 400

    # Design lead approves with a note, then brand rejects with a comment.
    assert (
        client.post(
            f"/api/versions/{v1}/approve", headers=lead, json={"comment": "Layout fine, MRP for brand"}
        ).status_code
        == 200
    )
    r = client.post(f"/api/versions/{v1}/reject", headers=brand, json={"comment": "MRP must be Rs 449"})
    assert r.status_code == 200 and r.json()["status"] == "CHANGES_REQUESTED"
    assert client.post(f"/api/versions/{v1}/approve", headers=reg, json={"comment": "x"}).status_code == 409

    # Same file again is refused; v2 is a new version that restarts at step 1.
    assert upload(client, designer, "A02", "A02_Rosemary_Hair_Growth_Oil.png").status_code == 409
    v2 = upload(client, designer, "A02", "A02_v2_Rosemary_Hair_Growth_Oil.png").json()["version_id"]
    assert client.get(f"/api/versions/{v1}", headers=designer).json()["status"] == "SUPERSEDED"
    detail = client.get(f"/api/versions/{v2}", headers=designer).json()
    assert detail["check"]["findings"] == [] and detail["waiting_on"] == "design_lead"

    # Clean version: no comment needed. All five approve in order.
    for headers in (lead, brand, reg, qa):
        assert client.post(f"/api/versions/{v2}/approve", headers=headers, json={}).status_code == 200
        assert client.get(f"/api/versions/{v2}", headers=designer).json()["status"] == "IN_REVIEW"
    r = client.post(f"/api/versions/{v2}/approve", headers=vendor, json={"comment": "Printable"})
    assert r.json()["status"] == "READY_TO_PRINT"

    # History: every step has who, when and how long; the audit chain is intact.
    art = client.get("/api/artworks/A02", headers=designer).json()
    assert art["ready_version"] == 2
    steps = art["versions"][0]["steps"]
    assert all(s["status"] == "APPROVED" and s["decided_by"] and s["seconds_taken"] is not None for s in steps)
    assert art["versions"][1]["steps"][1]["comment"] == "MRP must be Rs 449"
    actions = [e["action"] for e in art["history"]]
    assert actions.count("STEP_REJECTED") == 1 and actions[-1] == "READY_TO_PRINT"
    assert client.get("/api/audit/verify", headers=designer).json()["ok"] is True


def test_design_lead_cannot_approve_own_upload(client, login):
    lead = login("design_lead")
    v = upload(client, lead, "A08", "A08_Hyaluronic_Moisturiser.png").json()["version_id"]
    r = client.post(f"/api/versions/{v}/approve", headers=lead, json={})
    assert r.status_code == 403 and "uploaded" in r.json()["detail"]


def test_reviewers_cannot_upload(client, login):
    r = upload(client, login("regulatory"), "A01", "A01_Red_Vine_Face_Serum.png")
    assert r.status_code == 403


def test_non_image_is_refused(client, login):
    r = client.post(
        "/api/artworks/A99/versions",
        headers=login("designer"),
        files={"file": ("notes.png", b"hello, not an image", "image/png")},
    )
    assert r.status_code == 415


def test_unseen_artwork_does_not_crash(client, login, fake_extractor):
    # An image with no recorded reading behaves like a model failure: the check fails
    # clearly and the version still goes to review, where people check it by eye.
    import struct
    import zlib

    def tiny_png():
        raw = b"\x00\xff\xff\xff"

        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))

        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )

    designer, lead = login("designer"), login("design_lead")
    r = client.post(
        "/api/artworks/NEW1/versions", headers=designer, files={"file": ("new.png", tiny_png(), "image/png")}
    )
    v = r.json()["version_id"]
    detail = client.get(f"/api/versions/{v}", headers=designer).json()
    assert detail["check"]["status"] == "FAILED" and detail["status"] == "IN_REVIEW"
    assert client.post(f"/api/versions/{v}/approve", headers=lead, json={}).status_code == 400  # needs a comment
    csv_text = client.get(f"/api/versions/{v}/report.csv", headers=designer).text
    assert "CHECK_FAILED" in csv_text


def test_new_ready_version_replaces_old_ready_version(client, login):
    designer = login("designer")
    approvers = [login(r) for r in ("design_lead", "brand_manager", "regulatory", "quality", "print_vendor")]

    def approve_all(version_id):
        for h in approvers:
            assert (
                client.post(f"/api/versions/{version_id}/approve", headers=h, json={"comment": "ok"}).status_code == 200
            )

    v1 = upload(client, designer, "X1", "A01_Red_Vine_Face_Serum.png").json()["version_id"]
    approve_all(v1)
    v2 = upload(client, designer, "X1", "A12_Vitamin_C_Day_Cream.png").json()["version_id"]
    # While v2 is in review, v1 stays ready (it may already be printing).
    assert client.get(f"/api/versions/{v1}", headers=designer).json()["status"] == "READY_TO_PRINT"
    approve_all(v2)
    assert client.get(f"/api/versions/{v1}", headers=designer).json()["status"] == "SUPERSEDED"
    assert client.get("/api/artworks/X1", headers=designer).json()["ready_version"] == 2


def test_tampering_with_history_is_detected(client, login, db):
    import pytest
    from sqlalchemy import text

    from app.db import IS_SQLITE

    designer = login("designer")
    upload(client, designer, "A01", "A01_Red_Vine_Face_Serum.png")
    if not IS_SQLITE:
        # In Postgres the trigger refuses the edit outright.
        with pytest.raises(Exception, match="append-only"):
            db.execute(text("UPDATE audit_events SET action = 'X' WHERE id = 1"))
        return
    assert client.get("/api/audit/verify", headers=designer).json()["ok"] is True
    # Someone edits an old event directly in the database (SQLite has no trigger to stop it).
    db.execute(text('UPDATE audit_events SET payload = \'{"code": "A99"}\' WHERE id = 1'))
    db.commit()
    result = client.get("/api/audit/verify", headers=designer).json()
    assert result["ok"] is False and result["broken_at"] == 1


def test_export_matches_brief_format(client, login):
    designer = login("designer")
    upload(client, designer, "A01", "A01_Red_Vine_Face_Serum.png")
    upload(client, designer, "A06", "A06_Matte_Sunscreen_SPF_50.png")
    lines = client.get("/api/export/check_results.csv", headers=designer).text.strip().splitlines()
    assert lines[0] == "artwork,error_type,detail"
    assert lines[1] == "A01,NONE,"
    assert {line.split(",")[1] for line in lines[2:]} == {"MISSING_BATCH_NO", "MISSING_EXPIRY"}


def test_check_reuses_earlier_reading_of_same_file(client, login, fake_extractor):
    designer = login("designer")
    upload(client, designer, "A01", "A01_Red_Vine_Face_Serum.png")
    upload(client, designer, "COPY", "A01_Red_Vine_Face_Serum.png")
    assert fake_extractor.calls == 1


def test_screens_load(client, login):
    r = client.post(
        "/login", data={"email": "designer@example.com", "password": "test-password"}, follow_redirects=False
    )
    assert r.status_code == 303
    client.cookies.set("session", r.cookies["session"])
    upload(client, login("designer"), "A04", "A04_Rosemary_Anti_Hair_Fall_Shampoo.png")
    assert "Upload artwork" in client.get("/").text
    page = client.get("/artworks/A04").text
    assert "MEDICAL_CLAIM" in page and "3.2" in page
    assert "History intact" in client.get("/audit").text
