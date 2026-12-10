import uuid

from school_api.core.authz import Permission, platform_permissions, tenant_permissions
from school_api.core.config import get_settings
from school_api.core.security import (
    decode_access_token,
    hash_password,
    issue_access_token,
    verify_password,
)


def test_argon2id_hash_and_verify() -> None:
    h = hash_password("a-very-long-password")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "a-very-long-password")
    assert not verify_password(h, "wrong")
    assert not verify_password(None, "anything")
    assert not verify_password("not-a-hash", "anything")


def test_access_token_roundtrip_and_audience() -> None:
    s = get_settings()
    uid, sid = uuid.uuid4(), uuid.uuid4()
    claims = decode_access_token(s, issue_access_token(s, uid, sid))
    assert claims is not None and claims.user_id == uid and claims.session_id == sid
    other = s.model_copy(update={"jwt_audience": "another-service"})
    assert decode_access_token(other, issue_access_token(s, uid, sid)) is None


def test_unknown_roles_grant_nothing() -> None:
    assert platform_permissions("hacker") == frozenset()
    assert platform_permissions(None) == frozenset()
    assert tenant_permissions(["platform_super_admin", "root"]) == frozenset()
    assert Permission.TENANT_MEMBERS_READ not in tenant_permissions(["teacher", "student"])
