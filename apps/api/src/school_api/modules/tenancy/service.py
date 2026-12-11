import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.core.errors import AppError
from school_api.core.security import hash_password
from school_api.modules.identity.models import User
from school_api.modules.identity.service import find_user_by_email, normalize_email
from school_api.modules.tenancy.models import Membership, Organization, Tenant
from school_api.modules.tenancy.schemas import MemberOut, TenantBootstrapRequest


def bootstrap_tenant(db: Session, req: TenantBootstrapRequest) -> tuple[Tenant, User, bool]:
    if db.scalar(select(Tenant.id).where(Tenant.slug == req.tenant_slug)) is not None:
        raise AppError(
            409, "conflict", "A tenant with this slug already exists", {"field": "tenant_slug"}
        )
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
        db.add(Membership(tenant_id=tenant.id, user_id=owner.id, role="organization_owner"))
        db.flush()
    except IntegrityError as err:
        # A concurrent request created the same slug, or an account with the owner's email,
        # after our checks: name the field that actually collided.
        db.rollback()
        constraint = getattr(getattr(err.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_users_email":
            raise AppError(
                409,
                "conflict",
                "An account with this email was just created",
                {"field": "owner_email"},
            ) from None
        raise AppError(
            409, "conflict", "A tenant with this slug already exists", {"field": "tenant_slug"}
        ) from None
    return tenant, owner, created


def list_tenants(db: Session, limit: int, offset: int) -> tuple[list[Tenant], int]:
    total = db.scalar(select(func.count()).select_from(Tenant)) or 0
    items = db.scalars(
        select(Tenant).order_by(Tenant.created_at.desc(), Tenant.id).limit(limit).offset(offset)
    ).all()
    return list(items), total


def roles_in_tenant(db: Session, user_id: uuid.UUID, tenant_id: uuid.UUID) -> list[str]:
    """Active roles of the user in an active tenant. Empty list = no access at all."""
    return list(
        db.scalars(
            select(Membership.role)
            .join(Tenant, Tenant.id == Membership.tenant_id)
            .where(
                Membership.tenant_id == tenant_id,
                Membership.user_id == user_id,
                Membership.status == "active",
                Tenant.status == "active",
            )
        ).all()
    )


def list_members(
    db: Session, tenant_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[MemberOut], int]:
    # tenant_id is always applied here: the caller's scope comes from TenantAccess.
    base = (
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == tenant_id)
    )
    total = (
        db.scalar(
            select(func.count()).select_from(Membership).where(Membership.tenant_id == tenant_id)
        )
        or 0
    )
    rows = db.execute(base.order_by(User.email, Membership.role).limit(limit).offset(offset)).all()
    return [
        MemberOut(
            user_id=u.id, email=u.email, display_name=u.display_name, role=m.role, status=m.status
        )
        for m, u in rows
    ], total
