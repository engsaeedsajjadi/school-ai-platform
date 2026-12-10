import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.profiles import service
from school_api.modules.profiles.schemas import PersonProfile, StudentProfileIn, TeacherProfileIn
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}", tags=["profiles"], responses=error_responses(401, 403, 404, 409)
)
READ = require_tenant_permission(Permission.TENANT_READ)
MEMBERS_READ = require_tenant_permission(Permission.TENANT_MEMBERS_READ)
MEMBERS_MANAGE = require_tenant_permission(Permission.TENANT_MEMBERS_MANAGE)


@router.get("/my-profile", response_model=PersonProfile)
def my_profile(
    access: TenantAccess = Depends(READ), db: Session = Depends(get_db, scope="function")
) -> PersonProfile:
    return service.my_profile(db, access)


@router.get("/people/{user_id}/profile", response_model=PersonProfile)
def get_profile(
    user_id: uuid.UUID,
    access: TenantAccess = Depends(MEMBERS_READ),
    db: Session = Depends(get_db, scope="function"),
) -> PersonProfile:
    return service.get_profile(db, access, user_id)


def _audit(db: Session, access: TenantAccess, user_id: uuid.UUID, kind: str) -> None:
    audit.record(
        db,
        "profile.updated",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="user",
        target_id=user_id,
        details={"profile": kind},
    )


@router.put("/people/{user_id}/profile/student", response_model=PersonProfile)
def put_student(
    user_id: uuid.UUID,
    body: StudentProfileIn,
    access: TenantAccess = Depends(MEMBERS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> PersonProfile:
    out = service.put_student(db, access, user_id, body)
    _audit(db, access, user_id, "student")
    return out


@router.put("/people/{user_id}/profile/teacher", response_model=PersonProfile)
def put_teacher(
    user_id: uuid.UUID,
    body: TeacherProfileIn,
    access: TenantAccess = Depends(MEMBERS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> PersonProfile:
    out = service.put_teacher(db, access, user_id, body)
    _audit(db, access, user_id, "teacher")
    return out
