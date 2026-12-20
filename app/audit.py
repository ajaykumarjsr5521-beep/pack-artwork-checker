"""Append-only history with a hash chain.

Each event stores the hash of the event before it. Changing or deleting any old event
changes its hash, so every later 'prev_hash' stops matching and verify_chain() shows where.
"""

import hashlib
import json
from datetime import UTC

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import IS_SQLITE
from app.models import AuditEvent, utcnow

GENESIS = "0" * 64


def _canonical(event: AuditEvent) -> str:
    created = event.created_at
    if created.tzinfo is not None:
        created = created.astimezone(UTC).replace(tzinfo=None)
    return json.dumps(
        {
            "artwork_id": event.artwork_id,
            "version_id": event.version_id,
            "actor_id": event.actor_id,
            "action": event.action,
            "payload": event.payload,
            "created_at": created.isoformat(timespec="microseconds"),
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def compute_hash(prev_hash: str, event: AuditEvent) -> str:
    return hashlib.sha256(f"{prev_hash}|{_canonical(event)}".encode()).hexdigest()


def record(db: Session, action: str, *, artwork_id=None, version_id=None, actor_id=None, payload=None) -> AuditEvent:
    """Add one event. Called inside the same transaction as the change it describes."""
    if not IS_SQLITE:
        # Two requests at once must not both chain onto the same previous event.
        db.execute(text("SELECT pg_advisory_xact_lock(727274)"))
    last = db.scalar(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(1))
    prev_hash = last.hash if last else GENESIS
    event = AuditEvent(
        artwork_id=artwork_id,
        version_id=version_id,
        actor_id=actor_id,
        action=action,
        payload=payload or {},
        created_at=utcnow(),
        prev_hash=prev_hash,
        hash="",
    )
    event.hash = compute_hash(prev_hash, event)
    db.add(event)
    db.flush()
    return event


def verify_chain(db: Session) -> dict:
    """Recompute every hash from the start. Returns where the chain breaks, if it does."""
    prev_hash, count = GENESIS, 0
    for event in db.scalars(select(AuditEvent).order_by(AuditEvent.id)):
        count += 1
        if event.prev_hash != prev_hash:
            return {
                "ok": False,
                "events": count,
                "broken_at": event.id,
                "reason": "an earlier event was changed or deleted",
            }
        if compute_hash(prev_hash, event) != event.hash:
            return {
                "ok": False,
                "events": count,
                "broken_at": event.id,
                "reason": "this event was changed after it was written",
            }
        prev_hash = event.hash
    return {"ok": True, "events": count, "broken_at": None, "reason": None}
