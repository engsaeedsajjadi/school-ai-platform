"""Import every model so Alembic and metadata see the whole schema."""

from school_api.db.base import Base
from school_api.modules.academics.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    Field,
    GradeLevel,
    Subject,
    TeacherAssignment,
    Term,
)
from school_api.modules.audit.models import AuditEvent
from school_api.modules.identity.models import AuthSession, User
from school_api.modules.tenancy.models import (
    GuardianStudentRelation,
    Membership,
    Organization,
    Region,
    School,
    SupportAccessGrant,
    Tenant,
)

__all__ = [
    "AcademicYear",
    "AuditEvent",
    "AuthSession",
    "Base",
    "Classroom",
    "Enrollment",
    "Field",
    "GradeLevel",
    "GuardianStudentRelation",
    "Membership",
    "Organization",
    "Region",
    "School",
    "Subject",
    "SupportAccessGrant",
    "TeacherAssignment",
    "Tenant",
    "Term",
    "User",
]
