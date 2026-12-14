import logging
import os
import re
from pathlib import Path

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
        for _ in range(600):  # importing the app takes over 10 s on a busy machine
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


def test_serve_with_several_processes_adds_up_their_metrics(tmp_path: Path) -> None:
    """`school-api serve --workers 2`: a scrape reaches one process but counts all of them."""
    import socket
    import subprocess
    import sys
    import time
    import urllib.error
    import urllib.request

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    mp = tmp_path / "prom"
    mp.mkdir()
    (mp / "counter_999999.db").write_bytes(b"stale")  # from an earlier run: must be cleared
    school_api = os.path.join(os.path.dirname(sys.executable), "school-api")
    proc = subprocess.Popen(  # noqa: S603 - fixed argv, our own entry point
        [school_api, "serve", "--host", "127.0.0.1", "--port", str(port), "--workers", "2"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, "SCHOOL_METRICS_MULTIPROC_DIR": str(mp)},
    )
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(600):
            try:
                urllib.request.urlopen(f"{base}/api/v1/platform/health/live", timeout=1)  # noqa: S310
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.1)
        for _ in range(29):  # 30 with the readiness poll above
            urllib.request.urlopen(f"{base}/api/v1/platform/health/live", timeout=5)  # noqa: S310
        body = urllib.request.urlopen(f"{base}/metrics", timeout=5).read().decode()  # noqa: S310
        workers = {p.name.split("_")[-1] for p in mp.glob("counter_*.db")}
    finally:
        proc.terminate()
        proc.communicate(timeout=30)
    assert "999999.db" not in workers
    line = re.search(
        r'school_http_requests_total\{method="GET",route="/api/v1/platform/health/live",'
        r'status="200"\} (\d+)',
        body,
    )
    assert line is not None, body[:2000]
    assert int(line.group(1)) == 30
    assert "school_queue_metrics_up" in body


def test_serve_refuses_a_metrics_directory_it_cannot_prepare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from school_api import cli
    from school_api.core.config import get_settings

    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("SCHOOL_METRICS_MULTIPROC_DIR", str(blocker / "prom"))
    monkeypatch.setattr(os, "execvp", lambda *a: pytest.fail("must not start uvicorn"))
    get_settings.cache_clear()
    try:
        assert cli.main(["serve", "--workers", "2"]) == 1
    finally:
        get_settings.cache_clear()
    assert "Cannot prepare the metrics directory" in capsys.readouterr().out


def test_serve_starts_uvicorn_with_the_production_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    from school_api import cli

    seen: list[list[str]] = []
    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    monkeypatch.setattr(os, "execvp", lambda _prog, argv: seen.append(argv))
    cli.main(["serve", "--port", "8123"])
    argv = seen[0]
    assert argv[:2] == ["uvicorn", "school_api.asgi:app"]
    for flag in ("--proxy-headers", "--no-access-log"):
        assert flag in argv
    assert argv[argv.index("--port") + 1] == "8123"
    assert argv[argv.index("--workers") + 1] == "1"
    # One process needs no shared metrics directory.
    assert "PROMETHEUS_MULTIPROC_DIR" not in os.environ


def test_an_exhausted_connection_pool_is_a_503_not_a_500() -> None:
    from sqlalchemy.exc import TimeoutError as PoolTimeoutError

    from school_api.main import create_app

    app = create_app()

    @app.get("/api/v1/test-only/pool")
    def _pool() -> None:
        raise PoolTimeoutError("QueuePool limit reached")

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/api/v1/test-only/pool")
    assert r.status_code == 503
    assert r.headers["retry-after"] == "5"
    assert r.json()["error"]["code"] == "service_busy"


def test_every_setting_is_documented() -> None:
    from pydantic import AliasChoices

    from school_api.core.config import Settings

    def env_name(name: str, alias: object) -> str:
        # A field with alias choices is read under its first choice, not SCHOOL_<field>.
        if isinstance(alias, AliasChoices):
            return str(alias.choices[0])
        return f"SCHOOL_{name.upper()}"

    doc = (Path(__file__).parents[3] / "docs/operations/ENVIRONMENT.md").read_text()
    names = [env_name(n, f.validation_alias) for n, f in Settings.model_fields.items()]
    missing = [n for n in names if f"`{n}`" not in doc]
    assert not missing, f"add to docs/operations/ENVIRONMENT.md: {missing}"
