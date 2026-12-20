"""The approval workflow (rule 4). Every permission is checked here, on the server,
so it holds whether the request comes from the screens or straight to the API."""

import hashlib
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.constants import (
    APPROVAL_ORDER,
    DESIGN_LEAD,
    DESIGNER,
    StepStatus,
    VersionStatus,
)
from app.models import ApprovalStep, Artwork, ArtworkVersion, CheckRun, User, utcnow
from app.observability import log_event

UPLOAD_ROLES = {DESIGNER, DESIGN_LEAD}
MAX_FILE_BYTES = 10 * 1024 * 1024
CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_\-]{0,29}$")


class WorkflowError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def sniff_image_type(data: bytes) -> str | None:
    """Trust the file's first bytes, not the name or the browser's content type."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


# ------------------------------------------------------------------ upload
def upload_version(
    db: Session, user: User, code: str, file_name: str, data: bytes, title: str | None = None
) -> ArtworkVersion:
    if user.role not in UPLOAD_ROLES:
        raise WorkflowError(403, "Only designers and design leads can upload artwork")
    code = (code or "").strip().upper()
    if not CODE_RE.match(code):
        raise WorkflowError(400, "Artwork code must be letters, numbers, - or _ (for example A02)")
    if not data:
        raise WorkflowError(400, "The file is empty")
    if len(data) > MAX_FILE_BYTES:
        raise WorkflowError(413, "The file is larger than 10 MB")
    mime = sniff_image_type(data)
    if mime is None:
        raise WorkflowError(415, "Please upload a PNG, JPEG or WebP image")

    artwork = db.scalar(select(Artwork).where(Artwork.code == code))
    if artwork is None:
        artwork = Artwork(code=code, title=(title or file_name or code).strip()[:200], created_by=user.id)
        db.add(artwork)
        db.flush()
        audit.record(db, "ARTWORK_CREATED", artwork_id=artwork.id, actor_id=user.id, payload={"code": code})

    digest = hashlib.sha256(data).hexdigest()
    same = db.scalar(
        select(ArtworkVersion).where(ArtworkVersion.artwork_id == artwork.id, ArtworkVersion.sha256 == digest)
    )
    if same is not None:
        raise WorkflowError(409, f"This file is identical to version {same.version_no}; nothing changed")

    # Lock the artwork's versions so two uploads at once can't get the same number.
    existing = db.scalars(select(ArtworkVersion).where(ArtworkVersion.artwork_id == artwork.id).with_for_update()).all()
    version_no = max((v.version_no for v in existing), default=0) + 1

    # Older versions still in progress are replaced by this one. A READY_TO_PRINT version
    # stays ready (it may be printing) until this new one is approved.
    for old in existing:
        if old.status in (VersionStatus.CHECKING, VersionStatus.IN_REVIEW, VersionStatus.CHANGES_REQUESTED):
            old.status = VersionStatus.SUPERSEDED
            for step in old.steps:
                if step.status in (StepStatus.WAITING, StepStatus.ACTIVE):
                    step.status = StepStatus.CANCELLED
            audit.record(
                db,
                "VERSION_SUPERSEDED",
                artwork_id=artwork.id,
                version_id=old.id,
                actor_id=user.id,
                payload={"version_no": old.version_no, "by_version_no": version_no},
            )

    version = ArtworkVersion(
        artwork_id=artwork.id,
        version_no=version_no,
        file_name=file_name[:255] or "artwork",
        mime_type=mime,
        content=data,
        sha256=digest,
        uploaded_by=user.id,
        status=VersionStatus.CHECKING,
    )
    db.add(version)
    db.flush()
    # All five steps exist from the start (rule 4: a new version restarts from step 1).
    for number, role in enumerate(APPROVAL_ORDER, start=1):
        db.add(ApprovalStep(version_id=version.id, step_no=number, role=role, status=StepStatus.WAITING))
    audit.record(
        db,
        "VERSION_UPLOADED",
        artwork_id=artwork.id,
        version_id=version.id,
        actor_id=user.id,
        payload={"version_no": version_no, "file_name": version.file_name, "sha256": digest},
    )
    db.commit()
    return version


def start_review(db: Session, version: ArtworkVersion) -> bool:
    """Called once the automated check has finished (or failed): it is now step 1's turn.
    Returns True if step 1 was activated (so someone should be told)."""
    if version.status != VersionStatus.CHECKING:
        return False  # superseded while the check was running, or a re-check
    version.status = VersionStatus.IN_REVIEW
    first = version.steps[0]
    first.status, first.activated_at = StepStatus.ACTIVE, utcnow()
    audit.record(
        db,
        "STEP_ACTIVATED",
        artwork_id=version.artwork_id,
        version_id=version.id,
        payload={"step_no": 1, "role": first.role},
    )
    return True


# ------------------------------------------------------------------ decisions
def _load_for_decision(db: Session, version_id: int, user: User) -> tuple[ArtworkVersion, ApprovalStep]:
    # Row lock: two people pressing Approve at the same moment are handled one after the other.
    version = db.scalar(select(ArtworkVersion).where(ArtworkVersion.id == version_id).with_for_update())
    if version is None:
        raise WorkflowError(404, "Version not found")
    if version.status != VersionStatus.IN_REVIEW:
        raise WorkflowError(409, f"This version is {version.status.replace('_', ' ').lower()}, not in review")
    active = next((s for s in version.steps if s.status == StepStatus.ACTIVE), None)
    if active is None:
        raise WorkflowError(409, "No approval step is active")
    if user.id == version.uploaded_by:
        raise WorkflowError(403, "You uploaded this version, so you cannot approve or reject it")
    if user.role != active.role:
        raise WorkflowError(403, f"It is the {active.role.replace('_', ' ')}'s turn, not yours")
    return version, active


def open_errors(db: Session, version: ArtworkVersion) -> int | None:
    """ERROR findings of the latest check. None if the check failed (nothing was checked)."""
    run = db.scalar(select(CheckRun).where(CheckRun.version_id == version.id).order_by(CheckRun.id.desc()).limit(1))
    if run is None or run.status != "DONE":
        return None
    return sum(1 for f in run.findings if f.severity == "ERROR")


def approve(db: Session, version_id: int, user: User, comment: str | None = None) -> ArtworkVersion:
    version, step = _load_for_decision(db, version_id, user)
    comment = (comment or "").strip()
    errors = open_errors(db, version)
    # Findings never block a human, but approving over them must be explained.
    if not comment and (errors is None or errors > 0):
        why = "the automated check did not finish" if errors is None else f"there are {errors} open findings"
        raise WorkflowError(400, f"A comment is required to approve because {why}")

    now = utcnow()
    step.status, step.decided_at, step.decided_by, step.comment = StepStatus.APPROVED, now, user.id, comment or None
    audit.record(
        db,
        "STEP_APPROVED",
        artwork_id=version.artwork_id,
        version_id=version.id,
        actor_id=user.id,
        payload={"step_no": step.step_no, "role": step.role, "comment": comment},
    )

    following = [s for s in version.steps if s.step_no == step.step_no + 1]
    if following:
        following[0].status, following[0].activated_at = StepStatus.ACTIVE, now
        audit.record(
            db,
            "STEP_ACTIVATED",
            artwork_id=version.artwork_id,
            version_id=version.id,
            payload={"step_no": following[0].step_no, "role": following[0].role},
        )
    else:
        # Last approval: this version becomes the one ready version of the artwork.
        previous_ready = db.scalars(
            select(ArtworkVersion).where(
                ArtworkVersion.artwork_id == version.artwork_id, ArtworkVersion.status == VersionStatus.READY_TO_PRINT
            )
        ).all()
        for old in previous_ready:
            old.status = VersionStatus.SUPERSEDED
            audit.record(
                db,
                "VERSION_SUPERSEDED",
                artwork_id=old.artwork_id,
                version_id=old.id,
                payload={"version_no": old.version_no, "by_version_no": version.version_no},
            )
        db.flush()  # free the "one ready version" slot before taking it
        version.status = VersionStatus.READY_TO_PRINT
        audit.record(
            db,
            "READY_TO_PRINT",
            artwork_id=version.artwork_id,
            version_id=version.id,
            actor_id=user.id,
            payload={"version_no": version.version_no},
        )
    log_event("step approved", version_id=version.id, step_no=step.step_no, user_id=user.id, status=version.status)
    db.commit()
    return version


def reject(db: Session, version_id: int, user: User, comment: str) -> ArtworkVersion:
    version, step = _load_for_decision(db, version_id, user)
    comment = (comment or "").strip()
    if not comment:
        raise WorkflowError(400, "A comment is required to reject, so design knows what to fix")
    now = utcnow()
    step.status, step.decided_at, step.decided_by, step.comment = StepStatus.REJECTED, now, user.id, comment
    for later in version.steps:
        if later.step_no > step.step_no:
            later.status = StepStatus.CANCELLED
    version.status = VersionStatus.CHANGES_REQUESTED
    audit.record(
        db,
        "STEP_REJECTED",
        artwork_id=version.artwork_id,
        version_id=version.id,
        actor_id=user.id,
        payload={"step_no": step.step_no, "role": step.role, "comment": comment},
    )
    log_event("step rejected", version_id=version.id, step_no=step.step_no, user_id=user.id)
    db.commit()
    return version


def waiting_count(db: Session) -> int:
    return (
        db.scalar(select(func.count()).select_from(ApprovalStep).where(ApprovalStep.status == StepStatus.ACTIVE)) or 0
    )
