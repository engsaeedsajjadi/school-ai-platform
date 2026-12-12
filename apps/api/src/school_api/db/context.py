"""Row-level security context, set per transaction (SET LOCAL semantics).

PostgreSQL policies (migration 0002) only show rows of the tenant in `app.tenant_id`, or rows
about the user in `app.user_id`. Nothing set = nothing visible. This is the second line of
defence; the first is the authorization layer in `tenancy.deps`.
"""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_tenant(db: Session, tenant_id: uuid.UUID) -> None:
    db.execute(text("SELECT set_config('app.tenant_id', :v, true)"), {"v": str(tenant_id)})


def set_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(text("SELECT set_config('app.user_id', :v, true)"), {"v": str(user_id)})


def set_billing_platform(db: Session) -> None:
    """Billing rows of every tenant, for the super admin's billing pages and for a verified
    payment webhook (migration 0017). Only set after those checks have passed."""
    db.execute(text("SELECT set_config('app.billing_platform', 'on', true)"))
