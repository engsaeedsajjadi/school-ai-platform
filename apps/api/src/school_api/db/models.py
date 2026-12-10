"""Import every model so Alembic and metadata see the whole schema."""

from school_api.db.base import Base
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import AuthSession, User
from school_api.modules.tenancy.models import (
    GuardianStudentRelation,
    Membership,
    Organization,
    School,
    SupportAccessGrant,
    Tenant,
)

__all__ = [
    "AuditEvent",
    "AuthSession",
    "Base",
    "GuardianStudentRelation",
    "Membership",
    "Organization",
    "School",
    "SupportAccessGrant",
    "Tenant",
    "User",
]
