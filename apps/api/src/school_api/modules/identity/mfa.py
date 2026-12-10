"""TOTP enrolment and verification. Secrets are encrypted at rest; codes are single-use."""

import logging
import uuid
from datetime import UTC, datetime

from redis import Redis
from redis.exceptions import RedisError

from school_api.core import crypto, totp
from school_api.core.config import Settings
from school_api.core.errors import AppError
from school_api.modules.identity.models import User

logger = logging.getLogger(__name__)
ISSUER = "School AI Platform"


def _aad(user: User) -> str:
    # Binds the ciphertext to its row: a secret copied onto another user will not decrypt.
    return f"user:{user.id}:totp"


def start_enrolment(settings: Settings, user: User) -> tuple[str, str]:
    if user.mfa_enabled_at is not None:
        raise AppError(409, "conflict", "MFA is already enabled")
    secret = totp.new_secret()
    user.mfa_totp_secret_enc = crypto.encrypt(settings, secret, _aad(user))
    user.mfa_last_timestep = None
    return secret, totp.provisioning_uri(secret, user.email, ISSUER)


def check_code(settings: Settings, user: User, code: str) -> bool:
    if user.mfa_totp_secret_enc is None:
        return False
    secret = crypto.decrypt(settings, user.mfa_totp_secret_enc, _aad(user))
    step = totp.verify(secret, code, last_step=user.mfa_last_timestep)
    if step is None:
        return False
    user.mfa_last_timestep = step
    return True


def finish_enrolment(settings: Settings, user: User, code: str) -> None:
    if user.mfa_enabled_at is not None:
        raise AppError(409, "conflict", "MFA is already enabled")
    if user.mfa_totp_secret_enc is None:
        raise AppError(409, "conflict", "Start enrolment first")
    if not check_code(settings, user, code):
        raise AppError(422, "invalid_code", "The code is not valid")
    user.mfa_enabled_at = datetime.now(UTC)


def disable(settings: Settings, user: User, code: str) -> None:
    if user.mfa_enabled_at is None:
        raise AppError(409, "conflict", "MFA is not enabled")
    if not check_code(settings, user, code):
        raise AppError(422, "invalid_code", "The code is not valid")
    user.mfa_enabled_at = None
    user.mfa_totp_secret_enc = None
    user.mfa_last_timestep = None


class MfaAttemptLimiter:
    """Same atomic reserve-then-check pattern as login; fails closed."""

    def __init__(self, redis: Redis, settings: Settings) -> None:
        self.redis = redis
        self.settings = settings

    def reserve(self, user_id: uuid.UUID) -> None:
        key = f"rl:mfa:{user_id}"
        try:
            pipe = self.redis.pipeline(transaction=True)
            pipe.incr(key)
            pipe.expire(key, self.settings.login_failure_window_seconds, nx=True)
            pipe.ttl(key)
            count, _, ttl = pipe.execute()
        except RedisError:
            logger.error("mfa_limiter_unavailable")
            raise AppError(503, "service_unavailable", "Login is temporarily unavailable") from None
        if int(count) > self.settings.mfa_max_failures:
            raise AppError(
                429,
                "too_many_attempts",
                "Too many failed codes. Try again later.",
                headers={"Retry-After": str(max(int(ttl), 1))},
            )

    def succeeded(self, user_id: uuid.UUID) -> None:
        try:
            self.redis.delete(f"rl:mfa:{user_id}")
        except RedisError:
            logger.warning("mfa_limiter_release_failed")
