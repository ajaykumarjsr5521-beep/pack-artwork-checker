"""Runs the automated check for one version: read the text (AI), then apply the rules (code)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, notify, workflow
from app.db import SessionLocal
from app.extraction.gemini import ExtractionError, get_extractor
from app.extraction.schema import Extraction
from app.models import ArtworkVersion, CheckRun, Finding, Product, utcnow
from app.observability import log_event
from app.rules import run_rules

# Tests replace this with a fake that returns recorded readings instead of calling Gemini.
extractor_factory = get_extractor


def cached_extraction(db: Session, sha256: str, model_name: str) -> dict | None:
    """Same file, same model: reuse the earlier reading instead of paying for another call."""
    run = db.scalar(
        select(CheckRun)
        .join(ArtworkVersion, CheckRun.version_id == ArtworkVersion.id)
        .where(ArtworkVersion.sha256 == sha256, CheckRun.status == "DONE", CheckRun.model_name == model_name)
        .order_by(CheckRun.id.desc())
        .limit(1)
    )
    return run.extraction if run else None


def run_check(db: Session, version: ArtworkVersion) -> CheckRun:
    run = CheckRun(version_id=version.id, status="RUNNING")
    db.add(run)
    db.commit()
    try:
        extractor = extractor_factory()
        if extractor is None:
            raise ExtractionError("GEMINI_API_KEY is not set, so the artwork could not be read")
        run.model_name = extractor.model_name
        data = cached_extraction(db, version.sha256, extractor.model_name)
        if data:
            extraction = Extraction.model_validate(data)
        else:
            extraction = extractor.extract(version.content, version.mime_type)
            run.model_name = getattr(extractor, "last_model", extractor.model_name)  # a fallback may have answered
        tokens = {} if data else dict(getattr(extractor, "last_usage", {}) or {})

        products = db.scalars(select(Product)).all()
        product, issues = run_rules(extraction, products, claim_checker=extractor)

        run.extraction = extraction.model_dump()
        for issue in issues:
            db.add(
                Finding(
                    check_run_id=run.id,
                    rule_id=issue.rule_id,
                    error_type=issue.error_type,
                    severity=issue.severity,
                    panel=issue.panel,
                    detail=issue.detail,
                )
            )
        if product is not None and version.artwork.product_id is None:
            version.artwork.product_id = next(p.id for p in products if p.code == product.code)
        run.status = "DONE"
        errors = sum(1 for i in issues if i.severity == "ERROR")
        audit.record(
            db,
            "CHECK_COMPLETED",
            artwork_id=version.artwork_id,
            version_id=version.id,
            payload={
                "check_run_id": run.id,
                "errors": errors,
                "warnings": len(issues) - errors,
                "product": product.code if product else None,
                "cached": bool(data),
                "tokens": tokens,
            },
        )
    except Exception as e:  # any failure: say so clearly, and let humans review by eye
        db.rollback()
        reloaded = db.get(CheckRun, run.id)
        assert reloaded is not None  # it was committed before the try block
        run = reloaded
        run.status, run.error = "FAILED", str(e)[:1000]
        audit.record(
            db,
            "CHECK_FAILED",
            artwork_id=version.artwork_id,
            version_id=version.id,
            payload={"check_run_id": run.id, "error": run.error[:200]},
        )
    run.finished_at = utcnow()
    log_event("check finished", version_id=version.id, status=run.status, error=run.error)
    activated = workflow.start_review(db, version)
    db.commit()
    if activated:
        notify.notify_active_step(version.id)
    return run


def check_in_background(version_id: int) -> None:
    """Runs after the upload response is sent, with its own database session."""
    with SessionLocal() as db:
        version = db.get(ArtworkVersion, version_id)
        if version is not None:
            run_check(db, version)
