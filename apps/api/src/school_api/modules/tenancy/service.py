import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import Select, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.core.security import hash_password
from school_api.db.context import set_tenant
from school_api.modules.identity.models import User
from school_api.modules.identity.service import find_user_by_email, normalize_email
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import (
    CONSENT_TYPES,
    REGION_PARENT_KIND,
    REGION_SCOPED_ROLES,
    SCHOOL_SCOPED_ROLES,
    TENANT_WIDE_ROLES,
    ConsentRecord,
    GuardianStudentRelation,
    Membership,
    Organization,
    Region,
    School,
    SupportAccessGrant,
    Tenant,
)
from school_api.modules.tenancy.schemas import (
    ChildConsentsOut,
    ChildOut,
    ConsentDecisionIn,
    ConsentRecordOut,
    ConsentStateOut,
    GuardianRelationCreate,
    GuardianRelationOut,
    GuardianRelationVerify,
    MemberCreate,
    MemberOut,
    RegionCreate,
    SchoolCreate,
    SupportGrantCreate,
    SupportGrantOut,
    TenantBootstrapRequest,
)


def _conflict(field: str, message: str) -> AppError:
    return AppError(409, "conflict", message, {"field": field})


# --- Platform: tenant lifecycle -------------------------------------------------------------


def bootstrap_tenant(db: Session, req: TenantBootstrapRequest) -> tuple[Tenant, User, bool]:
    if db.scalar(select(Tenant.id).where(Tenant.slug == req.tenant_slug)) is not None:
        raise _conflict("tenant_slug", "A tenant with this slug already exists")
    owner = find_user_by_email(db, req.owner_email)
    created = owner is None
    if owner is not None and not owner.is_active:
        # The account could not sign in, so the tenant would start without a usable owner.
        # Reactivating an account is a separate, explicit action.
        raise AppError(
            409,
            "conflict",
            "This owner account is deactivated; reactivate it first or use another email",
            {"field": "owner_email"},
        )
    if owner is None:
        if req.owner_initial_password is None:
            raise AppError(
                422,
                "validation_error",
                "owner_initial_password is required for a new user",
                [{"loc": ["body", "owner_initial_password"], "type": "missing"}],
            )
        owner = User(
            email=normalize_email(req.owner_email),
            display_name=req.owner_display_name,
            password_hash=hash_password(req.owner_initial_password),
        )
        db.add(owner)
    try:
        org = Organization(name=req.organization_name)
        db.add(org)
        db.flush()
        tenant = Tenant(organization_id=org.id, name=req.tenant_name, slug=req.tenant_slug)
        db.add(tenant)
        db.flush()
        set_tenant(db, tenant.id)  # RLS: the owner membership is written inside the new tenant
        db.add(Membership(tenant_id=tenant.id, user_id=owner.id, role="organization_owner"))
        db.flush()
    except IntegrityError as err:
        # A concurrent request created the same slug, or an account with the owner's email,
        # after our checks: name the field that actually collided.
        db.rollback()
        constraint = getattr(getattr(err.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_users_email":
            raise _conflict("owner_email", "An account with this email was just created") from None
        raise _conflict("tenant_slug", "A tenant with this slug already exists") from None
    return tenant, owner, created


def list_tenants(db: Session, limit: int, offset: int) -> tuple[list[Tenant], int]:
    total = db.scalar(select(func.count()).select_from(Tenant)) or 0
    items = db.scalars(
        select(Tenant).order_by(Tenant.created_at.desc(), Tenant.id).limit(limit).offset(offset)
    ).all()
    return list(items), total


# --- Schools --------------------------------------------------------------------------------


def list_schools(db: Session, access: TenantAccess) -> list[School]:
    stmt = select(School).where(School.tenant_id == access.tenant.id).order_by(School.name)
    scope = access.scope_for(Permission.TENANT_READ)  # school-scoped roles see their schools
    if scope is not None:
        stmt = stmt.where(School.id.in_(scope))
    return list(db.scalars(stmt).all())


def create_school(db: Session, access: TenantAccess, body: SchoolCreate) -> School:
    from school_api.modules.billing import entitlements

    entitlements.check(db, access.tenant.id, "schools")
    if body.region_id is not None:
        get_region(db, access.tenant.id, body.region_id)
    school = School(
        tenant_id=access.tenant.id,
        name=body.name,
        code=body.code,
        timezone=body.timezone,
        region_id=body.region_id,
    )
    db.add(school)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict("code", "A school with this code already exists") from None
    return school


def get_school(db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID) -> School:
    school = db.scalar(select(School).where(School.tenant_id == tenant_id, School.id == school_id))
    if school is None:
        raise not_found("school")
    return school


def set_school_region(
    db: Session, access: TenantAccess, school_id: uuid.UUID, region_id: uuid.UUID | None
) -> tuple[School, uuid.UUID | None]:
    school = get_school(db, access.tenant.id, school_id)
    if region_id is not None:
        get_region(db, access.tenant.id, region_id)
    previous = school.region_id
    school.region_id = region_id
    db.flush()
    return school, previous


# --- Regions --------------------------------------------------------------------------------


def get_region(db: Session, tenant_id: uuid.UUID, region_id: uuid.UUID) -> Region:
    region = db.scalar(select(Region).where(Region.tenant_id == tenant_id, Region.id == region_id))
    if region is None:
        raise not_found("region")
    return region


def list_regions(db: Session, access: TenantAccess) -> list[Region]:
    return list(
        db.scalars(
            select(Region)
            .where(Region.tenant_id == access.tenant.id)
            .order_by(Region.kind, Region.name)
        ).all()
    )


def create_region(db: Session, access: TenantAccess, body: RegionCreate) -> Region:
    expected_parent_kind = REGION_PARENT_KIND[body.kind]
    if expected_parent_kind is None and body.parent_id is not None:
        raise AppError(422, "validation_error", f"A {body.kind} cannot have a parent")
    if expected_parent_kind is not None:
        if body.parent_id is None:
            raise AppError(
                422, "validation_error", f"A {body.kind} needs a {expected_parent_kind} parent"
            )
        parent = get_region(db, access.tenant.id, body.parent_id)
        if parent.kind != expected_parent_kind:
            raise AppError(
                422,
                "validation_error",
                f"The parent of a {body.kind} must be a {expected_parent_kind}",
            )
    region = Region(
        tenant_id=access.tenant.id,
        parent_id=body.parent_id,
        kind=body.kind,
        name=body.name,
        code=body.code,
    )
    db.add(region)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict("code", "A region with this code already exists") from None
    return region


# --- Members --------------------------------------------------------------------------------


def _member_out(m: Membership, u: User) -> MemberOut:
    return MemberOut(
        membership_id=m.id,
        user_id=u.id,
        email=u.email,
        display_name=u.display_name,
        role=m.role,
        school_id=m.school_id,
        region_id=m.region_id,
        status=m.status,
    )


def _scoped(
    stmt: Select[Membership, User], scope: frozenset[uuid.UUID] | None
) -> Select[Membership, User]:
    return stmt if scope is None else stmt.where(Membership.school_id.in_(scope))


def list_members(
    db: Session,
    access: TenantAccess,
    limit: int,
    offset: int,
    role: str | None = None,
    school_id: uuid.UUID | None = None,
    q: str | None = None,
) -> tuple[list[MemberOut], int]:
    scope = access.scope_for(Permission.TENANT_MEMBERS_READ)
    base = (
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == access.tenant.id)
    )
    base = _scoped(base, scope)
    if role is not None:
        base = base.where(Membership.role == role)
    if school_id is not None:
        base = base.where(Membership.school_id == school_id)
    if q:
        # Literal substring match on name or email; LIKE wildcards in the input are escaped.
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        base = base.where(
            User.display_name.ilike(pattern, escape="\\") | User.email.ilike(pattern, escape="\\")
        )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(base.order_by(User.email, Membership.role).limit(limit).offset(offset)).all()
    return [_member_out(m, u) for m, u in rows], total


def _validate_role_scope(
    db: Session,
    access: TenantAccess,
    role: str,
    school_id: uuid.UUID | None,
    region_id: uuid.UUID | None = None,
) -> None:
    if role in REGION_SCOPED_ROLES:
        if region_id is None or school_id is not None:
            raise AppError(422, "validation_error", f"Role {role} needs a region_id and no school")
        get_region(db, access.tenant.id, region_id)  # 404 if not a region of this tenant
    elif region_id is not None:
        raise AppError(422, "validation_error", f"Role {role} cannot be limited to a region")
    if role in SCHOOL_SCOPED_ROLES and school_id is None:
        raise AppError(422, "validation_error", f"Role {role} needs a school_id")
    if role in TENANT_WIDE_ROLES and school_id is not None:
        raise AppError(422, "validation_error", f"Role {role} cannot be limited to a school")
    if school_id is not None:
        get_school(db, access.tenant.id, school_id)  # 404 if not a school of this tenant
    if not access.can_grant(role, school_id):
        raise forbidden()


def add_member(db: Session, access: TenantAccess, body: MemberCreate) -> tuple[MemberOut, bool]:
    _validate_role_scope(db, access, body.role, body.school_id, body.region_id)
    user = find_user_by_email(db, body.email)
    created = user is None
    if user is not None and not user.is_active:
        # The account cannot sign in; a role on it would be reported as granted but unusable.
        # Reactivating a global account is a separate, platform-level action.
        raise _conflict("email", "This account is deactivated")
    if user is None:
        if body.initial_password is None:
            raise AppError(
                422,
                "validation_error",
                "initial_password is required for a new user",
                [{"loc": ["body", "initial_password"], "type": "missing"}],
            )
        new_user = User(
            email=normalize_email(body.email),
            display_name=body.display_name,
            password_hash=hash_password(body.initial_password),
        )
        try:
            # A savepoint: losing the race for this email must not drop the tenant context.
            with db.begin_nested():
                db.add(new_user)
                db.flush()
            user = new_user
        except IntegrityError:
            # Another request created the account a moment ago: use it like any existing one.
            user = find_user_by_email(db, body.email)
            if user is None:  # pragma: no cover - the unique violation proves it exists
                raise
            created = False
            if not user.is_active:
                raise _conflict("email", "This account is deactivated") from None
    if body.role in ("student", "teacher"):
        from school_api.modules.billing import entitlements

        key = "students" if body.role == "student" else "teachers"
        holds = db.scalar(
            select(Membership.id).where(
                Membership.tenant_id == access.tenant.id,
                Membership.user_id == user.id,
                Membership.role == body.role,
                Membership.status == "active",
            )
        )
        if holds is None:  # a second school for the same person is not a second seat
            entitlements.check(db, access.tenant.id, key)
    membership = Membership(
        tenant_id=access.tenant.id,
        user_id=user.id,
        role=body.role,
        school_id=body.school_id,
        region_id=body.region_id,
    )
    db.add(membership)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict("role", "This person already has this role here") from None
    return _member_out(membership, user), created


# Namespace for pg_advisory_xact_lock(ns, key) over member status changes in a tenant.
_MEMBER_STATUS_LOCK_NS = 0x5C40


def set_member_status(
    db: Session, access: TenantAccess, membership_id: uuid.UUID, status: str
) -> MemberOut:
    # Status changes in one tenant run one at a time, so two owners suspending each other at
    # once cannot both pass the "another active owner remains" check below.
    db.execute(
        text("SELECT pg_advisory_xact_lock(:ns, hashtext(:tenant))"),
        {"ns": _MEMBER_STATUS_LOCK_NS, "tenant": str(access.tenant.id)},
    )
    row = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.id == membership_id, Membership.tenant_id == access.tenant.id)
        .with_for_update(of=Membership)
    ).first()
    if row is None:
        raise not_found("membership")
    membership, user = row
    if membership.user_id == access.principal.user.id:
        raise AppError(403, "forbidden", "You cannot change your own membership")
    scope = access.scope_for(Permission.TENANT_MEMBERS_MANAGE)
    if scope is not None and membership.school_id not in scope:
        raise not_found("membership")
    if not access.can_grant(membership.role, membership.school_id):
        raise forbidden()
    if (
        membership.role == "organization_owner"
        and membership.status == "active"
        and (status != "active")
    ):
        other_owners = db.scalar(
            select(func.count()).where(
                Membership.tenant_id == access.tenant.id,
                Membership.role == "organization_owner",
                Membership.status == "active",
                Membership.id != membership.id,
            )
        )
        if not other_owners:
            raise AppError(409, "conflict", "A tenant must keep at least one active owner")
    if (
        status == "active"
        and membership.status != "active"
        and membership.role
        in (
            "student",
            "teacher",
        )
    ):
        from school_api.modules.billing import entitlements

        others = db.scalar(
            select(Membership.id).where(
                Membership.tenant_id == access.tenant.id,
                Membership.user_id == membership.user_id,
                Membership.role == membership.role,
                Membership.status == "active",
            )
        )
        if others is None:  # reactivating gives the seat back
            key = "students" if membership.role == "student" else "teachers"
            entitlements.check(db, access.tenant.id, key)
    membership.status = status
    return _member_out(membership, user)


# --- Guardians ------------------------------------------------------------------------------


def _active_roles(db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership).where(
                Membership.tenant_id == tenant_id,
                Membership.user_id == user_id,
                Membership.status == "active",
            )
        ).all()
    )


def create_guardian_relation(
    db: Session, access: TenantAccess, body: GuardianRelationCreate
) -> GuardianStudentRelation:
    tid = access.tenant.id
    student_roles = [m for m in _active_roles(db, tid, body.student_user_id) if m.role == "student"]
    guardian_roles = [
        m for m in _active_roles(db, tid, body.guardian_user_id) if m.role == "parent_guardian"
    ]
    if not student_roles:
        raise AppError(422, "validation_error", "student_user_id is not a student of this tenant")
    if not guardian_roles:
        raise AppError(
            422, "validation_error", "guardian_user_id is not a parent/guardian of this tenant"
        )
    scope = access.scope_for(Permission.TENANT_GUARDIANS_MANAGE)
    if scope is not None and not any(m.school_id in scope for m in student_roles):
        raise forbidden()
    relation = GuardianStudentRelation(
        tenant_id=tid,
        guardian_user_id=body.guardian_user_id,
        student_user_id=body.student_user_id,
        relationship=body.relationship,
        created_by_user_id=access.principal.user.id,
    )
    db.add(relation)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _conflict("student_user_id", "This relation already exists") from None
    return relation


def list_guardian_relations(db: Session, access: TenantAccess) -> list[GuardianRelationOut]:
    guardian = User.__table__.alias("guardian")
    student = User.__table__.alias("student")
    rows = db.execute(
        select(GuardianStudentRelation, guardian.c.display_name, student.c.display_name)
        .join(guardian, guardian.c.id == GuardianStudentRelation.guardian_user_id)
        .join(student, student.c.id == GuardianStudentRelation.student_user_id)
        .where(GuardianStudentRelation.tenant_id == access.tenant.id)
        .order_by(student.c.display_name)
    ).all()
    scope = access.scope_for(Permission.TENANT_GUARDIANS_MANAGE)
    allowed_students: set[uuid.UUID] | None = None
    if scope is not None:
        allowed_students = set(
            db.scalars(
                select(Membership.user_id).where(
                    Membership.tenant_id == access.tenant.id,
                    Membership.role == "student",
                    Membership.school_id.in_(scope),
                )
            ).all()
        )
    return [
        GuardianRelationOut(
            id=r.id,
            guardian_user_id=r.guardian_user_id,
            guardian_name=g_name,
            student_user_id=r.student_user_id,
            student_name=s_name,
            relationship=r.relationship,
            status=r.status,
            created_at=r.created_at,
            verified_at=r.verified_at,
            verification_method=r.verification_method,
        )
        for r, g_name, s_name in rows
        if allowed_students is None or r.student_user_id in allowed_students
    ]


def _students_in_scope(
    db: Session, access: TenantAccess, permission: Permission
) -> set[uuid.UUID] | None:
    """Students whose school is in the caller's scope for a permission; None = whole tenant."""
    scope = access.scope_for(permission)
    if scope is None:
        return None
    return set(
        db.scalars(
            select(Membership.user_id).where(
                Membership.tenant_id == access.tenant.id,
                Membership.role == "student",
                Membership.school_id.in_(scope),
            )
        ).all()
    )


def _locked_relation(
    db: Session, access: TenantAccess, relation_id: uuid.UUID
) -> GuardianStudentRelation:
    """The relation, row-locked so verify and revoke cannot interleave, if in the caller's scope."""
    relation = db.scalar(
        select(GuardianStudentRelation)
        .where(
            GuardianStudentRelation.id == relation_id,
            GuardianStudentRelation.tenant_id == access.tenant.id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    allowed = _students_in_scope(db, access, Permission.TENANT_GUARDIANS_MANAGE)
    if relation is None or (allowed is not None and relation.student_user_id not in allowed):
        raise not_found("relation")
    return relation


def verify_guardian_relation(
    db: Session, access: TenantAccess, relation_id: uuid.UUID, body: GuardianRelationVerify
) -> GuardianStudentRelation:
    relation = _locked_relation(db, access, relation_id)
    if relation.status != "pending":
        raise AppError(
            409, "conflict", "Only a pending relation can be verified", {"field": "status"}
        )
    relation.status = "active"
    relation.verified_at = datetime.now(UTC)
    relation.verified_by_user_id = access.principal.user.id
    relation.verification_method = body.method
    relation.verification_note = body.note
    return relation


def revoke_guardian_relation(
    db: Session, access: TenantAccess, relation_id: uuid.UUID
) -> GuardianStudentRelation:
    relation = _locked_relation(db, access, relation_id)
    if relation.status != "revoked":
        relation.status = "revoked"
        relation.revoked_at = datetime.now(UTC)
    return relation


def my_children(db: Session, access: TenantAccess) -> list[ChildOut]:
    """Relationship-based: only students linked to the caller by an active relation."""
    rows = db.execute(
        select(GuardianStudentRelation, User)
        .join(User, User.id == GuardianStudentRelation.student_user_id)
        .where(
            GuardianStudentRelation.tenant_id == access.tenant.id,
            GuardianStudentRelation.guardian_user_id == access.principal.user.id,
            GuardianStudentRelation.status == "active",
        )
        .order_by(User.display_name)
    ).all()
    # A guardian membership tied to one school only shows children in that school.
    scope = access.scope_for(Permission.GUARDIAN_CHILDREN_READ)
    children = []
    for rel, student in rows:
        schools = [
            m.school_id
            for m in _active_roles(db, access.tenant.id, student.id)
            if m.role == "student"
            and m.school_id is not None
            and (scope is None or m.school_id in scope)
        ]
        if schools:  # a child who is no longer an active student is not shown
            children.append(
                ChildOut(
                    student_user_id=student.id,
                    display_name=student.display_name,
                    relationship=rel.relationship,
                    school_ids=schools,
                )
            )
    return children


# --- Consent records (D-17, D-26) ---------------------------------------------------------

# Bumped whenever the consent text shown to guardians (apps/web consent page) changes.
CONSENT_POLICY_VERSION = "2026-12-1"


def _active_relation_for(
    db: Session, access: TenantAccess, student_user_id: uuid.UUID
) -> GuardianStudentRelation:
    """The caller's active relation to the child, within their guardian scope, or 404."""
    child = next((c for c in my_children(db, access) if c.student_user_id == student_user_id), None)
    relation = db.scalar(
        select(GuardianStudentRelation).where(
            GuardianStudentRelation.tenant_id == access.tenant.id,
            GuardianStudentRelation.guardian_user_id == access.principal.user.id,
            GuardianStudentRelation.student_user_id == student_user_id,
            GuardianStudentRelation.status == "active",
        )
    )
    if child is None or relation is None:
        raise not_found("child")
    return relation


def _latest_decisions(
    db: Session, tenant_id: uuid.UUID, student_user_id: uuid.UUID
) -> dict[str, ConsentRecord]:
    """Latest decision per consent type, counting only guardians whose relation is active."""
    rows = db.scalars(
        select(ConsentRecord)
        .join(GuardianStudentRelation, GuardianStudentRelation.id == ConsentRecord.relation_id)
        .where(
            ConsentRecord.tenant_id == tenant_id,
            ConsentRecord.student_user_id == student_user_id,
            GuardianStudentRelation.status == "active",
        )
        .order_by(ConsentRecord.created_at.desc())
    ).all()
    latest: dict[str, ConsentRecord] = {}
    for record in rows:
        latest.setdefault(record.consent_type, record)
    return latest


def has_consent(
    db: Session, tenant_id: uuid.UUID, student_user_id: uuid.UUID, consent_type: str
) -> bool:
    """For features that need consent: True only if the latest valid decision is a grant."""
    record = _latest_decisions(db, tenant_id, student_user_id).get(consent_type)
    return record is not None and record.decision == "granted"


def child_consents(
    db: Session, access: TenantAccess, student_user_id: uuid.UUID
) -> ChildConsentsOut:
    _active_relation_for(db, access, student_user_id)
    latest = _latest_decisions(db, access.tenant.id, student_user_id)
    me = access.principal.user.id
    return ChildConsentsOut(
        student_user_id=student_user_id,
        policy_version=CONSENT_POLICY_VERSION,
        consents=[
            ConsentStateOut(
                consent_type=t,
                state=latest[t].decision if t in latest else "none",
                decided_at=latest[t].created_at if t in latest else None,
                decided_by_me=t in latest and latest[t].guardian_user_id == me,
            )
            for t in CONSENT_TYPES
        ],
    )


def record_consent(
    db: Session, access: TenantAccess, student_user_id: uuid.UUID, body: ConsentDecisionIn
) -> ConsentRecord:
    relation = _active_relation_for(db, access, student_user_id)
    if body.policy_version != CONSENT_POLICY_VERSION:
        raise AppError(
            409,
            "policy_outdated",
            "The consent text has changed; reload and review it again",
            {"field": "policy_version", "current": CONSENT_POLICY_VERSION},
        )
    record = ConsentRecord(
        tenant_id=access.tenant.id,
        student_user_id=student_user_id,
        guardian_user_id=access.principal.user.id,
        relation_id=relation.id,
        consent_type=body.consent_type,
        decision=body.decision,
        policy_version=body.policy_version,
    )
    db.add(record)
    db.flush()
    return record


def consent_history(
    db: Session, access: TenantAccess, student_user_id: uuid.UUID | None
) -> list[ConsentRecordOut]:
    """Staff view: every decision for students in the caller's scope, newest first."""
    guardian = User.__table__.alias("guardian")
    student = User.__table__.alias("student")
    query = (
        select(ConsentRecord, guardian.c.display_name, student.c.display_name)
        .join(guardian, guardian.c.id == ConsentRecord.guardian_user_id)
        .join(student, student.c.id == ConsentRecord.student_user_id)
        .where(ConsentRecord.tenant_id == access.tenant.id)
        .order_by(ConsentRecord.created_at.desc())
        .limit(500)
    )
    if student_user_id is not None:
        query = query.where(ConsentRecord.student_user_id == student_user_id)
    allowed = _students_in_scope(db, access, Permission.TENANT_CONSENTS_READ)
    if allowed is not None:
        query = query.where(ConsentRecord.student_user_id.in_(allowed))
    return [
        ConsentRecordOut(
            id=r.id,
            student_user_id=r.student_user_id,
            student_name=s_name,
            guardian_user_id=r.guardian_user_id,
            guardian_name=g_name,
            consent_type=r.consent_type,
            decision=r.decision,
            policy_version=r.policy_version,
            created_at=r.created_at,
        )
        for r, g_name, s_name in db.execute(query).all()
    ]


# --- Support access -------------------------------------------------------------------------


def _grant_out(g: SupportAccessGrant, email: str) -> SupportGrantOut:
    now = datetime.now(UTC)
    return SupportGrantOut(
        id=g.id,
        support_user_id=g.support_user_id,
        support_user_email=email,
        reason=g.reason,
        created_at=g.created_at,
        expires_at=g.expires_at,
        revoked_at=g.revoked_at,
        active=g.revoked_at is None and g.expires_at > now,
    )


def create_support_grant(
    db: Session, settings: Settings, access: TenantAccess, body: SupportGrantCreate
) -> SupportGrantOut:
    if body.duration_hours > settings.support_grant_max_hours:
        raise AppError(
            422,
            "validation_error",
            f"duration_hours must be at most {settings.support_grant_max_hours}",
        )
    agent = find_user_by_email(db, body.support_user_email)
    if agent is None or agent.platform_role != "support_agent" or not agent.is_active:
        raise AppError(422, "validation_error", "This person is not an active support agent")
    now = datetime.now(UTC)
    grant = SupportAccessGrant(
        tenant_id=access.tenant.id,
        support_user_id=agent.id,
        granted_by_user_id=access.principal.user.id,
        reason=body.reason,
        created_at=now,
        expires_at=now + timedelta(hours=body.duration_hours),
    )
    db.add(grant)
    db.flush()
    return _grant_out(grant, agent.email)


def list_support_grants(db: Session, access: TenantAccess) -> list[SupportGrantOut]:
    rows = db.execute(
        select(SupportAccessGrant, User.email)
        .join(User, User.id == SupportAccessGrant.support_user_id)
        .where(SupportAccessGrant.tenant_id == access.tenant.id)
        .order_by(SupportAccessGrant.created_at.desc())
    ).all()
    return [_grant_out(g, email) for g, email in rows]


def revoke_support_grant(db: Session, access: TenantAccess, grant_id: uuid.UUID) -> SupportGrantOut:
    row = db.execute(
        select(SupportAccessGrant, User.email)
        .join(User, User.id == SupportAccessGrant.support_user_id)
        .where(SupportAccessGrant.id == grant_id, SupportAccessGrant.tenant_id == access.tenant.id)
    ).first()
    if row is None:
        raise not_found("grant")
    grant, email = row
    if grant.revoked_at is None:
        grant.revoked_at = datetime.now(UTC)
    return _grant_out(grant, email)
