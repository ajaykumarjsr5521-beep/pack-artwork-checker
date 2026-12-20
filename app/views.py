"""Turns database rows into plain dicts for the API and the screens (timings included)."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import StepStatus
from app.models import ApprovalStep, Artwork, ArtworkVersion, AuditEvent, CheckRun, User


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # SQLite returns times without a zone


def seconds_between(start, end) -> int | None:
    start, end = as_utc(start), as_utc(end)
    return int((end - start).total_seconds()) if start and end else None


def user_names(db: Session) -> dict[int, str]:
    return {u.id: f"{u.name} ({u.role.replace('_', ' ')})" for u in db.scalars(select(User))}


def latest_run(db: Session, version_id: int) -> CheckRun | None:
    return db.scalar(select(CheckRun).where(CheckRun.version_id == version_id).order_by(CheckRun.id.desc()).limit(1))


def step_view(step: ApprovalStep, names: dict) -> dict:
    now = datetime.now(UTC)
    return {
        "step_no": step.step_no,
        "role": step.role,
        "status": step.status,
        "decided_by": names.get(step.decided_by),
        "comment": step.comment,
        "activated_at": as_utc(step.activated_at),
        "decided_at": as_utc(step.decided_at),
        # How long the step took, or how long it has been waiting so far.
        "seconds_taken": seconds_between(step.activated_at, step.decided_at),
        "seconds_waiting": seconds_between(step.activated_at, now) if step.status == StepStatus.ACTIVE else None,
    }


def version_view(db: Session, version: ArtworkVersion, names: dict) -> dict:
    run = latest_run(db, version.id)
    active = next((s for s in version.steps if s.status == StepStatus.ACTIVE), None)
    ready_at = None
    if version.status == "READY_TO_PRINT":
        decided = [as_utc(s.decided_at) for s in version.steps if s.decided_at]
        ready_at = max((d for d in decided if d is not None), default=None)
    return {
        "id": version.id,
        "version_no": version.version_no,
        "file_name": version.file_name,
        "sha256": version.sha256,
        "status": version.status,
        "uploaded_by": names.get(version.uploaded_by),
        "uploaded_by_id": version.uploaded_by,
        "uploaded_at": as_utc(version.uploaded_at),
        "waiting_on": active.role if active else None,
        "seconds_upload_to_ready": seconds_between(version.uploaded_at, ready_at),
        "check": None
        if run is None
        else {
            "status": run.status,
            "model": run.model_name,
            "error": run.error,
            "finished_at": as_utc(run.finished_at),
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "error_type": f.error_type,
                    "severity": f.severity,
                    "panel": f.panel,
                    "detail": f.detail,
                }
                for f in run.findings
            ],
        },
        "steps": [step_view(s, names) for s in version.steps],
    }


def artwork_summary(db: Session, artwork: Artwork, names: dict) -> dict:
    latest = artwork.versions[-1] if artwork.versions else None
    ready = next((v.version_no for v in artwork.versions if v.status == "READY_TO_PRINT"), None)
    active = next((s for s in latest.steps if s.status == StepStatus.ACTIVE), None) if latest else None
    return {
        "code": artwork.code,
        "title": artwork.title,
        "product": artwork.product.code + " " + artwork.product.name if artwork.product else None,
        "latest_version": latest.version_no if latest else None,
        "latest_status": latest.status if latest else None,
        "ready_version": ready,
        "waiting_on": active.role if active else None,
        "waiting_since": as_utc(active.activated_at) if active else None,
    }


def history(db: Session, artwork: Artwork, names: dict) -> list[dict]:
    events = db.scalars(select(AuditEvent).where(AuditEvent.artwork_id == artwork.id).order_by(AuditEvent.id))
    versions = {v.id: v.version_no for v in artwork.versions}
    return [
        {
            "id": e.id,
            "at": as_utc(e.created_at),
            "action": e.action,
            "version_no": versions.get(e.version_id) if e.version_id else None,
            "by": names.get(e.actor_id, "System") if e.actor_id else "System",
            "payload": e.payload,
            "hash": e.hash,
        }
        for e in events
    ]
