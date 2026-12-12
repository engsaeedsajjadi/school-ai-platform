"""Central authorization policy: permission = role grant AND scope AND (where needed) relation.

The frontend never decides access; every check runs server-side. The matrix is mirrored in
docs/security/AUTHORIZATION_MATRIX.md and exercised by tests/test_authz_matrix.py.

Scope rules:
- A membership with school_id = NULL and region_id = NULL covers the whole tenant.
- A membership with school_id covers only that school.
- A membership with region_id (regional_admin) covers every school in that region's subtree.
- Parent access to a child needs an active guardian_student_relation (relationship check).
- Grantable roles are bounded: nobody can hand out more than they hold.
"""

from enum import StrEnum


class Permission(StrEnum):
    PLATFORM_TENANTS_READ = "platform.tenants.read"
    PLATFORM_TENANTS_CREATE = "platform.tenants.create"
    # Suspend and reactivate tenants (phase 12).
    PLATFORM_TENANTS_MANAGE = "platform.tenants.manage"
    # Every tenant's plan, invoices and payments, and the business reports (phase 12).
    PLATFORM_BILLING_READ = "platform.billing.read"
    # Plans, prices, billing settings, subscriptions, payments, refunds, leads (phase 12).
    PLATFORM_BILLING_MANAGE = "platform.billing.manage"
    TENANT_READ = "tenant.read"
    TENANT_MEMBERS_READ = "tenant.members.read"
    TENANT_MEMBERS_MANAGE = "tenant.members.manage"
    TENANT_SCHOOLS_MANAGE = "tenant.schools.manage"
    TENANT_GUARDIANS_MANAGE = "tenant.guardians.manage"
    TENANT_SUPPORT_GRANT = "tenant.support.grant"
    GUARDIAN_CHILDREN_READ = "guardian.children.read"
    # Consent history of students in scope (the decisions themselves are the guardian's).
    TENANT_CONSENTS_READ = "tenant.consents.read"
    TENANT_REGIONS_MANAGE = "tenant.regions.manage"
    ACADEMICS_READ = "academics.read"
    ACADEMICS_MANAGE = "academics.manage"
    ENROLLMENTS_MANAGE = "academics.enrollments.manage"
    TEACHING_ASSIGNMENTS_MANAGE = "academics.assignments.manage"
    ROSTER_READ = "academics.roster.read"
    # Weekly schedules, holidays, courses and curriculum units (phase 4).
    PLANNING_MANAGE = "academics.planning.manage"
    # Aggregate counts of the schools in scope (school, region, organization levels).
    REPORTS_READ = "reports.read"
    # Learning content and learning paths of a whole school (phase 5).
    LMS_CONTENT_MANAGE = "lms.content.manage"
    # Author content for one's own classes: needs a teacher assignment (relationship check).
    LMS_CONTENT_AUTHOR = "lms.content.author"
    # Assignments, rubrics and grades of a whole school (phase 6).
    ASSESSMENT_MANAGE = "assessment.manage"
    # Set, collect and grade work for one's own teacher assignments (relationship check).
    ASSESSMENT_AUTHOR = "assessment.author"
    # Live classes of a whole school: schedule for any class, moderate, recordings (phase 7).
    LIVE_MANAGE = "live.manage"
    # Host live classes for one's own teacher assignments (relationship check).
    LIVE_HOST = "live.host"
    # Class attendance (absent, late, excused) of a whole school (phase 8).
    ATTENDANCE_MANAGE = "attendance.manage"
    # Take attendance in one's own classes (relationship check).
    ATTENDANCE_RECORD = "attendance.record"
    # Messages to a whole school, notification templates, failed deliveries (phase 8).
    NOTIFICATIONS_MANAGE = "notifications.manage"
    # Messages to one's own classes and to the guardians of one's own students (relationship).
    NOTIFICATIONS_SEND = "notifications.send"
    # The organization's AI policy (on/off, external providers, limits, budget) and its usage
    # report, which never shows what anyone asked (phase 9).
    AI_MANAGE = "ai.manage"
    # Every learner's mastery, recommendations and need for support in a school, and the
    # quality report of the adaptive engine (phase 10). Teachers see their own classes by
    # relationship instead.
    LEARNING_INSIGHTS_READ = "learning.insights.read"
    # The tenant's own plan, usage, invoices and payments (phase 12).
    TENANT_BILLING_READ = "tenant.billing.read"
    # Choose or change the plan, cancel, pay an invoice (phase 12): the owner only.
    TENANT_BILLING_MANAGE = "tenant.billing.manage"
    # Safety reports of the schools in scope: read them and record what was done (spec §21.4).
    SAFEGUARDING_MANAGE = "safeguarding.manage"
    # Name, color and logo of the organization or a school (REM-010).
    BRANDING_MANAGE = "branding.manage"
    # Ask for or accept a student's move to another school of the organization (REM-011).
    STUDENTS_TRANSFER = "students.transfer"
    # Erase a member's personal data on request (REM-014, D-109): organization admins only.
    DATA_ERASE = "data.erase"
    # A counselor's private notes about the students of their school (spec §4.1 Counselor).
    COUNSELING_NOTES = "counseling.notes"


# Permissions that change who can see or do what: gated by MFA when the policy is on.
ADMIN_PERMISSIONS = frozenset(
    {
        Permission.PLATFORM_TENANTS_CREATE,
        Permission.PLATFORM_TENANTS_MANAGE,
        # Prices, refunds and payments recorded by hand: money moves on these.
        Permission.PLATFORM_BILLING_MANAGE,
        Permission.TENANT_BILLING_MANAGE,
        Permission.TENANT_MEMBERS_MANAGE,
        Permission.TENANT_SCHOOLS_MANAGE,
        Permission.TENANT_GUARDIANS_MANAGE,
        Permission.TENANT_SUPPORT_GRANT,
        Permission.TENANT_REGIONS_MANAGE,
        # Academic writes: structure, enrollments, and teacher assignments (which open rosters).
        Permission.ACADEMICS_MANAGE,
        Permission.ENROLLMENTS_MANAGE,
        Permission.TEACHING_ASSIGNMENTS_MANAGE,
        # Decides whether learners' questions may leave for an external AI provider.
        Permission.AI_MANAGE,
    }
)

PLATFORM_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    # Platform operators manage tenant lifecycle. They get no implicit access to tenant data.
    "platform_super_admin": frozenset(
        {
            Permission.PLATFORM_TENANTS_READ,
            Permission.PLATFORM_TENANTS_CREATE,
            Permission.PLATFORM_TENANTS_MANAGE,
            Permission.PLATFORM_BILLING_READ,
            Permission.PLATFORM_BILLING_MANAGE,
        }
    ),
    # Support agents get nothing platform-wide; a tenant must grant them time-bound access.
    "support_agent": frozenset(),
}

# What an active support grant allows inside the granting tenant: read-only.
SUPPORT_GRANT_PERMISSIONS = frozenset({Permission.TENANT_READ, Permission.TENANT_MEMBERS_READ})

_READ = frozenset({Permission.TENANT_READ})
# Academic data of the schools in scope: structure, rosters and who teaches what.
_ACADEMIC_ADMIN = frozenset(
    {
        Permission.ACADEMICS_READ,
        Permission.ACADEMICS_MANAGE,
        Permission.ENROLLMENTS_MANAGE,
        Permission.TEACHING_ASSIGNMENTS_MANAGE,
        Permission.ROSTER_READ,
        Permission.PLANNING_MANAGE,
        Permission.LMS_CONTENT_MANAGE,
        Permission.ASSESSMENT_MANAGE,
        Permission.LIVE_MANAGE,
        Permission.ATTENDANCE_MANAGE,
        Permission.NOTIFICATIONS_MANAGE,
        Permission.LEARNING_INSIGHTS_READ,
    }
)
_ORG_ADMIN = (
    frozenset(
        {
            Permission.TENANT_READ,
            Permission.TENANT_MEMBERS_READ,
            Permission.TENANT_MEMBERS_MANAGE,
            Permission.TENANT_SCHOOLS_MANAGE,
            Permission.TENANT_REGIONS_MANAGE,
            Permission.TENANT_GUARDIANS_MANAGE,
            Permission.TENANT_CONSENTS_READ,
            Permission.TENANT_SUPPORT_GRANT,
            Permission.REPORTS_READ,
            Permission.AI_MANAGE,
            Permission.TENANT_BILLING_READ,
            Permission.SAFEGUARDING_MANAGE,
            Permission.BRANDING_MANAGE,
            Permission.STUDENTS_TRANSFER,
            Permission.DATA_ERASE,
        }
    )
    | _ACADEMIC_ADMIN
)
_SCHOOL_ADMIN = (
    frozenset(
        {
            Permission.TENANT_READ,
            Permission.TENANT_MEMBERS_READ,
            Permission.TENANT_MEMBERS_MANAGE,
            Permission.TENANT_GUARDIANS_MANAGE,
            Permission.TENANT_CONSENTS_READ,
            Permission.REPORTS_READ,
            Permission.SAFEGUARDING_MANAGE,
            Permission.BRANDING_MANAGE,
            Permission.STUDENTS_TRANSFER,
        }
    )
    | _ACADEMIC_ADMIN
)
# Regional oversight: read people and academic data of the region's schools, and staff them.
_REGIONAL_ADMIN = frozenset(
    {
        Permission.TENANT_READ,
        Permission.TENANT_MEMBERS_READ,
        Permission.TENANT_MEMBERS_MANAGE,
        Permission.STUDENTS_TRANSFER,
        Permission.ACADEMICS_READ,
        Permission.ROSTER_READ,
        Permission.REPORTS_READ,
    }
)
# The academic deputy (معاون آموزشی) runs the academic structure of one school.
_ACADEMIC_DEPUTY = frozenset(
    {Permission.TENANT_READ, Permission.TENANT_MEMBERS_READ, Permission.REPORTS_READ}
) | (_ACADEMIC_ADMIN)
# Teachers see the structure; their own classes and rosters come through relationship checks
# (teacher_assignments), not through ROSTER_READ.
_TEACHER = frozenset(
    {
        Permission.TENANT_READ,
        Permission.ACADEMICS_READ,
        Permission.LMS_CONTENT_AUTHOR,
        Permission.ASSESSMENT_AUTHOR,
        Permission.LIVE_HOST,
        Permission.ATTENDANCE_RECORD,
        Permission.NOTIFICATIONS_SEND,
    }
)

TENANT_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "organization_owner": _ORG_ADMIN | {Permission.TENANT_BILLING_MANAGE},
    "organization_admin": _ORG_ADMIN,
    "regional_admin": _REGIONAL_ADMIN,
    "school_admin": _SCHOOL_ADMIN,
    "principal": _SCHOOL_ADMIN,
    "academic_deputy": _ACADEMIC_DEPUTY,
    "auditor": frozenset(
        {
            Permission.TENANT_READ,
            Permission.TENANT_MEMBERS_READ,
            Permission.TENANT_CONSENTS_READ,
            Permission.ACADEMICS_READ,
            Permission.ROSTER_READ,
            Permission.REPORTS_READ,
            Permission.TENANT_BILLING_READ,
        }
    ),
    "teacher": _TEACHER,
    "student": _READ,
    "parent_guardian": frozenset({Permission.TENANT_READ, Permission.GUARDIAN_CHILDREN_READ}),
    "counselor": frozenset(
        {
            Permission.TENANT_READ,
            Permission.ACADEMICS_READ,
            Permission.ROSTER_READ,
            Permission.LEARNING_INSIGHTS_READ,
            Permission.SAFEGUARDING_MANAGE,
            Permission.COUNSELING_NOTES,
        }
    ),
    # Manages the learning content of the school(s) in scope; no people or structure writes.
    "content_manager": frozenset(
        {Permission.TENANT_READ, Permission.ACADEMICS_READ, Permission.LMS_CONTENT_MANAGE}
    ),
}

_SCHOOL_LEVEL_GRANTABLE = frozenset(
    {"academic_deputy", "teacher", "student", "parent_guardian", "counselor", "content_manager"}
)
# Which roles each role may grant, suspend or reactivate.
GRANTABLE_ROLES: dict[str, frozenset[str]] = {
    "organization_owner": frozenset(TENANT_ROLE_PERMISSIONS),
    "organization_admin": frozenset(TENANT_ROLE_PERMISSIONS)
    - {"organization_owner", "organization_admin"},
    # A regional admin staffs the schools of the region, but cannot create other regional admins.
    "regional_admin": _SCHOOL_LEVEL_GRANTABLE | {"school_admin", "principal"},
    "school_admin": _SCHOOL_LEVEL_GRANTABLE,
    "principal": _SCHOOL_LEVEL_GRANTABLE,
}


def platform_permissions(platform_role: str | None) -> frozenset[Permission]:
    if platform_role is None:
        return frozenset()
    return PLATFORM_ROLE_PERMISSIONS.get(platform_role, frozenset())


def tenant_permissions(roles: list[str]) -> frozenset[Permission]:
    granted: set[Permission] = set()
    for role in roles:
        granted |= TENANT_ROLE_PERMISSIONS.get(role, frozenset())
    return frozenset(granted)
