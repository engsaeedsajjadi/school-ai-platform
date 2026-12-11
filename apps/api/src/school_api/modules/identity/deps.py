"""Authentication dependency: bearer access token + live server-side session check."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from school_api.core.authz import ADMIN_PERMISSIONS, Permission, platform_permissions
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, forbidden, unauthorized
from school_api.core.security import decode_access_token
from school_api.db.context import set_user
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import AuthSession, User

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user: User
    session_id: uuid.UUID
    amr: str = "pwd"

    @property
    def mfa_verified(self) -> bool:
        return "totp" in self.amr.split("+")

    @property
    def platform_permissions(self) -> frozenset[Permission]:
        return platform_permissions(self.user.platform_role)


def get_principal_allowing_password_change(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise unauthorized()
    claims = decode_access_token(settings, creds.credentials)
    if claims is None:
        raise unauthorized("Invalid or expired access token")
    session = db.get(AuthSession, claims.session_id)
    if (
        session is None
        or session.user_id != claims.user_id
        or session.revoked_at is not None
        or session.expires_at <= datetime.now(UTC)
    ):
        raise unauthorized("Session is no longer valid")
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise unauthorized("Session is no longer valid")
    set_user(db, user.id)  # RLS: rows about this user are visible in this transaction
    return Principal(user=user, session_id=session.id, amr=session.amr)


def get_principal(
    principal: Principal = Depends(get_principal_allowing_password_change),
) -> Principal:
    """Every endpoint except /auth/me, /auth/logout and /auth/password: a temporary
    password (bulk import) has to be replaced before the account can do anything else."""
    if principal.user.must_change_password:
        raise AppError(403, "password_change_required", "Change your temporary password first")
    return principal


def require_platform_permission(permission: Permission):  # type: ignore[no-untyped-def]
    def _dep(
        principal: Principal = Depends(get_principal),
        db: Session = Depends(get_db, scope="function"),
        settings: Settings = Depends(get_settings),
    ) -> Principal:
        if permission not in principal.platform_permissions:
            # A refused privileged attempt belongs on the audit trail (threat model R1).
            audit.record(
                db,
                "authz.denied",
                "denied",
                actor_user_id=principal.user.id,
                details={"permission": permission.value},
            )
            db.commit()
            raise forbidden()
        if (
            settings.mfa_required_for_admins
            and permission in ADMIN_PERMISSIONS
            and not principal.mfa_verified
        ):
            audit.record(
                db,
                "authz.denied",
                "denied",
                actor_user_id=principal.user.id,
                details={"permission": permission.value, "reason": "mfa_required"},
            )
            db.commit()
            raise AppError(403, "mfa_required", "Multi-factor authentication is required")
        return principal

    return _dep
