"""Fake data for local development and demos. Never runs in staging or production.

Every name and email is invented (example.com). All seeded accounts share one password,
read from SCHOOL_SEED_PASSWORD, so no credential lives in the repository.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.security import hash_password
from school_api.db.context import set_tenant
from school_api.modules.academics.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    GradeLevel,
    Subject,
    TeacherAssignment,
    Term,
)
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.tenancy.models import (
    GuardianStudentRelation,
    Membership,
    Organization,
    Region,
    School,
    Tenant,
)

SEED_PASSWORD_ENV = "SCHOOL_SEED_PASSWORD"  # noqa: S105  # env var name, not a value
TENANT_SLUG = "demo-school"
DOMAIN = "demo.example.com"


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    role: str
    school: str | None  # school code, or None for tenant-wide roles
    region: str | None = None  # region code, for region-scoped roles


PEOPLE = (
    Person("owner", "مالک نمونه", "organization_owner", None),
    Person("regional", "کارشناس منطقه نمونه", "regional_admin", None, "demo-region"),
    Person("admin", "مدیر مدرسه نمونه", "school_admin", "alborz"),
    Person("deputy", "معاون آموزشی نمونه", "academic_deputy", "alborz"),
    Person("teacher1", "معلم ریاضی نمونه", "teacher", "alborz"),
    Person("teacher2", "معلم ادبیات نمونه", "teacher", "alborz"),
    Person("teacher3", "معلم علوم نمونه", "teacher", "sahand"),
    Person("student1", "دانش‌آموز یک", "student", "alborz"),
    Person("student2", "دانش‌آموز دو", "student", "alborz"),
    Person("student3", "دانش‌آموز سه", "student", "sahand"),
    Person("parent1", "ولی یک", "parent_guardian", None),
    Person("parent2", "ولی دو", "parent_guardian", None),
)
SCHOOLS = (("alborz", "دبیرستان نمونه البرز"), ("sahand", "دبستان نمونه سهند"))
RELATIONS = (
    ("parent1", "student1", "mother"),
    ("parent1", "student2", "mother"),
    ("parent2", "student3", "father"),
)


def email_for(key: str) -> str:
    return f"{key}@{DOMAIN}"


def seed(db: Session, settings: Settings, password: str) -> Tenant:
    """Create the demo tenant. Raises RuntimeError if it cannot or should not run."""
    if settings.environment not in ("development", "test"):
        raise RuntimeError("seed-dev only runs in development or test environments")
    if db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG)) is not None:
        raise RuntimeError(f"Tenant {TENANT_SLUG} already exists; nothing to do")
    taken = db.scalars(select(User.email).where(User.email.in_([email_for(p.key) for p in PEOPLE])))
    if existing := list(taken):
        raise RuntimeError(f"Seed users already exist: {', '.join(existing)}")

    org = Organization(name="سازمان آموزشی نمونه")
    db.add(org)
    db.flush()
    tenant = Tenant(organization_id=org.id, name="مدارس نمونه", slug=TENANT_SLUG)
    db.add(tenant)
    db.flush()
    set_tenant(db, tenant.id)

    province = Region(tenant_id=tenant.id, kind="province", name="استان نمونه", code="demo-prov")
    db.add(province)
    db.flush()
    region = Region(
        tenant_id=tenant.id,
        kind="region",
        name="منطقه نمونه",
        code="demo-region",
        parent_id=province.id,
    )
    db.add(region)
    db.flush()
    regions = {"demo-region": region}
    # alborz sits in the demo region; sahand has no region (only tenant-wide roles oversee it).
    schools = {
        code: School(
            tenant_id=tenant.id,
            name=name,
            code=code,
            region_id=region.id if code == "alborz" else None,
        )
        for code, name in SCHOOLS
    }
    db.add_all(schools.values())
    pw_hash = hash_password(password)  # one hash: Argon2 is deliberately slow
    users = {
        p.key: User(email=email_for(p.key), display_name=p.name, password_hash=pw_hash)
        for p in PEOPLE
    }
    db.add_all(users.values())
    db.flush()
    for p in PEOPLE:
        db.add(
            Membership(
                tenant_id=tenant.id,
                user_id=users[p.key].id,
                role=p.role,
                school_id=schools[p.school].id if p.school else None,
                region_id=regions[p.region].id if p.region else None,
            )
        )
    for guardian, student, relationship in RELATIONS:
        db.add(
            GuardianStudentRelation(
                tenant_id=tenant.id,
                guardian_user_id=users[guardian].id,
                student_user_id=users[student].id,
                relationship=relationship,
                # Demo links are shown as already verified at the school office.
                status="active",
                verified_at=datetime.now(UTC),
                verification_method="school_records",
            )
        )
    db.flush()
    _seed_academics(db, tenant, schools["alborz"], users)
    audit.record(
        db,
        "dev.seed",
        "success",
        tenant_id=tenant.id,
        target_type="tenant",
        target_id=tenant.id,
        details={"users": len(PEOPLE), "schools": len(SCHOOLS)},
    )
    return tenant


def _seed_academics(db: Session, tenant: Tenant, school: School, users: dict[str, User]) -> None:
    """One active year with two terms, grade 10, two subjects, one class with two students."""
    scope = {"tenant_id": tenant.id, "school_id": school.id}
    year = AcademicYear(
        **scope,
        name="۱۴۰۵-۱۴۰۶",
        starts_on=date(2026, 9, 23),
        ends_on=date(2027, 6, 21),
        status="active",
    )
    grade = GradeLevel(**scope, name="دهم", level=10)
    db.add_all([year, grade])
    db.flush()
    db.add_all(
        [
            Term(
                **scope,
                academic_year_id=year.id,
                name="نیمسال اول",
                starts_on=date(2026, 9, 23),
                ends_on=date(2027, 1, 20),
            ),
            Term(
                **scope,
                academic_year_id=year.id,
                name="نیمسال دوم",
                starts_on=date(2027, 1, 21),
                ends_on=date(2027, 6, 21),
            ),
        ]
    )
    math = Subject(**scope, name="ریاضی ۱", code="math-10", grade_level_id=grade.id)
    lit = Subject(**scope, name="ادبیات فارسی ۱", code="lit-10", grade_level_id=grade.id)
    classroom = Classroom(
        **scope, academic_year_id=year.id, grade_level_id=grade.id, name="دهم ۱", capacity=30
    )
    db.add_all([math, lit, classroom])
    db.flush()
    for key in ("student1", "student2"):
        db.add(
            Enrollment(
                **scope,
                classroom_id=classroom.id,
                academic_year_id=year.id,
                student_user_id=users[key].id,
            )
        )
    for key, subject in (("teacher1", math), ("teacher2", lit)):
        db.add(
            TeacherAssignment(
                **scope,
                classroom_id=classroom.id,
                subject_id=subject.id,
                teacher_user_id=users[key].id,
            )
        )
    db.flush()
