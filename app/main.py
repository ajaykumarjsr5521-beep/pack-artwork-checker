"""FastAPI app: the entry point. Run locally with: uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import api, observability, web
from app.config import settings
from app.db import SessionLocal, get_db
from app.observability import log_event
from app.seed import seed_products, seed_users
from app.setup_db import init_db

observability.setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # On startup: bring the schema up to date, load the product master, create demo users.
    init_db()
    with SessionLocal() as db:
        products = seed_products(db)
        users = seed_users(db, settings.seed_user_password)
    log_event(
        "started",
        env=settings.app_env,
        products=products,
        demo_users_created=users,
        model=settings.gemini_model,
        ai_enabled=bool(settings.gemini_api_key),
    )
    yield


app = FastAPI(title="Pack Artwork Checker", version="1.1.0", lifespan=lifespan)
observability.install(app)
app.include_router(api.router)
app.include_router(web.router)


@app.get("/health", tags=["ops"])
def health():
    """Liveness: the process is up. Used by the host's health check."""
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
def ready(db: Session = Depends(get_db)):
    """Readiness: the database answers and the schema is at the latest migration."""
    try:
        db.execute(text("SELECT 1"))
        revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:
        return JSONResponse({"status": "not ready", "reason": "database unavailable"}, status_code=503)
    return {"status": "ready", "schema_revision": revision}
