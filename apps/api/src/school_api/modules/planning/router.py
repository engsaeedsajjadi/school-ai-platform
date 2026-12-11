import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses, forbidden, not_found
from school_api.db.session import get_db
from school_api.modules.academics.router import Ctx, ReadCtx, _school
from school_api.modules.audit import service as audit
from school_api.modules.planning import service
from school_api.modules.planning.schemas import (
    CalendarDay,
    CourseCreate,
    CourseOut,
    CourseUpdate,
    EntryCreate,
    EntryOut,
    HolidayCreate,
    HolidayOut,
    MyTimetableEntry,
    ScheduleCreate,
    ScheduleOut,
    ScheduleUpdate,
    UnitCreate,
    UnitOrder,
    UnitOut,
    UnitUpdate,
)
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission
from school_api.modules.tenancy.models import School

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["planning"],
    responses=error_responses(401, 403, 404, 409),
)
S = "/schools/{school_id}"

PLAN = require_tenant_permission(Permission.PLANNING_MANAGE)
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
PlanCtx = Depends(_school(Permission.PLANNING_MANAGE, PLAN))


def _audit(
    db: Session,
    access: TenantAccess,
    action: str,
    target_type: str,
    target_id: uuid.UUID,
    school: School | None,
    **details: object,
) -> None:
    extra = {k: str(v) for k, v in details.items()}
    if school is not None:
        extra["school_id"] = str(school.id)
    audit.record(
        db,
        action,
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type=target_type,
        target_id=target_id,
        details=extra,
    )


# --- Schedules ------------------------------------------------------------------------------


@router.get(S + "/schedules", response_model=list[ScheduleOut])
def list_schedules(
    academic_year_id: uuid.UUID | None = None,
    ctx: Ctx = ReadCtx,
    db: Session = Depends(get_db, scope="function"),
) -> list[ScheduleOut]:
    rows = service.list_schedules(db, ctx[1], academic_year_id)
    return [ScheduleOut.model_validate(r) for r in rows]


@router.post(S + "/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(
    body: ScheduleCreate, ctx: Ctx = PlanCtx, db: Session = Depends(get_db, scope="function")
) -> ScheduleOut:
    row = service.create_schedule(db, ctx[1], body)
    _audit(db, ctx[0], "schedule.created", "schedule", row.id, ctx[1])
    return ScheduleOut.model_validate(row)


@router.patch(S + "/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    schedule_id: uuid.UUID,
    body: ScheduleUpdate,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> ScheduleOut:
    row = service.update_schedule(db, ctx[1], schedule_id, body)
    _audit(db, ctx[0], "schedule.updated", "schedule", row.id, ctx[1], status=row.status)
    return ScheduleOut.model_validate(row)


@router.delete(S + "/schedules/{schedule_id}", status_code=204)
def delete_schedule(
    schedule_id: uuid.UUID, ctx: Ctx = PlanCtx, db: Session = Depends(get_db, scope="function")
) -> Response:
    row = service.delete_schedule(db, ctx[1], schedule_id)
    _audit(db, ctx[0], "schedule.deleted", "schedule", row.id, ctx[1])
    return Response(status_code=204)


@router.get(S + "/schedules/{schedule_id}/entries", response_model=list[EntryOut])
def list_entries(
    schedule_id: uuid.UUID, ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[EntryOut]:
    return service.list_entries(db, ctx[1], schedule_id)


@router.post(
    S + "/schedules/{schedule_id}/entries",
    response_model=EntryOut,
    status_code=201,
    responses=error_responses(422),
)
def create_entry(
    schedule_id: uuid.UUID,
    body: EntryCreate,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> EntryOut:
    """409 `schedule_conflict` lists the entries the slot collides with (same classroom,
    teacher or room on that weekday)."""
    out = service.create_entry(db, ctx[1], schedule_id, body)
    _audit(db, ctx[0], "schedule_entry.created", "schedule_entry", out.id, ctx[1])
    return out


@router.delete(S + "/schedules/{schedule_id}/entries/{entry_id}", status_code=204)
def delete_entry(
    schedule_id: uuid.UUID,
    entry_id: uuid.UUID,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    row = service.delete_entry(db, ctx[1], schedule_id, entry_id)
    _audit(db, ctx[0], "schedule_entry.deleted", "schedule_entry", row.id, ctx[1])
    return Response(status_code=204)


@router.get("/my-timetable", response_model=list[MyTimetableEntry])
def my_timetable(
    on: date | None = Query(None, description="Day whose terms apply; default today"),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> list[MyTimetableEntry]:
    """The caller's own week: classes they teach or attend, from active schedules."""
    return service.my_timetable(db, access, on)


# --- Holidays and calendar ------------------------------------------------------------------


@router.get(S + "/holidays", response_model=list[HolidayOut])
def list_school_holidays(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    ctx: Ctx = ReadCtx,
    db: Session = Depends(get_db, scope="function"),
) -> list[HolidayOut]:
    rows = service.list_holidays(db, ctx[1].tenant_id, ctx[1].id, from_, to)
    return [HolidayOut.model_validate(r) for r in rows]


@router.post(S + "/holidays", response_model=HolidayOut, status_code=201)
def create_school_holiday(
    body: HolidayCreate, ctx: Ctx = PlanCtx, db: Session = Depends(get_db, scope="function")
) -> HolidayOut:
    access, school = ctx
    row = service.create_holiday(db, school.tenant_id, school.id, body, access.principal.user.id)
    _audit(db, access, "holiday.created", "holiday", row.id, school)
    return HolidayOut.model_validate(row)


@router.delete(S + "/holidays/{holiday_id}", status_code=204)
def delete_school_holiday(
    holiday_id: uuid.UUID, ctx: Ctx = PlanCtx, db: Session = Depends(get_db, scope="function")
) -> Response:
    row = service.delete_holiday(db, ctx[1].tenant_id, ctx[1].id, holiday_id)
    _audit(db, ctx[0], "holiday.deleted", "holiday", row.id, ctx[1])
    return Response(status_code=204)


def _tenant_wide(access: TenantAccess) -> None:
    """Tenant-wide holidays apply to every school: only a tenant-wide planner sets them."""
    if access.scope_for(Permission.PLANNING_MANAGE) is not None:
        raise forbidden()


@router.get("/holidays", response_model=list[HolidayOut])
def list_tenant_holidays(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> list[HolidayOut]:
    rows = service.list_holidays(db, access.tenant.id, None, from_, to, tenant_only=True)
    return [HolidayOut.model_validate(r) for r in rows]


@router.post("/holidays", response_model=HolidayOut, status_code=201)
def create_tenant_holiday(
    body: HolidayCreate,
    access: TenantAccess = Depends(PLAN),
    db: Session = Depends(get_db, scope="function"),
) -> HolidayOut:
    _tenant_wide(access)
    row = service.create_holiday(db, access.tenant.id, None, body, access.principal.user.id)
    _audit(db, access, "holiday.created", "holiday", row.id, None, scope="tenant")
    return HolidayOut.model_validate(row)


@router.delete("/holidays/{holiday_id}", status_code=204)
def delete_tenant_holiday(
    holiday_id: uuid.UUID,
    access: TenantAccess = Depends(PLAN),
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    _tenant_wide(access)
    row = service.delete_holiday(db, access.tenant.id, None, holiday_id)
    _audit(db, access, "holiday.deleted", "holiday", row.id, None, scope="tenant")
    return Response(status_code=204)


@router.get(S + "/calendar", response_model=list[CalendarDay], responses=error_responses(422))
def school_calendar(
    school_id: uuid.UUID,
    from_: date = Query(alias="from"),
    to: date = Query(),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> list[CalendarDay]:
    """Day by day: weekend, holidays and term. Open to every member of the school (students
    and parents included), not only to staff."""
    school = db.get(School, school_id)
    member = any(a.covers(school_id) for a in access.assignments) or access.has_in_school(
        Permission.ACADEMICS_READ, school_id
    )
    if school is None or school.tenant_id != access.tenant.id or not member:
        raise not_found("school")
    return service.calendar(db, school, from_, to)


# --- Courses and curriculum units -----------------------------------------------------------


@router.get(S + "/courses", response_model=list[CourseOut])
def list_courses(
    academic_year_id: uuid.UUID | None = None,
    ctx: Ctx = ReadCtx,
    db: Session = Depends(get_db, scope="function"),
) -> list[CourseOut]:
    return [CourseOut.model_validate(c) for c in service.list_courses(db, ctx[1], academic_year_id)]


@router.post(S + "/courses", response_model=CourseOut, status_code=201)
def create_course(
    body: CourseCreate, ctx: Ctx = PlanCtx, db: Session = Depends(get_db, scope="function")
) -> CourseOut:
    row = service.create_course(db, ctx[1], body)
    _audit(db, ctx[0], "course.created", "course", row.id, ctx[1])
    return CourseOut.model_validate(row)


@router.patch(S + "/courses/{course_id}", response_model=CourseOut)
def update_course(
    course_id: uuid.UUID,
    body: CourseUpdate,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> CourseOut:
    row = service.update_course(db, ctx[1], course_id, body)
    _audit(db, ctx[0], "course.updated", "course", row.id, ctx[1])
    return CourseOut.model_validate(row)


@router.delete(S + "/courses/{course_id}", status_code=204)
def delete_course(
    course_id: uuid.UUID, ctx: Ctx = PlanCtx, db: Session = Depends(get_db, scope="function")
) -> Response:
    row = service.delete_course(db, ctx[1], course_id)
    _audit(db, ctx[0], "course.deleted", "course", row.id, ctx[1])
    return Response(status_code=204)


@router.get(S + "/courses/{course_id}/units", response_model=list[UnitOut])
def list_units(
    course_id: uuid.UUID, ctx: Ctx = ReadCtx, db: Session = Depends(get_db, scope="function")
) -> list[UnitOut]:
    return [UnitOut.model_validate(u) for u in service.list_units(db, ctx[1], course_id)]


@router.post(S + "/courses/{course_id}/units", response_model=UnitOut, status_code=201)
def create_unit(
    course_id: uuid.UUID,
    body: UnitCreate,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> UnitOut:
    row = service.create_unit(db, ctx[1], course_id, body)
    _audit(db, ctx[0], "curriculum_unit.created", "curriculum_unit", row.id, ctx[1])
    return UnitOut.model_validate(row)


@router.patch(S + "/courses/{course_id}/units/{unit_id}", response_model=UnitOut)
def update_unit(
    course_id: uuid.UUID,
    unit_id: uuid.UUID,
    body: UnitUpdate,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> UnitOut:
    row = service.update_unit(db, ctx[1], course_id, unit_id, body)
    _audit(db, ctx[0], "curriculum_unit.updated", "curriculum_unit", row.id, ctx[1])
    return UnitOut.model_validate(row)


@router.delete(S + "/courses/{course_id}/units/{unit_id}", status_code=204)
def delete_unit(
    course_id: uuid.UUID,
    unit_id: uuid.UUID,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    row = service.delete_unit(db, ctx[1], course_id, unit_id)
    _audit(db, ctx[0], "curriculum_unit.deleted", "curriculum_unit", row.id, ctx[1])
    return Response(status_code=204)


@router.put(S + "/courses/{course_id}/units/order", response_model=list[UnitOut])
def reorder_units(
    course_id: uuid.UUID,
    body: UnitOrder,
    ctx: Ctx = PlanCtx,
    db: Session = Depends(get_db, scope="function"),
) -> list[UnitOut]:
    rows = service.reorder_units(db, ctx[1], course_id, body)
    _audit(db, ctx[0], "curriculum_unit.reordered", "course", course_id, ctx[1])
    return [UnitOut.model_validate(u) for u in rows]
