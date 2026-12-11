"""Rubrics of a school (phase 6)."""

import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.grading import service
from school_api.modules.grading.schemas import RubricCreate, RubricOut, RubricUpdate
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}/schools/{school_id}",
    tags=["assessment"],
    responses=error_responses(401, 403, 404, 409),
)
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)


def _actor(
    school_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> service.Actor:
    return service.actor(db, access, school_id)


ActorDep = Depends(_actor)


@router.get("/rubrics", response_model=list[RubricOut])
def list_rubrics(
    act: service.Actor = ActorDep, db: Session = Depends(get_db, scope="function")
) -> list[RubricOut]:
    return service.list_rubrics(db, act)


@router.post("/rubrics", response_model=RubricOut, status_code=201)
def create_rubric(
    body: RubricCreate,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> RubricOut:
    row = service.create_rubric(db, act, body)
    act.audit(db, "rubric.created", "rubric", row.id)
    return service.rubric_out(db, row)


@router.get("/rubrics/{rubric_id}", response_model=RubricOut)
def get_rubric(
    rubric_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> RubricOut:
    return service.rubric_out(db, service.get_rubric(db, act, rubric_id))


@router.patch("/rubrics/{rubric_id}", response_model=RubricOut)
def update_rubric(
    rubric_id: uuid.UUID,
    body: RubricUpdate,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> RubricOut:
    row = service.update_rubric(db, act, rubric_id, body)
    act.audit(db, "rubric.updated", "rubric", row.id)
    return service.rubric_out(db, row)


@router.delete("/rubrics/{rubric_id}", status_code=204)
def delete_rubric(
    rubric_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    row = service.delete_rubric(db, act, rubric_id)
    act.audit(db, "rubric.deleted", "rubric", row.id)
    return Response(status_code=204)
