"""The plan's `data_retention_days` (ADR-0024): how long class recordings and the AI history
(tutor conversations and the usage ledger) are kept. Runs in the billing sweep, tenant by
tenant. A recording is not deleted here: its `retain_until` is brought forward and the daily
`purge-recordings` job deletes the file and the row, as for any expired recording."""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, func, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from school_api.core.config import Settings
from school_api.db.context import set_tenant
from school_api.modules.billing import entitlements

logger = logging.getLogger(__name__)


def _run(db: Session, stmt: Any) -> int:
    return int(cast(CursorResult[Any], db.execute(stmt)).rowcount or 0)


def apply(db: Session, settings: Settings, tenant_id: uuid.UUID, at: datetime) -> dict[str, int]:
    """Apply the tenant's retention inside the caller's transaction (tenant context set)."""
    from school_api.modules.ai.models import AIConversation, AIMessage, AIRequest
    from school_api.modules.live.models import LiveRecording

    days = entitlements.retention_days(db, tenant_id, settings)
    if days is None:
        return {}
    cutoff = at - timedelta(days=days)
    old = select(AIConversation.id).where(
        AIConversation.tenant_id == tenant_id, AIConversation.updated_at < cutoff
    )
    messages = _run(
        db,
        delete(AIMessage).where(
            AIMessage.tenant_id == tenant_id, AIMessage.conversation_id.in_(old)
        ),
    )
    conversations = _run(
        db,
        delete(AIConversation).where(
            AIConversation.tenant_id == tenant_id, AIConversation.updated_at < cutoff
        ),
    )
    requests = _run(
        db,
        delete(AIRequest).where(AIRequest.tenant_id == tenant_id, AIRequest.created_at < cutoff),
    )
    keep_until = func.coalesce(LiveRecording.started_at, at) + timedelta(days=days)
    recordings = _run(
        db,
        update(LiveRecording)
        .where(
            LiveRecording.tenant_id == tenant_id,
            LiveRecording.status != "deleted",
            LiveRecording.retain_until > keep_until,
        )
        .values(retain_until=keep_until),
    )
    out = {
        "ai_messages": messages,
        "ai_conversations": conversations,
        "ai_requests": requests,
        "recordings_shortened": recordings,
    }
    return {k: v for k, v in out.items() if v}


def sweep(make_session: sessionmaker[Session], settings: Settings, at: datetime) -> dict[str, int]:
    """Every tenant, each in its own transaction. Nothing happens unless billing is on."""
    from school_api.modules.audit import service as audit
    from school_api.modules.tenancy.models import Tenant

    if settings.billing_mode != "saas":
        return {}
    with make_session() as db:
        tenant_ids = list(db.scalars(select(Tenant.id)))
    totals: dict[str, int] = {}
    for tenant_id in tenant_ids:
        try:
            with make_session() as db, db.begin():
                db.execute(text("SELECT set_config('app.worker', 'on', true)"))
                set_tenant(db, tenant_id)
                done = apply(db, settings, tenant_id, at)
                if done:
                    audit.record(
                        db,
                        "billing.retention_applied",
                        "success",
                        tenant_id=tenant_id,
                        details=done,
                    )
                for k, v in done.items():
                    totals[k] = totals.get(k, 0) + v
        except Exception:  # one tenant's failure must not stop the others
            logger.exception("retention_sweep_error", extra={"tenant_id": str(tenant_id)})
    return totals
