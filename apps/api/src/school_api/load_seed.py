"""Bulk fake data for load and large-data testing. Never runs in staging or production.

One tenant ("load-test") with a configurable number of schools, classes and students, the
teachers and guardians that go with them, and some history: a school year of attendance and
an inbox of notifications per student. Every name is invented and every email is on
example.com. All accounts share the password in SCHOOL_SEED_PASSWORD.

Rows are written with bulk inserts in batches, so tens of thousands of rows take seconds.
`seed_load` returns a fixture (ids and emails, never a password) that the load test reads.
"""

import random
import uuid
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import insert, select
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
from school_api.modules.assignments.models import Assignment
from school_api.modules.attendance.models import AttendanceRecord
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.notifications.models import Notification
from school_api.modules.tenancy.models import (
    GuardianStudentRelation,
    Membership,
    Organization,
    School,
    Tenant,
)

TENANT_SLUG = "load-test"
DOMAIN = "load.example.com"
SUBJECTS = (("math", "ریاضی"), ("lit", "ادبیات فارسی"), ("sci", "علوم"))
BATCH = 5000


@dataclass(frozen=True)
class LoadShape:
    schools: int = 2
    classes_per_school: int = 10
    students_per_class: int = 30
    attendance_days: int = 40
    notifications_per_student: int = 20
    assignments_per_teaching: int = 5
    seed: int = 1405

    def validate(self) -> None:
        if not 1 <= self.schools <= 50:
            raise ValueError("schools must be between 1 and 50")
        if not 1 <= self.classes_per_school <= 200:
            raise ValueError("classes_per_school must be between 1 and 200")
        if not 1 <= self.students_per_class <= 60:
            raise ValueError("students_per_class must be between 1 and 60")
        if not 0 <= self.attendance_days <= 200:
            raise ValueError("attendance_days must be between 0 and 200")
        if not 0 <= self.notifications_per_student <= 500:
            raise ValueError("notifications_per_student must be between 0 and 500")
        if not 0 <= self.assignments_per_teaching <= 50:
            raise ValueError("assignments_per_teaching must be between 0 and 50")


@dataclass
class Fixture:
    tenant_id: str
    domain: str = DOMAIN
    schools: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "domain": self.domain,
            "schools": self.schools,
            "counts": self.counts,
        }


def _batched(rows: Iterable[dict[str, Any]], size: int = BATCH) -> Iterator[list[dict[str, Any]]]:
    chunk: list[dict[str, Any]] = []
    for row in rows:
        chunk.append(row)
        if len(chunk) >= size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def _bulk(db: Session, model: type, rows: Iterable[dict[str, Any]]) -> int:
    n = 0
    for chunk in _batched(rows):
        db.execute(insert(model), chunk)
        n += len(chunk)
    return n


def school_days(start: date, count: int) -> list[date]:
    """`count` school days from `start`, skipping Fridays (the weekend default, D-28)."""
    days: list[date] = []
    d = start
    while len(days) < count:
        if d.weekday() != 4:  # Friday
            days.append(d)
        d += timedelta(days=1)
    return days


def seed_load(db: Session, settings: Settings, password: str, shape: LoadShape) -> Fixture:
    """Create the load-test tenant. Raises RuntimeError if it cannot or should not run."""
    if settings.environment not in ("development", "test"):
        raise RuntimeError("seed-load only runs in development or test environments")
    shape.validate()
    if db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG)) is not None:
        raise RuntimeError(f"Tenant {TENANT_SLUG} already exists; nothing to do")
    if db.scalar(select(User.id).where(User.email.like(f"%@{DOMAIN}")).limit(1)) is not None:
        raise RuntimeError(f"Users on {DOMAIN} already exist; nothing to do")
    rng = random.Random(shape.seed)  # noqa: S311  # fake data, not security
    now = datetime.now(UTC)

    org = Organization(name="سازمان آزمون بار")
    db.add(org)
    db.flush()
    tenant = Tenant(organization_id=org.id, name="مدارس آزمون بار", slug=TENANT_SLUG)
    db.add(tenant)
    db.flush()
    set_tenant(db, tenant.id)
    fixture = Fixture(tenant_id=str(tenant.id))
    pw_hash = hash_password(password)  # one hash for all: Argon2 is deliberately slow

    users: list[dict[str, Any]] = []
    members: list[dict[str, Any]] = []

    def person(email: str, name: str, role: str, school_id: uuid.UUID | None) -> uuid.UUID:
        uid = uuid.uuid4()
        users.append({"id": uid, "email": email, "display_name": name, "password_hash": pw_hash})
        members.append(
            {
                "id": uuid.uuid4(),
                "tenant_id": tenant.id,
                "user_id": uid,
                "role": role,
                "school_id": school_id,
            }
        )
        return uid

    enrollments: list[dict[str, Any]] = []
    teachings: list[dict[str, Any]] = []
    relations: list[dict[str, Any]] = []
    students_by_class: dict[uuid.UUID, list[uuid.UUID]] = {}
    scope_of_class: dict[uuid.UUID, dict[str, Any]] = {}

    for s in range(shape.schools):
        school = School(tenant_id=tenant.id, name=f"مدرسه آزمون {s + 1}", code=f"load-{s + 1}")
        db.add(school)
        db.flush()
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
        db.add(
            Term(
                **scope,
                academic_year_id=year.id,
                name="نیمسال اول",
                starts_on=date(2026, 9, 23),
                ends_on=date(2027, 1, 20),
            )
        )
        subjects = [
            Subject(**scope, name=name, code=f"{code}-10", grade_level_id=grade.id)
            for code, name in SUBJECTS
        ]
        db.add_all(subjects)
        db.flush()
        admin_email = f"admin-{s + 1}@{DOMAIN}"
        person(admin_email, f"مدیر مدرسه آزمون {s + 1}", "school_admin", school.id)
        # One teacher per subject per five classes, so each teacher has a few classes.
        teachers: dict[tuple[int, int], tuple[uuid.UUID, str]] = {}
        school_entry: dict[str, Any] = {
            "school_id": str(school.id),
            "admin": admin_email,
            "teachers": [],
            "students": [],
            "guardians": [],
        }
        for c in range(shape.classes_per_school):
            classroom = Classroom(
                **scope,
                academic_year_id=year.id,
                grade_level_id=grade.id,
                name=f"دهم {c + 1}",
                capacity=max(shape.students_per_class, 30),
            )
            db.add(classroom)
            db.flush()
            scope_of_class[classroom.id] = scope
            for j, subject in enumerate(subjects):
                group = c // 5
                if (j, group) not in teachers:
                    email = f"teacher-{s + 1}-{j + 1}-{group + 1}@{DOMAIN}"
                    uid = person(
                        email, f"معلم آزمون {s + 1}-{j + 1}-{group + 1}", "teacher", school.id
                    )
                    teachers[(j, group)] = (uid, email)
                    school_entry["teachers"].append(
                        {"email": email, "classroom_ids": [], "teaching_ids": []}
                    )
                teacher_id, teacher_email = teachers[(j, group)]
                tid = uuid.uuid4()
                teachings.append(
                    {
                        "id": tid,
                        **scope,
                        "classroom_id": classroom.id,
                        "subject_id": subject.id,
                        "teacher_user_id": teacher_id,
                    }
                )
                entry = next(t for t in school_entry["teachers"] if t["email"] == teacher_email)
                entry["classroom_ids"].append(str(classroom.id))
                entry["teaching_ids"].append(str(tid))
            roster: list[uuid.UUID] = []
            for n in range(shape.students_per_class):
                email = f"student-{s + 1}-{c + 1}-{n + 1}@{DOMAIN}"
                sid = person(email, f"دانش‌آموز آزمون {s + 1}-{c + 1}-{n + 1}", "student", school.id)
                roster.append(sid)
                enrollments.append(
                    {
                        "id": uuid.uuid4(),
                        **scope,
                        "classroom_id": classroom.id,
                        "academic_year_id": year.id,
                        "student_user_id": sid,
                    }
                )
                if n < 3:  # a few named students per class for the load script
                    school_entry["students"].append({"email": email, "user_id": str(sid)})
                if n % 2 == 0:  # half the students have a guardian on the platform
                    gemail = f"guardian-{s + 1}-{c + 1}-{n + 1}@{DOMAIN}"
                    gid = person(
                        gemail, f"ولی آزمون {s + 1}-{c + 1}-{n + 1}", "parent_guardian", None
                    )
                    relations.append(
                        {
                            "id": uuid.uuid4(),
                            "tenant_id": tenant.id,
                            "guardian_user_id": gid,
                            "student_user_id": sid,
                            "relationship": "mother" if n % 4 == 0 else "father",
                            "status": "active",
                            "verified_at": now,
                            "verification_method": "school_records",
                        }
                    )
                    if n < 3:
                        school_entry["guardians"].append(
                            {"email": gemail, "student_user_id": str(sid)}
                        )
            students_by_class[classroom.id] = roster
        fixture.schools.append(school_entry)

    counts = {
        "users": _bulk(db, User, users),
        "memberships": _bulk(db, Membership, members),
        "enrollments": _bulk(db, Enrollment, enrollments),
        "teacher_assignments": _bulk(db, TeacherAssignment, teachings),
        "guardian_relations": _bulk(db, GuardianStudentRelation, relations),
    }
    counts["attendance_records"] = _bulk(
        db, AttendanceRecord, _attendance(rng, teachings, students_by_class, shape, now)
    )
    counts["assignments"] = _bulk(db, Assignment, _assignments(teachings, shape, now))
    counts["notifications"] = _bulk(
        db, Notification, _notifications(rng, tenant.id, scope_of_class, students_by_class, shape)
    )
    fixture.counts = counts
    audit.record(
        db,
        "dev.seed_load",
        "success",
        tenant_id=tenant.id,
        target_type="tenant",
        target_id=tenant.id,
        details=counts,
    )
    return fixture


def _attendance(
    rng: random.Random,
    teachings: Sequence[dict[str, Any]],
    students_by_class: dict[uuid.UUID, list[uuid.UUID]],
    shape: LoadShape,
    now: datetime,
) -> Iterator[dict[str, Any]]:
    """The first subject of each class takes the register every school day."""
    days = school_days(date(2026, 9, 23), shape.attendance_days)
    first: dict[uuid.UUID, dict[str, Any]] = {}
    for t in teachings:
        first.setdefault(t["classroom_id"], t)
    for classroom_id, t in first.items():
        for day in days:
            for student in students_by_class[classroom_id]:
                roll = rng.random()
                status = (
                    "present"
                    if roll < 0.9
                    else "absent"
                    if roll < 0.95
                    else "late"
                    if roll < 0.98
                    else "excused"
                )
                yield {
                    "id": uuid.uuid4(),
                    "tenant_id": t["tenant_id"],
                    "school_id": t["school_id"],
                    "teacher_assignment_id": t["id"],
                    "classroom_id": classroom_id,
                    "teacher_user_id": t["teacher_user_id"],
                    "on_date": day,
                    "student_user_id": student,
                    "status": status,
                    "late_minutes": rng.randint(1, 30) if status == "late" else None,
                    "recorded_by_user_id": t["teacher_user_id"],
                    "updated_at": now,
                    "row_version": 1,
                }


def _assignments(
    teachings: Sequence[dict[str, Any]], shape: LoadShape, now: datetime
) -> Iterator[dict[str, Any]]:
    for t in teachings:
        for k in range(shape.assignments_per_teaching):
            yield {
                "id": uuid.uuid4(),
                "tenant_id": t["tenant_id"],
                "school_id": t["school_id"],
                "teacher_assignment_id": t["id"],
                "classroom_id": t["classroom_id"],
                "teacher_user_id": t["teacher_user_id"],
                "title": f"تکلیف آزمون {k + 1}",
                "kind": "individual",
                "audience": "class",
                "status": "published",
                "due_at": now + timedelta(days=k * 3 - 6),
                "max_score": Decimal(20),
                "published_at": now - timedelta(days=10),
                "created_by_user_id": t["teacher_user_id"],
                "row_version": 1,
            }


def _notifications(
    rng: random.Random,
    tenant_id: uuid.UUID,
    scope_of_class: dict[uuid.UUID, dict[str, Any]],
    students_by_class: dict[uuid.UUID, list[uuid.UUID]],
    shape: LoadShape,
) -> Iterator[dict[str, Any]]:
    start = datetime(2026, 9, 23, 8, tzinfo=UTC)
    for classroom_id, roster in students_by_class.items():
        school_id = scope_of_class[classroom_id]["school_id"]
        for student in roster:
            for k in range(shape.notifications_per_student):
                yield {
                    "id": uuid.uuid4(),
                    "tenant_id": tenant_id,
                    "user_id": student,
                    "school_id": school_id,
                    "category": "assignment_new",
                    "title": f"تکلیف تازه {k + 1}",
                    "body": "",
                    "link": None,
                    "data": {},
                    "created_at": start + timedelta(hours=k * 7),
                    # Older ones read, the newest few not.
                    "read_at": None
                    if k >= shape.notifications_per_student - rng.randint(1, 4)
                    else start + timedelta(hours=k * 7 + 1),
                }
