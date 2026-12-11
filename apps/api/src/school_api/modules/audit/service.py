import uuid
from typing import Any, Literal

from sqlalchemy.orm import Session

from school_api.core.context import get_correlation_id
from school_api.modules.audit.models import AuditEvent

Outcome = Literal["success", "failure", "denied"]


def record(
    db: Session,
    action: str,
    outcome: Outcome,
    *,
    actor_user_id: uuid.UUID | None = None,
    tenant_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: uuid.UUID | str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            action=action,
            outcome=outcome,
            actor_user_id=actor_user_id,
            tenant_id=tenant_id,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            correlation_id=get_correlation_id(),
            details=details or {},
        )
    )
