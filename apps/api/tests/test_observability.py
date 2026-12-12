import logging
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from school_api.core import metrics
from school_api.core.config import get_settings
from school_api.modules.jobs.models import BackgroundJob
from tests.conftest import World


def _scrape(client: TestClient, headers: dict[str, str] | None = None) -> str:
    r = client.get("/metrics", headers=headers or {})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/plain")
    return r.text


def _value(text: str, sample: str) -> float:
    match = re.search(rf"^{re.escape(sample)} (\S+)$", text, re.MULTILINE)
    assert match, f"{sample} not in metrics"
    return float(match.group(1))


def test_requests_are_counted_by_route_template_never_by_path(client: TestClient) -> None:
    secret = "eyJhbGciOiJIUzI1NiJ9.not-a-real-token.signature"
    client.get("/api/v1/platform/health/live")
    assert client.get(f"/api/v1/files/{secret}").status_code == 404
    client.get("/no/such/route")
    text = _scrape(client)
    assert secret not in text
    live = (
        'school_http_requests_total{method="GET",route="/api/v1/platform/health/live",status="200"}'
    )
    assert _value(text, live) >= 1
    files = 'school_http_requests_total{method="GET",route="/api/v1/files/{token}",status="404"}'
    assert _value(text, files) >= 1
    assert 'route="unmatched"' in text
    assert "school_http_request_duration_seconds_bucket" in text
    assert 'route="/metrics"' not in text  # scrapes are not counted


def test_access_log_names_the_route_not_the_path(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "eyJhbGciOiJIUzI1NiJ9.another-token.signature"
    with caplog.at_level(logging.INFO, logger="school_api.access"):
        client.get(f"/api/v1/files/{secret}")
    records = [r for r in caplog.records if r.name == "school_api.access"]
    assert records and records[-1].__dict__["route"] == "/api/v1/files/{token}"
    assert all(secret not in r.getMessage() and secret not in str(r.__dict__) for r in records)


@pytest.mark.usefixtures("world")
def test_queue_gauges_count_waiting_work(client: TestClient, db: Session, world: World) -> None:
    before = _value(_scrape(client), "school_jobs_queued")
    db.add(BackgroundJob(tenant_id=world.tenant_a.id, kind="metrics-test", payload={}))
    db.commit()
    text = _scrape(client)
    assert _value(text, "school_queue_metrics_up") == 1
    assert _value(text, "school_jobs_queued") == before + 1
    assert _value(text, "school_jobs_oldest_due_seconds") >= 0
    assert _value(text, "school_deliveries_pending") >= 0


def test_production_serves_metrics_only_with_the_token(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = get_settings()
    prod = base.model_copy(update={"environment": "production", "metrics_token": None})
    monkeypatch.setattr(metrics, "get_settings", lambda: prod)
    assert client.get("/metrics").status_code == 404
    token = "m" * 40
    prod_token = base.model_copy(update={"environment": "production"})
    object.__setattr__(prod_token, "metrics_token", type(base.jwt_secret)(token))
    monkeypatch.setattr(metrics, "get_settings", lambda: prod_token)
    assert client.get("/metrics").status_code == 404
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 404
    assert "school_http_requests_total" in _scrape(client, {"Authorization": f"Bearer {token}"})


def test_a_real_uvicorn_server_never_logs_the_raw_path() -> None:
    """uvicorn's own access line carries the path (and with it a signed file token)."""
    import os
    import socket
    import subprocess
    import sys
    import time
    import urllib.error
    import urllib.request

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    secret = "tok-" + "x7" * 20
    # Started without --no-access-log on purpose: the app must keep uvicorn's log off itself.
    proc = subprocess.Popen(  # noqa: S603 - fixed argv, our own interpreter
        [sys.executable, "-m", "uvicorn", "school_api.asgi:app", "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, "SCHOOL_LOG_LEVEL": "INFO"},
    )
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                urllib.request.urlopen(f"{base}/api/v1/platform/health/live", timeout=1)  # noqa: S310
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.1)
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/api/v1/files/{secret}?sig={secret}", timeout=5)  # noqa: S310
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=20)
    text = out.decode()
    assert '"route": "/api/v1/files/{token}"' in text
    assert secret not in text
    assert "uvicorn.access" not in text
