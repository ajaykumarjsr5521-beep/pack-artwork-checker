import pytest
from sqlalchemy.exc import IntegrityError

from app.constants import VersionStatus
from app.models import Artwork, ArtworkVersion, User


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_all_eight_products_are_loaded(client, login):
    products = client.get("/api/products", headers=login("admin")).json()
    assert [p["code"] for p in products] == ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]


def test_product_values_are_parsed(client, login):
    by_code = {p["code"]: p for p in client.get("/api/products", headers=login("admin")).json()}
    p2 = by_code["P2"]
    assert p2["name"] == "Rosemary Hair Growth Oil"
    assert p2["mrp_inr"] == 449
    assert p2["net_quantity"] == "200 ml"
    assert p2["ingredients"][0] == "Ricinus Communis (Castor) Seed Oil"
    assert len(p2["ingredients"]) == 5
    # A claim with a comma inside must stay one claim.
    assert "Lightweight, non-sticky" in by_code["P1"]["approved_claims"]


def test_api_needs_login(client):
    assert client.get("/api/products").status_code == 401


def test_database_allows_only_one_ready_version_per_artwork(db):
    user = User(name="Dee", email="dee@test.local", role="designer")
    db.add(user)
    db.flush()
    artwork = Artwork(code="A02", title="Rosemary Hair Growth Oil", created_by=user.id)
    db.add(artwork)
    db.flush()
    for n in (1, 2):
        db.add(
            ArtworkVersion(
                artwork_id=artwork.id,
                version_no=n,
                file_name=f"v{n}.png",
                mime_type="image/png",
                content=b"x",
                sha256=str(n) * 64,
                uploaded_by=user.id,
                status=VersionStatus.READY_TO_PRINT,
            )
        )
    with pytest.raises(IntegrityError):
        db.commit()
