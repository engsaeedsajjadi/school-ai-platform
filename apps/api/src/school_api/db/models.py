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
from school_api.modules.assignments.models import (
    Assignment,
    AssignmentAttachment,
    AssignmentGroup,
    AssignmentGroupMember,
    AssignmentStudent,
    Submission,
    SubmissionFile,
    SubmissionVersion,
)
from school_api.modules.audit.models import AuditEvent
from school_api.modules.grading.models import (
    Grade,
    GradeCriterionScore,
    GradeEvent,
    Rubric,
    RubricCriterion,
)
from school_api.modules.identity.models import AuthSession, User
from school_api.modules.imports.models import ImportBatch, ImportRow
from school_api.modules.jobs.models import BackgroundJob
from school_api.modules.lms.models import (
    Content,
    ContentAudience,
    ContentDownload,
    ContentNote,
    ContentProgress,
    ContentVersion,
    LearningPath,
    LearningPathItem,
    SyncOperation,
)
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
    "Assignment",
    "AssignmentAttachment",
    "AssignmentGroup",
    "AssignmentGroupMember",
    "AssignmentStudent",
    "AuditEvent",
    "AuthSession",
    "BackgroundJob",
    "Base",
    "Classroom",
    "ConsentRecord",
    "Content",
    "ContentAudience",
    "ContentDownload",
    "ContentNote",
    "ContentProgress",
    "ContentVersion",
    "Course",
    "CurriculumUnit",
    "Enrollment",
    "Field",
    "Grade",
    "GradeCriterionScore",
    "GradeEvent",
    "GradeLevel",
    "GuardianStudentRelation",
    "Holiday",
    "ImportBatch",
    "ImportRow",
    "LearningPath",
    "LearningPathItem",
    "Membership",
    "Organization",
    "Region",
    "Rubric",
    "RubricCriterion",
    "Schedule",
    "ScheduleEntry",
    "School",
    "StudentProfile",
    "Subject",
    "Submission",
    "SubmissionFile",
    "SubmissionVersion",
    "SupportAccessGrant",
    "SyncOperation",
    "TeacherAssignment",
    "TeacherProfile",
    "Tenant",
    "Term",
    "User",
]
