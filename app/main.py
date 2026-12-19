"""FastAPI app: the entry point. Run locally with: uvicorn app.main:app --reload"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.models import Product
from app.schemas import ProductOut
from app.seed import seed_products
from app.setup_db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # On startup: make sure the tables exist and the product master is loaded.
    init_db()
    with SessionLocal() as db:
        seed_products(db)
    yield


app = FastAPI(title="Pack Artwork Checker", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """Used by the host to check the app is up, and by me to check the database answers."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/products", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db)):
    return db.scalars(select(Product).order_by(Product.code)).all()


@app.get("/products/{code}", response_model=ProductOut)
def get_product(code: str, db: Session = Depends(get_db)):
    product = db.scalar(select(Product).where(Product.code == code.upper()))
    if product is None:
        raise HTTPException(status_code=404, detail=f"No product with code {code}")
    return product
