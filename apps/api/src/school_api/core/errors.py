"""One error envelope for every failure: {"error": {code, message, details, correlation_id}}."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from school_api.core.context import get_correlation_id

logger = logging.getLogger(__name__)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None
    correlation_id: str | None


class ErrorEnvelope(BaseModel):
    error: ErrorBody


def error_responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI declaration of the envelope for the given status codes."""
    return {code: {"model": ErrorEnvelope} for code in codes}


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def not_found(resource: str = "resource") -> AppError:
    return AppError(404, "not_found", f"{resource} not found")


def forbidden() -> AppError:
    return AppError(403, "forbidden", "You do not have permission to perform this action")


def unauthorized(message: str = "Authentication required") -> AppError:
    return AppError(401, "unauthorized", message, headers={"WWW-Authenticate": "Bearer"})


def _envelope(
    status: int, code: str, message: str, details: Any = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details,
                "correlation_id": get_correlation_id(),
            }
        },
        headers=headers,
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return _envelope(exc.status_code, exc.code, exc.message, exc.details, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo submitted values back (they may contain passwords).
        details = [
            {"loc": list(e.get("loc", ())), "type": e.get("type"), "msg": e.get("msg")}
            for e in exc.errors()
        ]
        return _envelope(422, "validation_error", "Request validation failed", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return _envelope(
            exc.status_code, code, str(exc.detail), None, dict(exc.headers) if exc.headers else None
        )

    @app.exception_handler(PoolTimeoutError)
    async def _busy(_: Request, exc: PoolTimeoutError) -> JSONResponse:
        # Every database connection of this process stayed in use for the whole pool timeout:
        # the API is overloaded, not broken. Say so, so clients and the edge can back off.
        logger.warning("db_pool_exhausted")
        return _envelope(
            503,
            "service_busy",
            "The service is busy. Try again shortly.",
            None,
            {"Retry-After": "5"},
        )

    @app.exception_handler(OperationalError)
    async def _db_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
        # The database refused or dropped the connection, or cancelled the statement (the
        # statement timeout). Not a bug in the request: answer 503 with Retry-After so
        # clients back off, instead of a 500 that looks like a defect. The readiness check
        # already takes this process out of rotation while the database is down.
        logger.error("database_unavailable", extra={"error_type": type(exc.orig).__name__})
        return _envelope(
            503,
            "service_unavailable",
            "The service is temporarily unavailable. Try again shortly.",
            None,
            {"Retry-After": "5"},
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error", extra={"error_type": type(exc).__name__})
        return _envelope(500, "internal_error", "An unexpected error occurred")
