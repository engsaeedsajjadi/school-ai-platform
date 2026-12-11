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
from school_api.modules.imports.models import ImportBatch, ImportRow
from school_api.modules.jobs.models import BackgroundJob
from school_api.modules.planning.models import (
    Course,
    CurriculumUnit,
    Holiday,
    Schedule,
    ScheduleEntry,
)
from school_api.modules.profiles.models import StudentProfile, TeacherProfile
from school_api.modules.tenancy.models import (
    ConsentRecord,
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
    "BackgroundJob",
    "Base",
    "Classroom",
    "ConsentRecord",
    "Course",
    "CurriculumUnit",
    "Enrollment",
    "Field",
    "GradeLevel",
    "GuardianStudentRelation",
    "Holiday",
    "ImportBatch",
    "ImportRow",
    "Membership",
    "Organization",
    "Region",
    "Schedule",
    "ScheduleEntry",
    "School",
    "StudentProfile",
    "Subject",
    "SupportAccessGrant",
    "TeacherAssignment",
    "TeacherProfile",
    "Tenant",
    "Term",
    "User",
]
