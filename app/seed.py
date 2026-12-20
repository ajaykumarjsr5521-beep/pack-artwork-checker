"""Loads product_master.csv into the products table. Run with: python -m app.seed"""

import csv
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.db import SessionLocal
from app.models import Product


def split_list(value: str) -> list[str]:
    # The CSV separates list items with ";" (claims can contain commas, e.g. "Lightweight, non-sticky").
    return [item.strip() for item in value.split(";") if item.strip()]


def read_products_csv(csv_path=DATA_DIR / "product_master.csv") -> list[dict]:
    """Reads the CSV into plain dicts with the same field names as the Product table."""
    with open(csv_path, newline="", encoding="utf-8") as f:
        return [
            {
                "code": row["product_code"].strip(),
                "name": row["product_name"].strip(),
                "variant": row["variant"].strip(),
                "net_quantity": row["net_quantity"].strip(),
                "mrp_inr": Decimal(row["mrp_inr"]),
                "ingredients": split_list(row["ingredients_in_order"]),
                "approved_claims": split_list(row["approved_claims"]),
            }
            for row in csv.DictReader(f)
        ]


def seed_products(db: Session, csv_path=DATA_DIR / "product_master.csv") -> int:
    """Insert new products and update existing ones by code. Returns how many rows were read."""
    rows = read_products_csv(csv_path)
    for row in rows:
        product = db.scalar(select(Product).where(Product.code == row["code"]))
        if product is None:
            product = Product(code=row["code"])
            db.add(product)
        for field, value in row.items():
            setattr(product, field, value)
    db.commit()
    return len(rows)


if __name__ == "__main__":
    from app.setup_db import init_db

    init_db()
    with SessionLocal() as session:
        print(f"Seeded {seed_products(session)} products")


DEMO_USERS = [
    ("Dev Designer", "designer@example.com", "designer"),
    ("Lata Design Lead", "design.lead@example.com", "design_lead"),
    ("Brij Brand Manager", "brand@example.com", "brand_manager"),
    ("Rhea Regulatory", "regulatory@example.com", "regulatory"),
    ("Kabir Quality", "quality@example.com", "quality"),
    ("Pooja Print Vendor", "print.vendor@example.com", "print_vendor"),
    ("Arun Admin", "admin@example.com", "admin"),
]


def seed_users(db: Session, password: str) -> int:
    """One demo user per role, only when there are no users yet and a password is configured."""
    from app.models import User
    from app.security import hash_password

    if not password or db.scalar(select(User).limit(1)) is not None:
        return 0
    for name, email, role in DEMO_USERS:
        db.add(User(name=name, email=email, role=role, password_hash=hash_password(password)))
    db.commit()
    return len(DEMO_USERS)
