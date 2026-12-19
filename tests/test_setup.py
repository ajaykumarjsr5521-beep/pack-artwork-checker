import pytest
from sqlalchemy.exc import IntegrityError

from app.constants import VersionStatus
from app.models import Artwork, ArtworkVersion, User


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_all_eight_products_are_loaded(client):
    products = client.get("/products").json()
    assert [p["code"] for p in products] == ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]


def test_product_values_are_parsed(client):
    p2 = client.get("/products/P2").json()
    assert p2["name"] == "Rosemary Hair Growth Oil"
    assert p2["mrp_inr"] == 449
    assert p2["net_quantity"] == "200 ml"
    assert p2["ingredients"][0] == "Ricinus Communis (Castor) Seed Oil"
    assert len(p2["ingredients"]) == 5
    # A claim with a comma inside must stay one claim.
    assert "Lightweight, non-sticky" in client.get("/products/P1").json()["approved_claims"]


def test_unknown_product_is_404(client):
    assert client.get("/products/P99").status_code == 404


def test_database_allows_only_one_ready_version_per_artwork(db):
    user = User(name="Dee", email="dee@test.local", role="designer")
    db.add(user)
    db.flush()
    artwork = Artwork(code="A02", title="Rosemary Hair Growth Oil", created_by=user.id)
    db.add(artwork)
    db.flush()
    for n in (1, 2):
        db.add(ArtworkVersion(
            artwork_id=artwork.id, version_no=n, file_name=f"v{n}.png", file_path=f"v{n}.png",
            sha256=str(n) * 64, uploaded_by=user.id, status=VersionStatus.READY_TO_PRINT,
        ))
    with pytest.raises(IntegrityError):
        db.commit()
