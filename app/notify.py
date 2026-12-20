"""'Your turn' notifications (FR-042).

When an approval step becomes active, everyone with that role (except the uploader) is told.
With RESEND_API_KEY set, by email through Resend's HTTP API; otherwise it is only logged.
A failed notification is recorded but never blocks or undoes the workflow.
"""

import httpx
from sqlalchemy import select

from app import audit
from app.config import settings
from app.constants import StepStatus
from app.db import SessionLocal
from app.models import ApprovalStep, ArtworkVersion, User
from app.observability import log, log_event

RESEND_URL = "https://api.resend.com/emails"


def http_client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=10)


def compose(version: ArtworkVersion, step: ApprovalStep) -> tuple[str, str]:
    role = step.role.replace("_", " ")
    code = version.artwork.code
    subject = f"Your turn: {code} v{version.version_no} needs the {role}'s review"
    link = f"{settings.app_base_url.rstrip('/')}/artworks/{code}"
    body = (
        f"{code} ({version.artwork.title}) version {version.version_no} is waiting on the {role} "
        f"(step {step.step_no} of 5).\n\nReview it here: {link}\n"
    )
    return subject, body


def send_email(recipients: list[str], subject: str, body: str) -> None:
    with http_client() as client:
        resp = client.post(
            RESEND_URL,
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={"from": settings.notify_from, "to": recipients, "subject": subject, "text": body},
        )
    resp.raise_for_status()


def notify_active_step(version_id: int) -> None:
    """Runs after the response (background task), with its own database session."""
    with SessionLocal() as db:
        version = db.get(ArtworkVersion, version_id)
        if version is None:
            return
        step = db.scalar(
            select(ApprovalStep).where(ApprovalStep.version_id == version_id, ApprovalStep.status == StepStatus.ACTIVE)
        )
        if step is None:
            return
        recipients = sorted(
            db.scalars(select(User.email).where(User.role == step.role, User.id != version.uploaded_by)).all()
        )
        subject, body = compose(version, step)
        channel, ok, error = "log", True, None
        if settings.resend_api_key and settings.notify_from and recipients:
            channel = "email"
            try:
                send_email(recipients, subject, body)
            except Exception as e:  # a notification must never break the workflow
                ok, error = False, str(e)[:200]
                log.warning("notification failed", extra={"fields": {"version_id": version_id, "error": error}})
        log_event("notification", version_id=version_id, role=step.role, channel=channel, ok=ok, to=len(recipients))
        audit.record(
            db,
            "NOTIFICATION_SENT" if ok else "NOTIFICATION_FAILED",
            artwork_id=version.artwork_id,
            version_id=version.id,
            payload={
                "step_no": step.step_no,
                "role": step.role,
                "channel": channel,
                "recipients": len(recipients),
                "error": error,
            },
        )
        db.commit()
