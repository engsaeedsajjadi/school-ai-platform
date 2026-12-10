import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.identity.deps import Principal, require_platform_permission
from school_api.modules.tenancy import service
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission
from school_api.modules.tenancy.schemas import (
    ChildConsentsOut,
    ChildOut,
    ConsentDecisionIn,
    ConsentRecordOut,
    GuardianRelationCreate,
    GuardianRelationOut,
    GuardianRelationVerify,
    MemberCreate,
    MemberCreated,
    MemberOut,
    MemberPage,
    MemberStatusUpdate,
    RegionCreate,
    RegionOut,
    SchoolCreate,
    SchoolOut,
    SchoolRegionUpdate,
    SupportGrantCreate,
    SupportGrantOut,
    TenantAccessOut,
    TenantBootstrapRequest,
    TenantBootstrapResponse,
    TenantOut,
    TenantPage,
    TenantRole,
)

platform_router = APIRouter(
    prefix="/platform/tenants", tags=["platform"], responses=error_responses(401, 403, 404, 409)
)
tenant_router = APIRouter(
    prefix="/tenants/{tenant_id}", tags=["tenants"], responses=error_responses(401, 403, 404, 409)
)

READ = require_tenant_permission(Permission.TENANT_READ)
MEMBERS_READ = require_tenant_permission(Permission.TENANT_MEMBERS_READ)
MEMBERS_MANAGE = require_tenant_permission(Permission.TENANT_MEMBERS_MANAGE)
SCHOOLS_MANAGE = require_tenant_permission(Permission.TENANT_SCHOOLS_MANAGE)
GUARDIANS_MANAGE = require_tenant_permission(Permission.TENANT_GUARDIANS_MANAGE)
REGIONS_MANAGE = require_tenant_permission(Permission.TENANT_REGIONS_MANAGE)
SUPPORT_GRANT = require_tenant_permission(Permission.TENANT_SUPPORT_GRANT)
CHILDREN_READ = require_tenant_permission(Permission.GUARDIAN_CHILDREN_READ)
CONSENTS_READ = require_tenant_permission(Permission.TENANT_CONSENTS_READ)


# --- Platform -------------------------------------------------------------------------------


@platform_router.post("", response_model=TenantBootstrapResponse, status_code=201)
def bootstrap_tenant(
    body: TenantBootstrapRequest,
    principal: Principal = Depends(require_platform_permission(Permission.PLATFORM_TENANTS_CREATE)),
    db: Session = Depends(get_db, scope="function"),
) -> TenantBootstrapResponse:
    tenant, owner, created = service.bootstrap_tenant(db, body)
    audit.record(
        db,
        "tenant.bootstrap",
        "success",
        actor_user_id=principal.user.id,
        tenant_id=tenant.id,
        target_type="tenant",
        target_id=tenant.id,
        details={"owner_user_id": str(owner.id), "owner_created": created},
    )
    audit.record(
        db,
        "membership.role_granted",
        "success",
        actor_user_id=principal.user.id,
        tenant_id=tenant.id,
        target_type="user",
        target_id=owner.id,
        details={"role": "organization_owner"},
    )
    return TenantBootstrapResponse(
        tenant=TenantOut.model_validate(tenant), owner_user_id=owner.id, owner_created=created
    )


@platform_router.get("", response_model=TenantPage)
def list_tenants(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_platform_permission(Permission.PLATFORM_TENANTS_READ)),
    db: Session = Depends(get_db, scope="function"),
) -> TenantPage:
    items, total = service.list_tenants(db, limit, offset)
    return TenantPage(
        items=[TenantOut.model_validate(t) for t in items], total=total, limit=limit, offset=offset
    )


# --- Tenant ---------------------------------------------------------------------------------


@tenant_router.get("", response_model=TenantOut)
def get_tenant(access: TenantAccess = Depends(READ)) -> TenantOut:
    return TenantOut.model_validate(access.tenant)


@tenant_router.get("/access", response_model=TenantAccessOut)
def my_access(access: TenantAccess = Depends(READ)) -> TenantAccessOut:
    member_scope = access.scope_for(Permission.TENANT_MEMBERS_MANAGE)
    return TenantAccessOut(
        tenant=TenantOut.model_validate(access.tenant),
        roles=list(access.roles),
        permissions=sorted(p.value for p in access.permissions),
        school_ids=sorted(
            {a.school_id for a in access.assignments if a.school_id}
            | {s for a in access.assignments for s in a.region_schools},
            key=str,
        ),
        region_ids=sorted({a.region_id for a in access.assignments if a.region_id}, key=str),
        member_school_ids=None if member_scope is None else sorted(member_scope, key=str),
        via_support_grant=access.via_support_grant,
    )


@tenant_router.get("/schools", response_model=list[SchoolOut])
def list_schools(
    access: TenantAccess = Depends(READ), db: Session = Depends(get_db, scope="function")
) -> list[SchoolOut]:
    return [SchoolOut.model_validate(s) for s in service.list_schools(db, access)]


@tenant_router.post("/schools", response_model=SchoolOut, status_code=201)
def create_school(
    body: SchoolCreate,
    access: TenantAccess = Depends(SCHOOLS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> SchoolOut:
    school = service.create_school(db, access, body)
    audit.record(
        db,
        "school.created",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="school",
        target_id=school.id,
    )
    return SchoolOut.model_validate(school)


@tenant_router.patch("/schools/{school_id}/region", response_model=SchoolOut)
def set_school_region(
    school_id: uuid.UUID,
    body: SchoolRegionUpdate,
    access: TenantAccess = Depends(REGIONS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> SchoolOut:
    school, previous = service.set_school_region(db, access, school_id, body.region_id)
    audit.record(
        db,
        "school.region_changed",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="school",
        target_id=school.id,
        details={
            "from": str(previous) if previous else None,
            "to": str(school.region_id) if school.region_id else None,
        },
    )
    return SchoolOut.model_validate(school)


@tenant_router.get("/regions", response_model=list[RegionOut])
def list_regions(
    access: TenantAccess = Depends(READ), db: Session = Depends(get_db, scope="function")
) -> list[RegionOut]:
    return [RegionOut.model_validate(r) for r in service.list_regions(db, access)]


@tenant_router.post("/regions", response_model=RegionOut, status_code=201)
def create_region(
    body: RegionCreate,
    access: TenantAccess = Depends(REGIONS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> RegionOut:
    region = service.create_region(db, access, body)
    audit.record(
        db,
        "region.created",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="region",
        target_id=region.id,
        details={"kind": region.kind},
    )
    return RegionOut.model_validate(region)


@tenant_router.get("/members", response_model=MemberPage)
def list_members(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    role: TenantRole | None = Query(default=None),
    school_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None, min_length=1, max_length=100),
    access: TenantAccess = Depends(MEMBERS_READ),
    db: Session = Depends(get_db, scope="function"),
) -> MemberPage:
    items, total = service.list_members(db, access, limit, offset, role, school_id, q)
    return MemberPage(items=items, total=total, limit=limit, offset=offset)


@tenant_router.post("/members", response_model=MemberCreated, status_code=201)
def add_member(
    body: MemberCreate,
    access: TenantAccess = Depends(MEMBERS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> MemberCreated:
    member, created = service.add_member(db, access, body)
    audit.record(
        db,
        "membership.role_granted",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="user",
        target_id=member.user_id,
        details={
            "role": member.role,
            "school_id": str(member.school_id) if member.school_id else None,
            "region_id": str(member.region_id) if member.region_id else None,
            "user_created": created,
        },
    )
    return MemberCreated(member=member, user_created=created)


@tenant_router.patch("/members/{membership_id}", response_model=MemberOut)
def update_member_status(
    membership_id: uuid.UUID,
    body: MemberStatusUpdate,
    access: TenantAccess = Depends(MEMBERS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> MemberOut:
    member = service.set_member_status(db, access, membership_id, body.status)
    audit.record(
        db,
        "membership.status_changed",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="membership",
        target_id=membership_id,
        details={"status": body.status, "role": member.role},
    )
    return member


@tenant_router.get("/guardian-relations", response_model=list[GuardianRelationOut])
def list_guardian_relations(
    access: TenantAccess = Depends(GUARDIANS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> list[GuardianRelationOut]:
    return service.list_guardian_relations(db, access)


@tenant_router.post("/guardian-relations", status_code=201, response_model=GuardianRelationOut)
def create_guardian_relation(
    body: GuardianRelationCreate,
    access: TenantAccess = Depends(GUARDIANS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> GuardianRelationOut:
    relation = service.create_guardian_relation(db, access, body)
    audit.record(
        db,
        "guardian_relation.created",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="guardian_relation",
        target_id=relation.id,
    )
    return next(r for r in service.list_guardian_relations(db, access) if r.id == relation.id)


@tenant_router.post("/guardian-relations/{relation_id}/verify", response_model=GuardianRelationOut)
def verify_guardian_relation(
    relation_id: uuid.UUID,
    body: GuardianRelationVerify,
    access: TenantAccess = Depends(GUARDIANS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> GuardianRelationOut:
    service.verify_guardian_relation(db, access, relation_id, body)
    audit.record(
        db,
        "guardian_relation.verified",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="guardian_relation",
        target_id=relation_id,
        details={"method": body.method},
    )
    return next(r for r in service.list_guardian_relations(db, access) if r.id == relation_id)


@tenant_router.post("/guardian-relations/{relation_id}/revoke", response_model=GuardianRelationOut)
def revoke_guardian_relation(
    relation_id: uuid.UUID,
    access: TenantAccess = Depends(GUARDIANS_MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> GuardianRelationOut:
    service.revoke_guardian_relation(db, access, relation_id)
    audit.record(
        db,
        "guardian_relation.revoked",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="guardian_relation",
        target_id=relation_id,
    )
    return next(r for r in service.list_guardian_relations(db, access) if r.id == relation_id)


@tenant_router.get("/my-children", response_model=list[ChildOut])
def my_children(
    access: TenantAccess = Depends(CHILDREN_READ), db: Session = Depends(get_db, scope="function")
) -> list[ChildOut]:
    return service.my_children(db, access)


@tenant_router.get("/my-children/{student_user_id}/consents", response_model=ChildConsentsOut)
def child_consents(
    student_user_id: uuid.UUID,
    access: TenantAccess = Depends(CHILDREN_READ),
    db: Session = Depends(get_db, scope="function"),
) -> ChildConsentsOut:
    return service.child_consents(db, access, student_user_id)


@tenant_router.post("/my-children/{student_user_id}/consents", response_model=ChildConsentsOut)
def record_consent(
    student_user_id: uuid.UUID,
    body: ConsentDecisionIn,
    access: TenantAccess = Depends(CHILDREN_READ),
    db: Session = Depends(get_db, scope="function"),
) -> ChildConsentsOut:
    record = service.record_consent(db, access, student_user_id, body)
    audit.record(
        db,
        f"consent.{body.decision}",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="consent_record",
        target_id=record.id,
        details={"consent_type": body.consent_type, "policy_version": body.policy_version},
    )
    return service.child_consents(db, access, student_user_id)


@tenant_router.get("/consents", response_model=list[ConsentRecordOut])
def consent_history(
    student_user_id: uuid.UUID | None = Query(default=None),
    access: TenantAccess = Depends(CONSENTS_READ),
    db: Session = Depends(get_db, scope="function"),
) -> list[ConsentRecordOut]:
    return service.consent_history(db, access, student_user_id)


@tenant_router.get("/support-grants", response_model=list[SupportGrantOut])
def list_support_grants(
    access: TenantAccess = Depends(SUPPORT_GRANT), db: Session = Depends(get_db, scope="function")
) -> list[SupportGrantOut]:
    return service.list_support_grants(db, access)


@tenant_router.post("/support-grants", response_model=SupportGrantOut, status_code=201)
def create_support_grant(
    body: SupportGrantCreate,
    access: TenantAccess = Depends(SUPPORT_GRANT),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> SupportGrantOut:
    grant = service.create_support_grant(db, settings, access, body)
    audit.record(
        db,
        "support.grant_created",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="support_grant",
        target_id=grant.id,
        details={"support_user_id": str(grant.support_user_id), "hours": body.duration_hours},
    )
    return grant


@tenant_router.post("/support-grants/{grant_id}/revoke", response_model=SupportGrantOut)
def revoke_support_grant(
    grant_id: uuid.UUID,
    access: TenantAccess = Depends(SUPPORT_GRANT),
    db: Session = Depends(get_db, scope="function"),
) -> SupportGrantOut:
    grant = service.revoke_support_grant(db, access, grant_id)
    audit.record(
        db,
        "support.grant_revoked",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="support_grant",
        target_id=grant_id,
    )
    return grant
