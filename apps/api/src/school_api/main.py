from fastapi import APIRouter, FastAPI

from school_api.core import metrics
from school_api.core.admission import AdmissionMiddleware
from school_api.core.api_rate_limit import ApiRateLimitMiddleware
from school_api.core.body_limit import BodyLimitMiddleware
from school_api.core.config import get_settings
from school_api.core.errors import error_responses, install_error_handlers
from school_api.core.logging import configure_logging
from school_api.core.middleware import RequestContextMiddleware
from school_api.modules.academics.router import router as academics_router
from school_api.modules.adaptive.router import router as adaptive_router
from school_api.modules.ai.router import router as ai_router
from school_api.modules.assignments.router import router as assignments_router
from school_api.modules.attendance.router import router as attendance_router
from school_api.modules.billing.router import gateway_router as billing_gateway_router
from school_api.modules.billing.router import platform_router as billing_platform_router
from school_api.modules.billing.router import platform_tenants_router as tenant_status_router
from school_api.modules.billing.router import public_router as billing_public_router
from school_api.modules.billing.router import tenant_router as billing_router
from school_api.modules.branding.router import public_router as branding_public_router
from school_api.modules.branding.router import router as branding_router
from school_api.modules.clientreports.router import router as client_reports_router
from school_api.modules.exams.router import router as exams_router
from school_api.modules.grading.router import router as grading_router
from school_api.modules.identity.router import router as auth_router
from school_api.modules.imports.router import router as imports_router
from school_api.modules.live.router import guest_router as live_guest_router
from school_api.modules.live.router import router as live_router
from school_api.modules.live.router import webhook_router as live_webhook_router
from school_api.modules.lms.router import files_router
from school_api.modules.lms.router import router as lms_router
from school_api.modules.notifications.router import public_router as unsubscribe_router
from school_api.modules.notifications.router import router as notifications_router
from school_api.modules.planning.router import router as planning_router
from school_api.modules.platform.router import router as health_router
from school_api.modules.portal.router import router as portal_router
from school_api.modules.privacy.router import router as privacy_router
from school_api.modules.profiles.router import router as profiles_router
from school_api.modules.reports.router import router as reports_router
from school_api.modules.safeguarding.router import router as safeguarding_router
from school_api.modules.tenancy.router import platform_router, tenant_router
from school_api.modules.transfers.router import router as transfers_router

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    docs = settings.environment in ("development", "test")
    app = FastAPI(
        title="School AI Platform API",
        version=settings.app_version,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs else None,
        docs_url=f"{API_PREFIX}/docs" if docs else None,
        redoc_url=None,
    )
    install_error_handlers(app)
    api = APIRouter(prefix=API_PREFIX, responses=error_responses(422, 500))
    routers = (
        health_router,
        auth_router,
        platform_router,
        tenant_router,
        academics_router,
        planning_router,
        lms_router,
        assignments_router,
        grading_router,
        exams_router,
        live_router,
        live_webhook_router,
        live_guest_router,
        attendance_router,
        safeguarding_router,
        branding_router,
        branding_public_router,
        transfers_router,
        privacy_router,
        notifications_router,
        unsubscribe_router,
        portal_router,
        files_router,
        imports_router,
        profiles_router,
        reports_router,
        ai_router,
        adaptive_router,
        client_reports_router,
        billing_router,
        billing_platform_router,
        tenant_status_router,
        billing_public_router,
        billing_gateway_router,
    )
    for r in routers:
        api.include_router(r)
    app.include_router(api)
    metrics.install(app)
    # Added first, so it runs inside the context middleware: a 429 still gets a correlation
    # id, the security headers, a metric and an access-log line.
    # Innermost: a request turned away by the rate limit never takes a place.
    app.add_middleware(AdmissionMiddleware, settings=settings)
    app.add_middleware(ApiRateLimitMiddleware, settings=settings)
    # Outside the limiter and admission: an oversized body is refused before it is read.
    app.add_middleware(BodyLimitMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    return app
