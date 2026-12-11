"""Import every model so Alembic and metadata see the whole schema."""

from school_api.db.base import Base
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import AuthSession, User
from school_api.modules.tenancy.models import Membership, Organization, Tenant

__all__ = ["AuditEvent", "AuthSession", "Base", "Membership", "Organization", "Tenant", "User"]
