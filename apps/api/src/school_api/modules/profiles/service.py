import uuid
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError, not_found
from school_api.modules.identity.models import User
from school_api.modules.profiles.models import StudentProfile, TeacherProfile
from school_api.modules.profiles.schemas import (
    PersonProfile,
    StudentProfileIn,
    StudentProfileOut,
    TeacherProfileIn,
    TeacherProfileOut,
)
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import Membership

_PERSIAN = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def _active(db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership).where(
                Membership.tenant_id == tenant_id,
                Membership.user_id == user_id,
                Membership.status == "active",
            )
        ).all()
    )


def _covers(access: TenantAccess, permission: Permission, memberships: list[Membership]) -> bool:
    """The caller's scope for `permission` includes one of these memberships."""
    scope = access.scope_for(permission)
    if scope is None:
        return bool(memberships)
    return any(m.school_id in scope for m in memberships if m.school_id is not None)


def _profile(
    db: Session, tenant_id: uuid.UUID, user: User, roles: list[str], can_edit: bool
) -> PersonProfile:
    student = teacher = None
    if "student" in roles:
        sp = db.get(StudentProfile, (tenant_id, user.id))
        student = StudentProfileOut(
            student_number=sp.student_number if sp else None,
            birth_date=sp.birth_date if sp else None,
        )
    if "teacher" in roles:
        tp = db.get(TeacherProfile, (tenant_id, user.id))
        teacher = TeacherProfileOut(
            employee_number=tp.employee_number if tp else None,
            specialty=tp.specialty if tp else None,
            qualification=tp.qualification if tp else None,
        )
    return PersonProfile(
        user_id=user.id,
        display_name=user.display_name,
        email=user.email,
        phone=user.phone,
        roles=sorted(set(roles)),
        student=student,
        teacher=teacher,
        can_edit=can_edit,
    )


def get_profile(db: Session, access: TenantAccess, user_id: uuid.UUID) -> PersonProfile:
    memberships = _active(db, access.tenant.id, user_id)
    user = db.get(User, user_id)
    if user is None or not _covers(access, Permission.TENANT_MEMBERS_READ, memberships):
        raise not_found("person")
    # Only the roles the caller can see: a school's staff do not learn what the person does at
    # other schools, nor see the profile that goes with a role held elsewhere.
    scope = access.scope_for(Permission.TENANT_MEMBERS_READ)
    visible = [m for m in memberships if scope is None or m.school_id in scope]
    editable = [m for m in visible if m.role in ("student", "teacher")]
    can_edit = _covers(access, Permission.TENANT_MEMBERS_MANAGE, editable)
    return _profile(db, access.tenant.id, user, [m.role for m in visible], can_edit)


def my_profile(db: Session, access: TenantAccess) -> PersonProfile:
    user = access.principal.user
    roles = [m.role for m in _active(db, access.tenant.id, user.id)]
    return _profile(db, access.tenant.id, user, roles, can_edit=False)


def _editable_target(
    db: Session, access: TenantAccess, user_id: uuid.UUID, role: str
) -> list[Membership]:
    memberships = [m for m in _active(db, access.tenant.id, user_id) if m.role == role]
    if not memberships or not _covers(access, Permission.TENANT_MEMBERS_MANAGE, memberships):
        raise not_found("person")
    return memberships


def _code(value: str | None) -> str | None:
    return value.translate(_PERSIAN) if value is not None else None


def _save(db: Session, row: StudentProfile | TeacherProfile, field: str) -> None:
    db.add(row)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise AppError(
            409, "conflict", "This number is already used here", {"field": field}
        ) from None


def put_student(
    db: Session, access: TenantAccess, user_id: uuid.UUID, body: StudentProfileIn
) -> PersonProfile:
    _editable_target(db, access, user_id, "student")
    if body.birth_date is not None and not (
        date(1900, 1, 1) <= body.birth_date <= datetime.now(UTC).date()
    ):
        raise AppError(
            422, "validation_error", "birth_date is out of range", {"field": "birth_date"}
        )
    row = db.get(StudentProfile, (access.tenant.id, user_id)) or StudentProfile(
        tenant_id=access.tenant.id, user_id=user_id
    )
    row.student_number = _code(body.student_number)
    row.birth_date = body.birth_date
    row.updated_by_user_id = access.principal.user.id
    _save(db, row, "student_number")
    return get_profile(db, access, user_id)


def put_teacher(
    db: Session, access: TenantAccess, user_id: uuid.UUID, body: TeacherProfileIn
) -> PersonProfile:
    _editable_target(db, access, user_id, "teacher")
    row = db.get(TeacherProfile, (access.tenant.id, user_id)) or TeacherProfile(
        tenant_id=access.tenant.id, user_id=user_id
    )
    row.employee_number = _code(body.employee_number)
    row.specialty = body.specialty
    row.qualification = body.qualification
    row.updated_by_user_id = access.principal.user.id
    _save(db, row, "employee_number")
    return get_profile(db, access, user_id)
