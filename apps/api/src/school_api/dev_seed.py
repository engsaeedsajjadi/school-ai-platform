"""Fake data for local development and demos. Never runs in staging or production.

Every name and email is invented (example.com). All seeded accounts share one password,
read from SCHOOL_SEED_PASSWORD, so no credential lives in the repository.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.security import hash_password
from school_api.db.context import set_tenant
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.tenancy.models import (
    GuardianStudentRelation,
    Membership,
    Organization,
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


PEOPLE = (
    Person("owner", "مالک نمونه", "organization_owner", None),
    Person("admin", "مدیر مدرسه نمونه", "school_admin", "alborz"),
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

    schools = {code: School(tenant_id=tenant.id, name=name, code=code) for code, name in SCHOOLS}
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
            )
        )
    for guardian, student, relationship in RELATIONS:
        db.add(
            GuardianStudentRelation(
                tenant_id=tenant.id,
                guardian_user_id=users[guardian].id,
                student_user_id=users[student].id,
                relationship=relationship,
            )
        )
    db.flush()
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
