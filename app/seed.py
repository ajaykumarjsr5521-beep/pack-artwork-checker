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


def seed_products(db: Session, csv_path=DATA_DIR / "product_master.csv") -> int:
    """Insert new products and update existing ones by code. Returns how many rows were read."""
    count = 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            product = db.scalar(select(Product).where(Product.code == row["product_code"]))
            if product is None:
                product = Product(code=row["product_code"])
                db.add(product)
            product.name = row["product_name"].strip()
            product.variant = row["variant"].strip()
            product.net_quantity = row["net_quantity"].strip()
            product.mrp_inr = Decimal(row["mrp_inr"])
            product.ingredients = split_list(row["ingredients_in_order"])
            product.approved_claims = split_list(row["approved_claims"])
            count += 1
    db.commit()
    return count


if __name__ == "__main__":
    from app.setup_db import init_db

    init_db()
    with SessionLocal() as session:
        print(f"Seeded {seed_products(session)} products")
