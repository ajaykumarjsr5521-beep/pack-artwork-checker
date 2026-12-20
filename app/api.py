"""JSON API. Every route that changes something checks permissions in workflow.py."""

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, checking, notify, reports, throttle, views, workflow
from app.constants import StepStatus, VersionStatus
from app.db import get_db
from app.deps import current_user
from app.models import ApprovalStep, Artwork, ArtworkVersion, Product, User
from app.schemas import ProductOut
from app.security import make_token, verify_password

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    email: str
    password: str


class DecisionIn(BaseModel):
    comment: str | None = None


def run_or_http(fn, *args, **kwargs):
    """Turns a WorkflowError into the matching HTTP error."""
    try:
        return fn(*args, **kwargs)
    except workflow.WorkflowError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message) from e


def get_artwork(db: Session, code: str) -> Artwork:
    artwork = db.scalar(select(Artwork).where(Artwork.code == code.upper()))
    if artwork is None:
        raise HTTPException(status_code=404, detail=f"No artwork {code}")
    return artwork


def get_version(db: Session, version_id: int) -> ArtworkVersion:
    version = db.get(ArtworkVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    return version


# ---------------------------------------------------------------- login
@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "-"
    wait = throttle.seconds_blocked(body.email, ip)
    if wait:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed logins. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        throttle.record_failure(body.email, ip)
        raise HTTPException(status_code=401, detail="Wrong email or password")
    throttle.record_success(body.email, ip)
    return {"token": make_token(user.id), "user": {"id": user.id, "name": user.name, "role": user.role}}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


# ---------------------------------------------------------------- products
@router.get("/products", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return db.scalars(select(Product).order_by(Product.code)).all()


# ---------------------------------------------------------------- artworks and versions
@router.get("/artworks")
def list_artworks(db: Session = Depends(get_db), _: User = Depends(current_user)):
    names = views.user_names(db)
    return [views.artwork_summary(db, a, names) for a in db.scalars(select(Artwork).order_by(Artwork.code))]


@router.post("/artworks/{code}/versions", status_code=201)
async def upload(
    code: str,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    data = await file.read(workflow.MAX_FILE_BYTES + 1)
    version = run_or_http(workflow.upload_version, db, user, code, file.filename or "", data, title)
    # Answer at once; the check (AI call + rules) runs after the response is sent.
    background.add_task(checking.check_in_background, version.id)
    return {
        "version_id": version.id,
        "artwork": version.artwork.code,
        "version_no": version.version_no,
        "status": version.status,
    }


@router.get("/artworks/{code}")
def artwork_detail(code: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    artwork = get_artwork(db, code)
    names = views.user_names(db)
    return {
        **views.artwork_summary(db, artwork, names),
        "versions": [views.version_view(db, v, names) for v in reversed(artwork.versions)],
        "history": views.history(db, artwork, names),
    }


@router.get("/versions/{version_id}")
def version_detail(version_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    return views.version_view(db, get_version(db, version_id), views.user_names(db))


@router.get("/versions/{version_id}/file")
def version_file(version_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    version = get_version(db, version_id)
    return Response(
        content=version.content,
        media_type=version.mime_type,
        headers={"Content-Disposition": f'inline; filename="{version.file_name}"'},
    )


@router.post("/versions/{version_id}/check")
def rerun_check(version_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if user.role not in workflow.UPLOAD_ROLES | {"admin"}:
        raise HTTPException(status_code=403, detail="Only design or admin can re-run a check")
    run = checking.run_check(db, get_version(db, version_id))
    return {"check_run_id": run.id, "status": run.status, "error": run.error}


@router.post("/versions/{version_id}/approve")
def approve(
    version_id: int,
    body: DecisionIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    version = run_or_http(workflow.approve, db, version_id, user, body.comment)
    if version.status == VersionStatus.IN_REVIEW:  # the next step is now active: tell them
        background.add_task(notify.notify_active_step, version.id)
    return views.version_view(db, version, views.user_names(db))


@router.post("/versions/{version_id}/reject")
def reject(version_id: int, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    version = run_or_http(workflow.reject, db, version_id, user, body.comment or "")
    return views.version_view(db, version, views.user_names(db))


@router.get("/versions/{version_id}/report.csv", response_class=PlainTextResponse)
def version_report(version_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    version = get_version(db, version_id)
    return PlainTextResponse(reports.to_csv(reports.rows_for_version(db, version)), media_type="text/csv")


@router.get("/queue")
def my_queue(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """What is waiting on me: active steps for my role, except versions I uploaded."""
    steps = db.scalars(
        select(ApprovalStep).where(ApprovalStep.status == StepStatus.ACTIVE, ApprovalStep.role == user.role)
    ).all()
    out = []
    for step in steps:
        version = db.get(ArtworkVersion, step.version_id)
        if version is not None and version.uploaded_by != user.id:
            out.append(
                {
                    "artwork": version.artwork.code,
                    "version_id": version.id,
                    "version_no": version.version_no,
                    "step_no": step.step_no,
                    "waiting_since": views.as_utc(step.activated_at),
                }
            )
    return sorted(out, key=lambda x: x["waiting_since"])


# ---------------------------------------------------------------- history and export
@router.get("/audit/verify")
def verify(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return audit.verify_chain(db)


@router.get("/export/check_results.csv", response_class=PlainTextResponse)
def export(
    codes: str | None = Query(None, description="Comma separated, e.g. A01,A02. Default: all"),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
):
    """Latest version of each artwork, in the brief's format."""
    wanted = {c.strip().upper() for c in codes.split(",")} if codes else None
    rows = []
    for artwork in db.scalars(select(Artwork).order_by(Artwork.code)):
        if artwork.versions and (wanted is None or artwork.code in wanted):
            rows += reports.rows_for_version(db, artwork.versions[-1])
    return PlainTextResponse(reports.to_csv(rows), media_type="text/csv")
