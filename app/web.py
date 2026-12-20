"""Server-rendered screens. They call the same workflow functions as the API."""

from datetime import timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, checking, notify, throttle, views, workflow
from app.api import my_queue
from app.constants import VersionStatus
from app.db import get_db
from app.deps import COOKIE, optional_user
from app.models import Artwork, ArtworkVersion, User
from app.security import TOKEN_HOURS, make_token, verify_password

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
IST = timezone(timedelta(hours=5, minutes=30))


def ist(dt) -> str:
    utc = views.as_utc(dt)
    return utc.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST") if utc else ""


def duration(seconds) -> str:
    if seconds is None:
        return ""
    minutes, hours = seconds // 60, seconds // 3600
    if hours >= 24:
        return f"{hours // 24}d {hours % 24}h"
    if hours:
        return f"{hours}h {minutes % 60}m"
    return f"{minutes}m" if minutes else f"{seconds}s"


def label(value) -> str:
    return (value or "").replace("_", " ").capitalize()


templates.env.filters.update(ist=ist, duration=duration, label=label)


def page(request: Request, name: str, user: User | None, **context):
    context.update(user=user, msg=request.query_params.get("msg"), err=request.query_params.get("err"))
    return templates.TemplateResponse(request, name, context)


def back(url: str, msg: str | None = None, err: str | None = None) -> RedirectResponse:
    if msg:
        url += "?msg=" + quote(msg)
    elif err:
        url += "?err=" + quote(err)
    return RedirectResponse(url, status_code=303)


# ---------------------------------------------------------------- login
@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: User | None = Depends(optional_user)):
    return page(request, "login.html", user)


@router.post("/login")
def login_submit(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "-"
    wait = throttle.seconds_blocked(email, ip)
    if wait:
        return back("/login", err=f"Too many failed logins. Try again in {wait} seconds.")
    found = db.scalar(select(User).where(User.email == email.strip().lower()))
    if found is None or not verify_password(password, found.password_hash):
        throttle.record_failure(email, ip)
        return back("/login", err="Wrong email or password")
    throttle.record_success(email, ip)
    response = back("/")
    response.set_cookie(
        COOKIE,
        make_token(found.id),
        max_age=TOKEN_HOURS * 3600,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )
    return response


@router.post("/logout")
def logout():
    response = back("/login", msg="Logged out")
    response.delete_cookie(COOKIE)
    return response


# ---------------------------------------------------------------- dashboard
@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    if user is None:
        return back("/login")
    names = views.user_names(db)
    artworks = [views.artwork_summary(db, a, names) for a in db.scalars(select(Artwork).order_by(Artwork.code))]
    return page(
        request,
        "dashboard.html",
        user,
        artworks=artworks,
        queue=my_queue(db, user),
        can_upload=user.role in workflow.UPLOAD_ROLES,
    )


@router.post("/upload")
async def upload(
    background: BackgroundTasks,
    code: str = Form(...),
    title: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_user),
):
    if user is None:
        return back("/login")
    data = await file.read(workflow.MAX_FILE_BYTES + 1)
    try:
        version = workflow.upload_version(db, user, code, file.filename or "", data, title or None)
    except workflow.WorkflowError as e:
        return back("/", err=e.message)
    background.add_task(checking.check_in_background, version.id)
    return back(
        f"/artworks/{version.artwork.code}",
        msg=f"Version {version.version_no} uploaded. The automated check is running; refresh in a few seconds.",
    )


# ---------------------------------------------------------------- one artwork
@router.get("/artworks/{code}", response_class=HTMLResponse)
def artwork_page(
    code: str, request: Request, db: Session = Depends(get_db), user: User | None = Depends(optional_user)
):
    if user is None:
        return back("/login")
    artwork = db.scalar(select(Artwork).where(Artwork.code == code.upper()))
    if artwork is None:
        return back("/", err=f"No artwork {code}")
    names = views.user_names(db)
    return page(
        request,
        "artwork.html",
        user,
        artwork=views.artwork_summary(db, artwork, names),
        versions=[views.version_view(db, v, names) for v in reversed(artwork.versions)],
        history=views.history(db, artwork, names),
        can_upload=user.role in workflow.UPLOAD_ROLES,
    )


def _decide(fn, version_id: int, user: User | None, db: Session, comment: str):
    """Returns (redirect, version or None if the decision was refused)."""
    if user is None:
        return back("/login"), None
    try:
        version = fn(db, version_id, user, comment)
    except workflow.WorkflowError as e:
        db.rollback()
        found = db.get(ArtworkVersion, version_id)
        return back(f"/artworks/{found.artwork.code}" if found else "/", err=e.message), None
    redirect = back(
        f"/artworks/{version.artwork.code}",
        msg=f"Recorded: version {version.version_no} is now {label(version.status).lower()}",
    )
    return redirect, version


@router.post("/versions/{version_id}/approve")
def approve(
    version_id: int,
    background: BackgroundTasks,
    comment: str = Form(""),
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_user),
):
    response, version = _decide(workflow.approve, version_id, user, db, comment)
    if version is not None and version.status == VersionStatus.IN_REVIEW:  # the next step is now active
        background.add_task(notify.notify_active_step, version.id)
    return response


@router.post("/versions/{version_id}/reject")
def reject(
    version_id: int, comment: str = Form(""), db: Session = Depends(get_db), user: User | None = Depends(optional_user)
):
    return _decide(workflow.reject, version_id, user, db, comment)[0]


# ---------------------------------------------------------------- audit
@router.get("/audit", response_class=HTMLResponse)
def audit_page(request: Request, db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    if user is None:
        return back("/login")
    return page(request, "audit.html", user, result=audit.verify_chain(db))
