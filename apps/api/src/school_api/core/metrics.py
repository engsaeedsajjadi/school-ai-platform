"""Prometheus metrics for the API (docs/operations/MONITORING.md).

Request metrics are labelled by the route's template (/api/v1/tenants/{tenant_id}/...), never
by the raw path, so ids and signed file tokens stay out of the metrics and the label set stays
small. The queue gauges are read from the database when Prometheus scrapes, as the worker
role, and hold counts only.

GET /metrics is served on the API's own port, outside /api/v1, so the web tier never proxies it
to the internet. In production it answers only when SCHOOL_METRICS_TOKEN is set, and only to a
request that sends that token as a bearer token.

With several API processes (`school-api serve` with SCHOOL_API_WORKERS above 1) a scrape
reaches one of them at random, so each process writes its counters to files in
PROMETHEUS_MULTIPROC_DIR and the scrape adds up all of them.
"""

import hmac
import logging
import os
from collections.abc import Iterator

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
    multiprocess,
)
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy import text

from school_api.core.config import get_settings

logger = logging.getLogger(__name__)

REGISTRY = CollectorRegistry(auto_describe=True)

REQUESTS = Counter(
    "school_http_requests_total",
    "HTTP requests handled by the API.",
    ("method", "route", "status"),
    registry=REGISTRY,
)
LATENCY = Histogram(
    "school_http_request_duration_seconds",
    "Time the API took to answer, by route.",
    ("method", "route"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
    registry=REGISTRY,
)

UNMATCHED = "unmatched"


def observe(method: str, route: str, status: int, seconds: float) -> None:
    REQUESTS.labels(method, route, str(status)).inc()
    LATENCY.labels(method, route).observe(seconds)


QUEUE_SQL = text("""
SELECT
  (SELECT count(*) FROM background_jobs WHERE status = 'queued') AS jobs_queued,
  (SELECT count(*) FROM background_jobs WHERE status = 'running') AS jobs_running,
  (SELECT count(*) FROM background_jobs
     WHERE status = 'failed' AND finished_at > now() - interval '1 hour') AS jobs_failed_1h,
  (SELECT coalesce(extract(epoch FROM now() - min(run_after)), 0) FROM background_jobs
     WHERE status = 'queued' AND run_after <= now()) AS jobs_oldest_due_seconds,
  (SELECT count(*) FROM notification_deliveries
     WHERE status IN ('queued', 'sending')) AS deliveries_pending,
  (SELECT count(*) FROM notification_deliveries
     WHERE status = 'failed' AND created_at > now() - interval '1 hour') AS deliveries_failed_1h
""")


class QueueCollector(Collector):
    """Backlog of the background queue and the notification outbox, read at scrape time."""

    def collect(self) -> Iterator[GaugeMetricFamily]:
        from school_api.db.session import get_sessionmaker

        up = GaugeMetricFamily(
            "school_queue_metrics_up", "1 when the queue gauges below could be read."
        )
        try:
            with get_sessionmaker()() as db:
                db.execute(text("SELECT set_config('app.worker', 'on', true)"))
                row = db.execute(QUEUE_SQL).one()
        except Exception:
            logger.warning("queue_metrics_unavailable", exc_info=True)
            up.add_metric([], 0)
            yield up
            return
        up.add_metric([], 1)
        yield up
        for name, doc in (
            ("jobs_queued", "Background jobs waiting to run."),
            ("jobs_running", "Background jobs being run by a worker."),
            ("jobs_failed_1h", "Background jobs that failed for good in the last hour."),
            ("jobs_oldest_due_seconds", "How long the oldest due job has waited."),
            ("deliveries_pending", "Notification deliveries not yet sent."),
            ("deliveries_failed_1h", "Notification deliveries that failed in the last hour."),
        ):
            gauge = GaugeMetricFamily(f"school_{name}", doc)
            gauge.add_metric([], float(getattr(row, name)))
            yield gauge


REGISTRY.register(QueueCollector())


def exposition() -> bytes:
    """The text Prometheus scrapes: every API process's request metrics, and the queues."""
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return generate_latest(REGISTRY)
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)  # type: ignore[no-untyped-call]
    registry.register(QueueCollector())
    return generate_latest(registry)


def _allowed(request: Request) -> bool:
    settings = get_settings()
    token = settings.metrics_token.get_secret_value() if settings.metrics_token else ""
    if not token:
        return settings.environment != "production"
    sent = request.headers.get("authorization", "")
    return hmac.compare_digest(sent.encode(), f"Bearer {token}".encode())


def install(app: FastAPI) -> None:
    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request) -> Response:
        if not _allowed(request):
            return PlainTextResponse("Not Found", status_code=404)
        return Response(exposition(), media_type=CONTENT_TYPE_LATEST)
