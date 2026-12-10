"""Redis-backed brute-force protection for login. Fails closed if Redis is unavailable."""

import hashlib
import logging

from redis import Redis
from redis.exceptions import RedisError

from school_api.core.config import Settings
from school_api.core.errors import AppError

logger = logging.getLogger(__name__)


def _keys(email: str, ip: str) -> tuple[str, str]:
    digest = hashlib.sha256(email.encode()).hexdigest()  # no raw email in Redis
    return f"rl:login:acct:{digest}", f"rl:login:ip:{ip}"


def _unavailable() -> AppError:
    return AppError(503, "service_unavailable", "Login is temporarily unavailable")


class LoginRateLimiter:
    def __init__(self, redis: Redis, settings: Settings) -> None:
        self.redis = redis
        self.settings = settings

    def check(self, email: str, ip: str) -> None:
        acct, ipkey = _keys(email, ip)
        try:
            acct_n, ip_n = self.redis.mget(acct, ipkey)
            ttl = max(self.redis.ttl(acct), self.redis.ttl(ipkey), 1)
        except RedisError:
            logger.error("rate_limiter_unavailable")
            raise _unavailable() from None
        if (
            int(acct_n or 0) >= self.settings.login_max_failures_per_account
            or int(ip_n or 0) >= self.settings.login_max_failures_per_ip
        ):
            raise AppError(
                429,
                "too_many_attempts",
                "Too many failed login attempts. Try again later.",
                headers={"Retry-After": str(ttl)},
            )

    def register_failure(self, email: str, ip: str) -> None:
        window = self.settings.login_failure_window_seconds
        try:
            pipe = self.redis.pipeline()
            for key in _keys(email, ip):
                pipe.incr(key)
                pipe.expire(key, window, nx=True)
            pipe.execute()
        except RedisError:
            logger.error("rate_limiter_unavailable")
            raise _unavailable() from None

    def reset_account(self, email: str, ip: str) -> None:
        try:
            self.redis.delete(_keys(email, ip)[0])
        except RedisError:
            logger.warning("rate_limiter_reset_failed")
