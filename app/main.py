"""FastAPI app: the entry point. Run locally with: uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import api, web
from app.config import SEED_USER_PASSWORD
from app.db import SessionLocal, get_db
from app.seed import seed_products, seed_users
from app.setup_db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # On startup: make sure the tables exist, the product master is loaded and demo users exist.
    init_db()
    with SessionLocal() as db:
        seed_products(db)
        seed_users(db, SEED_USER_PASSWORD)
    yield


app = FastAPI(title="Pack Artwork Checker", version="1.0.0", lifespan=lifespan)
app.include_router(api.router)
app.include_router(web.router)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """Used by the host to check the app is up, and by me to check the database answers."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
