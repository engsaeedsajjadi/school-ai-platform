"""Adaptive learning API (phase 10, ADR-0022).

- Learner: `/my-learning` (own picture in each school) and `/my-learning/reviews/{id}`.
- Staff: `/schools/{s}/learners/{student}/learning`, the class view, suggestions a teacher sets
  aside, replaces or adds, a teacher's own judgement of need, and the quality report. Who may
  look is decided per request: learning.insights.read for a whole school, otherwise only the
  teacher of the learner's classroom and only for the subjects they teach there (404 else).
- Guardian: `/my-children/{student}/learning`, the plain-language summary (D-77).
- Curriculum: `/schools/{s}/units/{u}/prerequisites`, read with academics.read and set with
  academics.planning.manage.
"""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.academics.service import require_school
from school_api.modules.adaptive import service
from school_api.modules.adaptive.schemas import (
    ChildLearningOut,
    ClassInsightOut,
    DecisionIn,
    LearningOut,
    OverrideIn,
    PrerequisitesIn,
    PrerequisitesOut,
    ProfileOut,
    QualityOut,
    RecommendationOut,
    RecomputeOut,
    ReviewIn,
    ReviewOut,
    TeacherRecommendationIn,
)
from school_api.modules.billing.deps import require_tenant_feature
from school_api.modules.portal.service import child
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["adaptive learning"],
    responses=error_responses(401, 403, 404, 409, 422, 429),
)

TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
# Class-wide insight is part of the plan's advanced reports, the guardian's view of the
# guardian portal (ADR-0024). A learner's own path is never behind a plan.
INSIGHTS = require_tenant_feature(Permission.TENANT_READ, "advanced_reports")
CHILDREN_READ = require_tenant_feature(Permission.GUARDIAN_CHILDREN_READ, "parent_portal")
DB = Depends(get_db, scope="function")
S = "/schools/{school_id}"


@router.get("/my-learning", response_model=list[LearningOut])
def my_learning(access: TenantAccess = Depends(TENANT_READ), db: Session = DB) -> list[LearningOut]:
    return service.my_learning(db, access)


@router.post("/my-learning/reviews/{review_id}", response_model=ReviewOut)
def review(
    review_id: uuid.UUID,
    body: ReviewIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> ReviewOut:
    return service.review(db, access, review_id, body.rating)


@router.get(S + "/learners/{student_user_id}/learning", response_model=LearningOut)
def learner(
    school_id: uuid.UUID,
    student_user_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> LearningOut:
    return service.learner_learning(db, access, school_id, student_user_id)


@router.post(
    S + "/learners/{student_user_id}/recommendations",
    response_model=RecommendationOut,
    status_code=201,
)
def add_recommendation(
    school_id: uuid.UUID,
    student_user_id: uuid.UUID,
    body: TeacherRecommendationIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> RecommendationOut:
    return service.suggest(db, access, school_id, student_user_id, body)


@router.put(S + "/learners/{student_user_id}/support", response_model=ProfileOut)
def set_support(
    school_id: uuid.UUID,
    student_user_id: uuid.UUID,
    body: OverrideIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> ProfileOut:
    return service.set_override(db, access, school_id, student_user_id, body)


@router.post(S + "/recommendations/{rec_id}/dismiss", response_model=RecommendationOut)
def dismiss(
    school_id: uuid.UUID,
    rec_id: uuid.UUID,
    body: DecisionIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> RecommendationOut:
    return service.dismiss(db, access, school_id, rec_id, body.note)


@router.post(
    S + "/recommendations/{rec_id}/override", response_model=RecommendationOut, status_code=201
)
def override(
    school_id: uuid.UUID,
    rec_id: uuid.UUID,
    body: TeacherRecommendationIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> RecommendationOut:
    return service.override(db, access, school_id, rec_id, body)


@router.get(S + "/classrooms/{classroom_id}/learning", response_model=ClassInsightOut)
def class_view(
    school_id: uuid.UUID,
    classroom_id: uuid.UUID,
    subject_id: uuid.UUID = Query(),
    access: TenantAccess = Depends(INSIGHTS),
    db: Session = DB,
) -> ClassInsightOut:
    return service.class_insight(db, access, school_id, classroom_id, subject_id)


@router.post(
    S + "/classrooms/{classroom_id}/learning/recompute",
    response_model=RecomputeOut,
    status_code=202,
)
def recompute_class(
    school_id: uuid.UUID,
    classroom_id: uuid.UUID,
    access: TenantAccess = Depends(INSIGHTS),
    db: Session = DB,
) -> RecomputeOut:
    return RecomputeOut(students=service.recompute_classroom(db, access, school_id, classroom_id))


@router.get(S + "/learning/quality", response_model=QualityOut)
def quality(
    school_id: uuid.UUID, access: TenantAccess = Depends(INSIGHTS), db: Session = DB
) -> QualityOut:
    return service.quality(db, access, school_id)


@router.get(S + "/units/{unit_id}/prerequisites", response_model=PrerequisitesOut)
def get_prerequisites(
    school_id: uuid.UUID,
    unit_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> PrerequisitesOut:
    school = require_school(db, access, Permission.ACADEMICS_READ, school_id)
    return service.get_prerequisites(db, school, unit_id)


@router.put(S + "/units/{unit_id}/prerequisites", response_model=PrerequisitesOut)
def set_prerequisites(
    school_id: uuid.UUID,
    unit_id: uuid.UUID,
    body: PrerequisitesIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> PrerequisitesOut:
    school = require_school(db, access, Permission.PLANNING_MANAGE, school_id)
    return service.set_prerequisites(db, access, school, unit_id, body.prerequisite_unit_ids)


@router.get("/my-children/{student_user_id}/learning", response_model=list[ChildLearningOut])
def child_learning(
    student_user_id: uuid.UUID,
    access: TenantAccess = Depends(CHILDREN_READ),
    db: Session = DB,
) -> list[ChildLearningOut]:
    child(db, access, student_user_id, "learning")
    return service.child_learning(db, access.tenant.id, student_user_id)
