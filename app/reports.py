"""The check report in the format the brief asks for: artwork,error_type,detail."""

import csv
import io

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ArtworkVersion, CheckRun

HEADER = ["artwork", "error_type", "detail"]


def rows_for_findings(artwork: str, findings) -> list[list[str]]:
    """ERRORs only (warnings are for reviewers, not the report). A clean artwork gets one NONE row."""
    rows = [[artwork, f.error_type, f"[Rule {f.rule_id}] {f.detail}"] for f in findings if f.severity == "ERROR"]
    return rows or [[artwork, "NONE", ""]]


def rows_for_version(db: Session, version: ArtworkVersion) -> list[list[str]]:
    code = version.artwork.code
    run = db.scalar(select(CheckRun).where(CheckRun.version_id == version.id).order_by(CheckRun.id.desc()).limit(1))
    if run is None or run.status == "RUNNING":
        return [[code, "CHECK_PENDING", "The automated check has not finished yet"]]
    if run.status == "FAILED":
        return [[code, "CHECK_FAILED", f"The automated check failed: {run.error}"]]
    return rows_for_findings(code, run.findings)


def to_csv(rows: list[list[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return buffer.getvalue()
