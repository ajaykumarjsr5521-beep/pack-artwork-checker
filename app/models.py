"""Database tables.

How the tables fit together:
  Product 1--* Artwork 1--* ArtworkVersion 1--* CheckRun 1--* Finding
                                ArtworkVersion 1--* ApprovalStep
  AuditEvent is a separate, append-only log of everything that happens.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.constants import StepStatus, VersionStatus
from app.db import Base


def utcnow() -> datetime:
    # Store every time in UTC; the screens convert to IST.
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str] = mapped_column(String(30))  # one of constants.ROLES
    password_hash: Mapped[str | None] = mapped_column(String(200))  # never the password itself
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Product(Base):
    """One row per product in product_master.csv: the 'correct' values a pack is checked against."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # P1..P8
    name: Mapped[str] = mapped_column(String(200))
    variant: Mapped[str] = mapped_column(String(200))
    net_quantity: Mapped[str] = mapped_column(String(30))  # e.g. "30 ml"
    mrp_inr: Mapped[float] = mapped_column(Numeric(10, 2))
    ingredients: Mapped[list] = mapped_column(JSON)  # list of names, in order
    approved_claims: Mapped[list] = mapped_column(JSON)  # list of claim texts


class Artwork(Base):
    """A pack design, e.g. A02. It has one or more versions."""

    __tablename__ = "artworks"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))  # None if not matched
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    product: Mapped[Product | None] = relationship()
    versions: Mapped[list["ArtworkVersion"]] = relationship(
        back_populates="artwork", order_by="ArtworkVersion.version_no"
    )


class ArtworkVersion(Base):
    """One uploaded file. A new upload of the same artwork is a new version, never an overwrite."""

    __tablename__ = "artwork_versions"
    __table_args__ = (
        UniqueConstraint("artwork_id", "version_no"),
        # Rule 4: only one version of an artwork can be ready to print.
        # A partial unique index lets the database itself refuse a second one.
        Index(
            "one_ready_version_per_artwork",
            "artwork_id",
            unique=True,
            postgresql_where=text("status = 'READY_TO_PRINT'"),
            sqlite_where=text("status = 'READY_TO_PRINT'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    artwork_id: Mapped[int] = mapped_column(ForeignKey("artworks.id"))
    version_no: Mapped[int] = mapped_column(Integer)
    file_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(50))
    # The image itself is kept in the database (deferred: only loaded when asked for),
    # so files survive restarts of a free host whose disk is wiped.
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    sha256: Mapped[str] = mapped_column(String(64))  # fingerprint of the file
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(30), default=VersionStatus.CHECKING)

    artwork: Mapped[Artwork] = relationship(back_populates="versions")
    steps: Mapped[list["ApprovalStep"]] = relationship(order_by="ApprovalStep.step_no")
    check_runs: Mapped[list["CheckRun"]] = relationship(order_by="CheckRun.id")


class CheckRun(Base):
    """One automated check of a version: what the AI read, and when."""

    __tablename__ = "check_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("artwork_versions.id"))
    status: Mapped[str] = mapped_column(String(20), default="RUNNING")  # RUNNING, DONE, FAILED
    model_name: Mapped[str | None] = mapped_column(String(100))
    extraction: Mapped[dict | None] = mapped_column(JSON)  # the text fields read from the image
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    findings: Mapped[list["Finding"]] = relationship(order_by="Finding.id")


class Finding(Base):
    """One problem found by the automated check. Always names the rule it relates to."""

    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    check_run_id: Mapped[int] = mapped_column(ForeignKey("check_runs.id"))
    rule_id: Mapped[str] = mapped_column(String(10))  # e.g. "1.3"
    error_type: Mapped[str] = mapped_column(String(50))  # e.g. "MRP_MISMATCH"
    severity: Mapped[str] = mapped_column(String(10), default="ERROR")  # ERROR or WARNING
    panel: Mapped[str | None] = mapped_column(String(10))  # FRONT, BACK or None
    detail: Mapped[str] = mapped_column(Text)


class ApprovalStep(Base):
    """One of the five approvals for one version. Created all at once when the version is uploaded."""

    __tablename__ = "approval_steps"
    __table_args__ = (UniqueConstraint("version_id", "step_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("artwork_versions.id"))
    step_no: Mapped[int] = mapped_column(Integer)  # 1..5
    role: Mapped[str] = mapped_column(String(30))  # which role must act
    status: Mapped[str] = mapped_column(String(20), default=StepStatus.WAITING)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # became their turn
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[str | None] = mapped_column(Text)


class AuditEvent(Base):
    """Append-only history. Each row stores the hash of the row before it (a hash chain),
    so a changed or deleted row is detectable. In Postgres a trigger also blocks UPDATE and DELETE."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    artwork_id: Mapped[int | None] = mapped_column(ForeignKey("artworks.id"))
    version_id: Mapped[int | None] = mapped_column(ForeignKey("artwork_versions.id"))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # None = the system
    action: Mapped[str] = mapped_column(String(40))  # e.g. VERSION_UPLOADED, STEP_APPROVED
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)
