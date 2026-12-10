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


class LoginLockedError(AppError):
    """429 from the login limiter. `first` is True only for the attempt that crossed a limit,
    so the caller can audit one event per lockout instead of one per blocked guess."""

    def __init__(self, retry_after: int, first: bool, scope: str) -> None:
        super().__init__(
            429,
            "too_many_attempts",
            "Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )
        self.first = first
        self.scope = scope


class LoginRateLimiter:
    def __init__(self, redis: Redis, settings: Settings) -> None:
        self.redis = redis
        self.settings = settings

    def reserve(self, email: str, ip: str) -> None:
        """Count this attempt before the password is checked.

        INCR is atomic, so concurrent attempts each get a distinct count and a burst cannot
        slip past the limit. A successful login releases its reservation (see `succeeded`).
        """
        acct, ipkey = _keys(email, ip)
        window = self.settings.login_failure_window_seconds
        try:
            pipe = self.redis.pipeline(transaction=True)
            pipe.incr(acct)
            pipe.expire(acct, window, nx=True)
            pipe.incr(ipkey)
            pipe.expire(ipkey, window, nx=True)
            pipe.ttl(acct)
            pipe.ttl(ipkey)
            acct_n, _, ip_n, _, acct_ttl, ip_ttl = pipe.execute()
        except RedisError:
            logger.error("rate_limiter_unavailable")
            raise _unavailable() from None
        acct_max = self.settings.login_max_failures_per_account
        ip_max = self.settings.login_max_failures_per_ip
        if int(acct_n) > acct_max or int(ip_n) > ip_max:
            raise LoginLockedError(
                retry_after=max(int(acct_ttl), int(ip_ttl), 1),
                first=int(acct_n) == acct_max + 1 or int(ip_n) == ip_max + 1,
                scope="account" if int(acct_n) > acct_max else "ip",
            )

    def succeeded(self, email: str, ip: str) -> None:
        """Clear the account's failures and give back this attempt's IP reservation."""
        acct, ipkey = _keys(email, ip)
        try:
            pipe = self.redis.pipeline(transaction=True)
            pipe.delete(acct)
            pipe.decr(ipkey)
            pipe.execute()
        except RedisError:
            logger.warning("rate_limiter_release_failed")
