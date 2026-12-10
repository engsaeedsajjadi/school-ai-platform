"""Authentication dependency: bearer access token + live server-side session check."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from school_api.core.authz import Permission, platform_permissions
from school_api.core.config import Settings, get_settings
from school_api.core.errors import forbidden, unauthorized
from school_api.core.security import decode_access_token
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import AuthSession, User

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user: User
    session_id: uuid.UUID

    @property
    def platform_permissions(self) -> frozenset[Permission]:
        return platform_permissions(self.user.platform_role)


def get_principal(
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
    return Principal(user=user, session_id=session.id)


def require_platform_permission(permission: Permission):  # type: ignore[no-untyped-def]
    def _dep(
        principal: Principal = Depends(get_principal),
        db: Session = Depends(get_db, scope="function"),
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
        return principal

    return _dep
