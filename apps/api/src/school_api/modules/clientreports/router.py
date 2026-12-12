"""Crash and error reports from the mobile and desktop apps (ADR-0023).

The apps catch JavaScript errors, unhandled promise rejections and render errors, keep them on
the device and send them here when they can. A report becomes one structured log line
(`client_error`), so it travels with the API's own logs to whatever collects them (phase 13);
nothing is stored in the database and no outside error-tracking service is needed.

- Sign-in is optional, so a crash on the sign-in screen is still reported. A valid access
  token adds the user id; a missing or bad one is not an error here.
- Personal data is cut out before logging: email addresses, phone numbers, tokens and query
  strings in the message and the stack (a student's answers never belong in a crash report).
- Each address may send `client_report_max_per_hour` reports; more get 429.
"""

import hashlib
import logging
import re
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import RedisError

from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError
from school_api.core.redis import get_redis
from school_api.core.security import decode_access_token

router = APIRouter(prefix="/client-reports", tags=["client reports"])
logger = logging.getLogger("school_api.client_reports")
_bearer = HTTPBearer(auto_error=False)

_REDACT = [
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email]"),
    (re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+"), "[token]"),
    (
        re.compile(
            r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.[\w-]{16,}", re.I
        ),
        "[token]",
    ),
    (re.compile(r"(?:\+|00)?98[\s-]?9\d{2}[\s-]?\d{3}[\s-]?\d{4}|\b09\d{9}\b"), "[phone]"),
    (re.compile(r"\+?\d[\d\s-]{9,}\d"), "[phone]"),
    (re.compile(r"\?[^\s\"')]*"), "?[query]"),
    (re.compile(r"\b[A-Za-z0-9_\-]{40,}\b"), "[secret]"),
]


def redact(text: str) -> str:
    for pattern, repl in _REDACT:
        text = pattern.sub(repl, text)
    return text


class ClientReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: Literal["mobile", "desktop"]
    platform: Literal["android", "ios", "windows", "macos", "linux", "web"]
    app_version: str = Field(min_length=1, max_length=32, pattern=r"^[\w.+-]+$")
    os_version: str | None = Field(default=None, max_length=32)
    kind: Literal["js_error", "unhandled_rejection", "render_error", "native_crash"]
    message: str = Field(min_length=1, max_length=1000)
    stack: str | None = Field(default=None, max_length=16000)
    screen: str | None = Field(default=None, max_length=120)
    occurred_at: datetime
    fatal: bool = False


class ClientReportOut(BaseModel):
    accepted: bool


def _limit(settings: Settings, ip: str) -> None:
    key = "rl:client-report:" + hashlib.sha256(ip.encode()).hexdigest()[:32]
    try:
        pipe = get_redis().pipeline(transaction=True)
        pipe.incr(key)
        pipe.expire(key, 3600, nx=True)
        pipe.ttl(key)
        count, _, ttl = pipe.execute()
    except RedisError:
        logger.warning("client_report_limiter_unavailable")
        raise AppError(503, "service_unavailable", "Reports cannot be taken now") from None
    if int(count) > settings.client_report_max_per_hour:
        raise AppError(
            429,
            "too_many_reports",
            "Too many reports from this address",
            headers={"Retry-After": str(max(int(ttl), 1))},
        )


@router.post("", response_model=ClientReportOut, status_code=202)
def report(
    body: ClientReportIn,
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> ClientReportOut:
    _limit(settings, request.client.host if request.client else "unknown")
    claims = decode_access_token(settings, creds.credentials) if creds else None
    logger.warning(
        "client_error",
        extra={
            "client_app": body.app,
            "client_platform": body.platform,
            "client_version": body.app_version,
            "client_os": redact(body.os_version) if body.os_version else None,
            "error_kind": body.kind,
            "fatal": body.fatal,
            "error_message": redact(body.message),
            "error_stack": redact(body.stack)[:16000] if body.stack else None,
            "screen": redact(body.screen) if body.screen else None,
            "occurred_at": body.occurred_at.isoformat(),
            "user_id": str(claims.user_id) if claims else None,
        },
    )
    return ClientReportOut(accepted=True)
