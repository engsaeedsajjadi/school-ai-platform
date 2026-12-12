import logging
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from school_api.core.config import Settings, get_settings
from school_api.core.redis import get_redis
from school_api.db.session import get_db

router = APIRouter(prefix="/platform/health", tags=["platform"])
logger = logging.getLogger(__name__)

CheckStatus = Literal["ok", "fail"]


class Liveness(BaseModel):
    status: Literal["ok"]
    version: str


class Readiness(BaseModel):
    status: Literal["ready", "not_ready"]
    version: str
    checks: dict[str, CheckStatus]


@router.get("/live", response_model=Liveness)
def live(settings: Settings = Depends(get_settings)) -> Liveness:
    return Liveness(status="ok", version=settings.app_version)


@router.get("/ready", response_model=Readiness, responses={503: {"model": Readiness}})
def ready(
    response: Response,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> Readiness:
    checks: dict[str, CheckStatus] = {}
    try:
        db.execute(text("SELECT 1"))
        # The schema must be migrated before the API takes traffic.
        db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        checks["database"] = "ok"
    except Exception:
        logger.warning("readiness_database_failed")
        db.rollback()
        checks["database"] = "fail"
    try:
        get_redis().ping()
        checks["redis"] = "ok"
    except Exception:
        logger.warning("readiness_redis_failed")
        checks["redis"] = "fail"
    ok = all(v == "ok" for v in checks.values())
    if not ok:
        response.status_code = 503
    # Only component status is exposed; no hostnames, versions of dependencies or errors.
    return Readiness(
        status="ready" if ok else "not_ready", version=settings.app_version, checks=checks
    )


class MediaHealth(BaseModel):
    status: Literal["ok", "fail", "not_configured"]


@router.get("/media", response_model=MediaHealth, responses={503: {"model": MediaHealth}})
def media(response: Response, settings: Settings = Depends(get_settings)) -> MediaHealth:
    """The live-class media server (LiveKit). Not part of readiness: the rest of the platform
    works without it, and joining a class answers 503 on its own."""
    from school_api.modules.live.provider import provider_for

    provider = provider_for(settings)
    if provider is None:
        return MediaHealth(status="not_configured")
    if provider.health():
        return MediaHealth(status="ok")
    logger.warning("media_health_failed")
    response.status_code = 503
    return MediaHealth(status="fail")
