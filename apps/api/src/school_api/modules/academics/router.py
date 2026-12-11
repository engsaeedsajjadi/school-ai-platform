import uuid
from collections.abc import Callable

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.academics import service
from school_api.modules.academics.schemas import (
    AcademicYearCreate,
    AcademicYearOut,
    ClassroomCreate,
    ClassroomOut,
    EnrollmentCreate,
    EnrollmentOut,
    EnrollmentTransfer,
    FieldCreate,
    FieldOut,
    GradeLevelCreate,
    GradeLevelOut,
    MyClassOut,
    SubjectCreate,
    SubjectOut,
    TeacherAssignmentCreate,
    TeacherAssignmentOut,
    TermCreate,
    TermOut,
)
from school_api.modules.audit import service as audit
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission
from school_api.modules.tenancy.models import School

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["academics"],
    responses=error_responses(401, 403, 404, 409),
)
S = "/schools/{school_id}"

READ = require_tenant_permission(Permission.ACADEMICS_READ)
MANAGE = require_tenant_permission(Permission.ACADEMICS_MANAGE)
ENROLL = require_tenant_permission(Permission.ENROLLMENTS_MANAGE)
ASSIGN = require_tenant_permission(Permission.TEACHING_ASSIGNMENTS_MANAGE)
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)


def _school(permission: Permission, dep: Callable[..., TenantAccess]):  # type: ignore[no-untyped-def]
    """Resolve the path school inside the caller's scope for `permission` (404 otherwise)."""

    def _dep(
        school_id: uuid.UUID,
        access: TenantAccess = Depends(dep),
        db: Session = Depends(get_db, scope="function"),
    ) -> tuple[TenantAccess, School]:
        return access, service.require_school(db, access, permission, school_id)

    return _dep


ReadCtx = Depends(_school(Permission.ACADEMICS_READ, READ))
ManageCtx = Depends(_school(Permission.ACADEMICS_MANAGE, MANAGE))
EnrollCtx = Depends(_school(Permission.ENROLLMENTS_MANAGE, ENROLL))
AssignCtx = Depends(_school(Permission.TEACHING_ASSIGNMENTS_MANAGE, ASSIGN))
Ctx = tuple[TenantAccess, School]


def _audit(
    db: Session, ctx: Ctx, action: str, target_type: str, target_id: uuid.UUID, **details: object
) -> None:
    access, school = ctx
    audit.record(
        db,
        action,
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type=target_type,
        target_id=target_id,
        details={"school_id": str(school.id), **{k: str(v) for k, v in details.items()}},
    )


# --- Years and terms ------------------------------------------------------------------------


@router.get(S + "/academic-years", response_model=list[AcademicYearOut])
def list_years(
    ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[AcademicYearOut]:
    return [AcademicYearOut.model_validate(y) for y in service.list_years(db, ctx[1])]


@router.post(S + "/academic-years", response_model=AcademicYearOut, status_code=201)
def create_year(
    body: AcademicYearCreate, ctx: Ctx = ManageCtx, db: Session = Depends(get_db, scope="function")
) -> AcademicYearOut:
    year = service.create_year(db, ctx[1], body)
    _audit(db, ctx, "academic_year.created", "academic_year", year.id)
    return AcademicYearOut.model_validate(year)


@router.post(S + "/academic-years/{year_id}/activate", response_model=AcademicYearOut)
def activate_year(
    year_id: uuid.UUID, ctx: Ctx = ManageCtx, db: Session = Depends(get_db, scope="function")
) -> AcademicYearOut:
    year = service.activate_year(db, ctx[1], year_id)
    _audit(db, ctx, "academic_year.activated", "academic_year", year.id)
    return AcademicYearOut.model_validate(year)


@router.get(S + "/academic-years/{year_id}/terms", response_model=list[TermOut])
def list_terms(
    year_id: uuid.UUID, ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[TermOut]:
    return [TermOut.model_validate(t) for t in service.list_terms(db, ctx[1], year_id)]


@router.post(S + "/academic-years/{year_id}/terms", response_model=TermOut, status_code=201)
def create_term(
    year_id: uuid.UUID,
    body: TermCreate,
    ctx: Ctx = ManageCtx,
    db: Session = Depends(get_db, scope="function"),
) -> TermOut:
    term = service.create_term(db, ctx[1], year_id, body)
    _audit(db, ctx, "term.created", "term", term.id)
    return TermOut.model_validate(term)


# --- Grade levels, fields, subjects ---------------------------------------------------------


@router.get(S + "/grade-levels", response_model=list[GradeLevelOut])
def list_grade_levels(
    ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[GradeLevelOut]:
    return [GradeLevelOut.model_validate(g) for g in service.list_grade_levels(db, ctx[1])]


@router.post(S + "/grade-levels", response_model=GradeLevelOut, status_code=201)
def create_grade_level(
    body: GradeLevelCreate, ctx: Ctx = ManageCtx, db: Session = Depends(get_db, scope="function")
) -> GradeLevelOut:
    row = service.create_grade_level(db, ctx[1], body)
    _audit(db, ctx, "grade_level.created", "grade_level", row.id)
    return GradeLevelOut.model_validate(row)


@router.get(S + "/fields", response_model=list[FieldOut])
def list_fields(
    ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[FieldOut]:
    return [FieldOut.model_validate(f) for f in service.list_fields(db, ctx[1])]


@router.post(S + "/fields", response_model=FieldOut, status_code=201)
def create_field(
    body: FieldCreate, ctx: Ctx = ManageCtx, db: Session = Depends(get_db, scope="function")
) -> FieldOut:
    row = service.create_field(db, ctx[1], body)
    _audit(db, ctx, "field.created", "field", row.id)
    return FieldOut.model_validate(row)


@router.get(S + "/subjects", response_model=list[SubjectOut])
def list_subjects(
    ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[SubjectOut]:
    return [SubjectOut.model_validate(s) for s in service.list_subjects(db, ctx[1])]


@router.post(S + "/subjects", response_model=SubjectOut, status_code=201)
def create_subject(
    body: SubjectCreate, ctx: Ctx = ManageCtx, db: Session = Depends(get_db, scope="function")
) -> SubjectOut:
    row = service.create_subject(db, ctx[1], body)
    _audit(db, ctx, "subject.created", "subject", row.id)
    return SubjectOut.model_validate(row)


# --- Classrooms and enrollment --------------------------------------------------------------


@router.get(S + "/classrooms", response_model=list[ClassroomOut])
def list_classrooms(
    academic_year_id: uuid.UUID | None = Query(default=None),
    ctx: Ctx = ReadCtx,
    db: Session = Depends(get_db, scope="function"),
) -> list[ClassroomOut]:
    return service.list_classrooms(db, ctx[1], academic_year_id)


@router.post(S + "/classrooms", response_model=ClassroomOut, status_code=201)
def create_classroom(
    body: ClassroomCreate, ctx: Ctx = ManageCtx, db: Session = Depends(get_db, scope="function")
) -> ClassroomOut:
    row = service.create_classroom(db, ctx[1], body)
    _audit(db, ctx, "classroom.created", "classroom", row.id)
    return row


@router.get(S + "/classrooms/{classroom_id}/enrollments", response_model=list[EnrollmentOut])
def roster(
    classroom_id: uuid.UUID, ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[EnrollmentOut]:
    return service.roster(db, ctx[0], ctx[1], classroom_id)


@router.post(
    S + "/classrooms/{classroom_id}/enrollments", response_model=EnrollmentOut, status_code=201
)
def enroll(
    classroom_id: uuid.UUID,
    body: EnrollmentCreate,
    ctx: Ctx = EnrollCtx,
    db: Session = Depends(get_db, scope="function"),
) -> EnrollmentOut:
    row = service.enroll(db, ctx[1], classroom_id, body.student_user_id)
    _audit(db, ctx, "enrollment.created", "enrollment", row.id, classroom_id=row.classroom_id)
    return row


@router.post(S + "/enrollments/{enrollment_id}/transfer", response_model=EnrollmentOut)
def transfer(
    enrollment_id: uuid.UUID,
    body: EnrollmentTransfer,
    ctx: Ctx = EnrollCtx,
    db: Session = Depends(get_db, scope="function"),
) -> EnrollmentOut:
    row = service.transfer(db, ctx[1], enrollment_id, body.classroom_id)
    _audit(
        db,
        ctx,
        "enrollment.transferred",
        "enrollment",
        enrollment_id,
        new_enrollment_id=row.id,
        classroom_id=row.classroom_id,
    )
    return row


@router.post(S + "/enrollments/{enrollment_id}/withdraw", response_model=EnrollmentOut)
def withdraw(
    enrollment_id: uuid.UUID, ctx: Ctx = EnrollCtx, db: Session = Depends(get_db, scope="function")
) -> EnrollmentOut:
    row = service.withdraw(db, ctx[1], enrollment_id)
    _audit(db, ctx, "enrollment.withdrawn", "enrollment", row.id)
    return row


# --- Teacher assignments --------------------------------------------------------------------


@router.get(S + "/teacher-assignments", response_model=list[TeacherAssignmentOut])
def list_assignments(
    ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[TeacherAssignmentOut]:
    return service.list_assignments(db, ctx[1])


@router.post(S + "/teacher-assignments", response_model=TeacherAssignmentOut, status_code=201)
def create_assignment(
    body: TeacherAssignmentCreate,
    ctx: Ctx = AssignCtx,
    db: Session = Depends(get_db, scope="function"),
) -> TeacherAssignmentOut:
    row = service.create_assignment(db, ctx[1], body)
    _audit(
        db,
        ctx,
        "teacher_assignment.created",
        "teacher_assignment",
        row.id,
        teacher_user_id=row.teacher_user_id,
    )
    return row


@router.delete(S + "/teacher-assignments/{assignment_id}", status_code=204)
def delete_assignment(
    assignment_id: uuid.UUID, ctx: Ctx = AssignCtx, db: Session = Depends(get_db, scope="function")
) -> Response:
    row = service.delete_assignment(db, ctx[1], assignment_id)
    _audit(
        db,
        ctx,
        "teacher_assignment.deleted",
        "teacher_assignment",
        assignment_id,
        teacher_user_id=row.teacher_user_id,
    )
    return Response(status_code=204)


# --- The caller's own classes ---------------------------------------------------------------


@router.get("/my-classes", response_model=list[MyClassOut])
def my_classes(
    access: TenantAccess = Depends(TENANT_READ), db: Session = Depends(get_db, scope="function")
) -> list[MyClassOut]:
    return service.my_classes(db, access)
