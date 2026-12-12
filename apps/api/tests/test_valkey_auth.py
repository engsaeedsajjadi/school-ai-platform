"""SEC-14: production refuses a Valkey connection without a password, and the API logs in."""

import base64

import pytest

from school_api.core.config import Settings

PROD = {
    "environment": "production",
    "cookie_secure": True,
    "mfa_required_for_admins": True,
    "smtp_host": None,
    "jwt_secret": "x" * 64,
    "data_encryption_key": base64.b64encode(b"k" * 32).decode(),  # any 32-byte key
}


@pytest.mark.parametrize(
    "url",
    ["redis://valkey:6379/0", "redis://user@valkey:6379/0", "redis://:@valkey:6379/0"],
)
def test_production_refuses_valkey_without_password(url: str) -> None:
    with pytest.raises(ValueError, match="SCHOOL_REDIS_URL must carry a password"):
        Settings(**PROD, redis_url=url)  # type: ignore[arg-type]


def test_production_accepts_valkey_with_password() -> None:
    url = "redis://:" + "a1" * 16 + "@valkey:6379/0"
    assert Settings(**PROD, redis_url=url).redis_url == url  # type: ignore[arg-type]


@pytest.mark.parametrize("environment", ["development", "test"])
def test_local_environments_may_use_valkey_without_password(environment: str) -> None:
    settings = Settings(environment=environment, redis_url="redis://localhost:6379/15")
    assert settings.environment == environment
