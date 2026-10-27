from typing import Any

from sqlalchemy.orm import Session

from app.audit.models import AuditEntry
from app.core import clock


def record(
    db: Session,
    action: str,
    *,
    entity_type: str | None = None,
    entity_id: str | None = None,
    **details: Any,
) -> None:
    """Add an audit entry to the session; the caller's commit saves it."""
    db.add(
        AuditEntry(
            at=clock.utcnow(),
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )
    )
