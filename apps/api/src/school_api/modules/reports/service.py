"""Multi-level reports (school, region, organization): aggregates over the caller's scope.

Only counts leave this module. A region is reported only when every school in its subtree is
in the caller's scope, so a partial sum is never presented as a region's figure.
"""

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import Executable, and_, exists, func, select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.modules.academics.models import (
    AcademicYear,
    Classroom,
    Enrollment,
    TeacherAssignment,
)
from school_api.modules.reports.schemas import Counts, Overview, RegionReport, SchoolReport
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import (
    GuardianStudentRelation,
    Membership,
    Region,
    School,
)


def _grouped(db: Session, stmt: Executable) -> dict[uuid.UUID, int]:
    return {row[0]: row[1] for row in db.execute(stmt).all()}


def _school_counts(
    db: Session, tenant_id: uuid.UUID, school_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Counts]:
    def members(role: str) -> dict[uuid.UUID, int]:
        return _grouped(
            db,
            select(Membership.school_id, func.count(func.distinct(Membership.user_id)))
            .where(
                Membership.tenant_id == tenant_id,
                Membership.role == role,
                Membership.status == "active",
                Membership.school_id.in_(school_ids),
            )
            .group_by(Membership.school_id),
        )

    active_year = and_(
        AcademicYear.id == Classroom.academic_year_id, AcademicYear.status == "active"
    )
    live_classroom = (
        select(Classroom.school_id, Classroom.id)
        .join(AcademicYear, active_year)
        .where(
            Classroom.tenant_id == tenant_id,
            Classroom.status == "active",
            Classroom.school_id.in_(school_ids),
        )
        .subquery()
    )
    classrooms = _grouped(
        db,
        select(live_classroom.c.school_id, func.count()).group_by(live_classroom.c.school_id),
    )
    without_teacher = _grouped(
        db,
        select(live_classroom.c.school_id, func.count())
        .where(~exists().where(TeacherAssignment.classroom_id == live_classroom.c.id))
        .group_by(live_classroom.c.school_id),
    )
    enrollments = _grouped(
        db,
        select(Enrollment.school_id, func.count())
        .join(live_classroom, live_classroom.c.id == Enrollment.classroom_id)
        .where(Enrollment.status == "active")
        .group_by(Enrollment.school_id),
    )
    student = (
        select(Membership.school_id, Membership.user_id)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.role == "student",
            Membership.status == "active",
            Membership.school_id.in_(school_ids),
        )
        .distinct()
        .subquery()
    )
    unenrolled = _grouped(
        db,
        select(student.c.school_id, func.count())
        .where(
            ~exists().where(
                Enrollment.student_user_id == student.c.user_id,
                Enrollment.school_id == student.c.school_id,
                Enrollment.status == "active",
                Enrollment.classroom_id.in_(select(live_classroom.c.id)),
            )
        )
        .group_by(student.c.school_id),
    )

    def guardians(status: str) -> dict[uuid.UUID, int]:
        return _grouped(
            db,
            select(student.c.school_id, func.count(GuardianStudentRelation.id))
            .join(
                GuardianStudentRelation,
                GuardianStudentRelation.student_user_id == student.c.user_id,
            )
            .where(
                GuardianStudentRelation.tenant_id == tenant_id,
                GuardianStudentRelation.status == status,
            )
            .group_by(student.c.school_id),
        )

    columns = {
        "students": members("student"),
        "teachers": members("teacher"),
        "classrooms": classrooms,
        "enrollments": enrollments,
        "unenrolled_students": unenrolled,
        "classrooms_without_teacher": without_teacher,
        "guardians_verified": guardians("active"),
        "guardians_pending": guardians("pending"),
    }
    return {
        sid: Counts(**{name: col.get(sid, 0) for name, col in columns.items()})
        for sid in school_ids
    }


def overview(db: Session, access: TenantAccess) -> Overview:
    tenant_id = access.tenant.id
    scope = access.scope_for(Permission.REPORTS_READ)
    all_schools = db.scalars(
        select(School).where(School.tenant_id == tenant_id).order_by(School.name)
    ).all()
    schools = [s for s in all_schools if scope is None or s.id in scope]
    ids = [s.id for s in schools]
    counts = _school_counts(db, tenant_id, ids) if ids else {}
    with_year = set(
        db.scalars(
            select(AcademicYear.school_id).where(
                AcademicYear.tenant_id == tenant_id,
                AcademicYear.status == "active",
                AcademicYear.school_id.in_(ids),
            )
        ).all()
    )

    regions = db.scalars(
        select(Region).where(Region.tenant_id == tenant_id).order_by(Region.name)
    ).all()
    parent = {r.id: r.parent_id for r in regions}
    # Every region a school sits under, the school's own region included.
    subtree_schools: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for s in all_schools:
        node = s.region_id
        seen: set[uuid.UUID] = set()
        while node is not None and node not in seen:
            seen.add(node)
            subtree_schools[node].append(s.id)
            node = parent.get(node)

    in_scope = set(ids)
    region_reports: list[RegionReport] = []
    for r in regions:
        members = subtree_schools.get(r.id, [])
        if scope is not None and (not members or not set(members) <= in_scope):
            continue
        total = Counts()
        for sid in members:
            total.add(counts[sid])
        region_reports.append(
            RegionReport(
                region_id=r.id,
                name=r.name,
                kind=r.kind,
                parent_id=r.parent_id,
                school_count=len(members),
                counts=total,
            )
        )

    totals = Counts()
    for c in counts.values():
        totals.add(c)
    return Overview(
        generated_at=datetime.now(UTC),
        tenant_wide=scope is None,
        totals=totals,
        regions=region_reports,
        schools=[
            SchoolReport(
                school_id=s.id,
                name=s.name,
                code=s.code,
                region_id=s.region_id,
                has_active_year=s.id in with_year,
                counts=counts[s.id],
            )
            for s in schools
        ],
    )
