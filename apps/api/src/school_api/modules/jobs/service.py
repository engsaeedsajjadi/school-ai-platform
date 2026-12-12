"""PostgreSQL-backed job queue (ADR-0012).

Enqueue inside the transaction that creates the data a job needs. `run_one` claims the oldest
runnable job with FOR UPDATE SKIP LOCKED, then runs its handler in a fresh transaction under
the job's tenant (RLS), and records success in that same transaction.
"""

import logging
import os
import socket
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session, sessionmaker

from school_api.core.context import correlation_id_var, get_correlation_id
from school_api.db.context import set_tenant
from school_api.modules.jobs.models import BackgroundJob

logger = logging.getLogger("school_api.jobs")

MAX_ATTEMPTS = 3
STALE_AFTER = timedelta(minutes=15)  # a running job whose worker died is picked up again
BACKOFF = timedelta(seconds=30)


@dataclass(frozen=True)
class JobHandler:
    run: Callable[[Session, dict[str, Any]], None]
    # Called (in its own transaction, under the tenant) when the last attempt failed.
    on_final_failure: Callable[[Session, dict[str, Any]], None] | None = None


HANDLERS: dict[str, JobHandler] = {}


def register(kind: str, handler: JobHandler) -> None:
    HANDLERS[kind] = handler


def enqueue(
    db: Session,
    tenant_id: uuid.UUID,
    kind: str,
    payload: dict[str, Any],
    run_after: datetime | None = None,
) -> BackgroundJob:
    """Queue a job; with run_after it is not picked up before that time."""
    if kind not in HANDLERS:
        raise ValueError(f"no handler for job kind {kind}")
    job = BackgroundJob(
        tenant_id=tenant_id, kind=kind, payload=payload, correlation_id=get_correlation_id()
    )
    if run_after is not None:
        job.run_after = run_after
    db.add(job)
    db.flush()
    return job


def _as_worker(db: Session) -> None:
    # RLS on background_jobs lets a worker see every tenant's jobs (only ids in payloads).
    db.execute(text("SELECT set_config('app.worker', 'on', true)"))


def _claim(make_session: sessionmaker[Session], worker_id: str) -> BackgroundJob | None:
    now = datetime.now(UTC)
    with make_session() as db:
        _as_worker(db)
        job = db.scalar(
            select(BackgroundJob)
            .where(
                or_(
                    and_(BackgroundJob.status == "queued", BackgroundJob.run_after <= now),
                    and_(
                        BackgroundJob.status == "running",
                        BackgroundJob.locked_at < now - STALE_AFTER,
                    ),
                )
            )
            .order_by(BackgroundJob.run_after)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return None
        job.status = "running"
        job.attempts += 1
        job.locked_at = now
        job.locked_by = worker_id
        db.commit()
        db.expunge(job)
        return job


def _finish_failed(
    make_session: sessionmaker[Session], job: BackgroundJob, error: BaseException
) -> None:
    final = job.attempts >= MAX_ATTEMPTS
    with make_session() as db:
        set_tenant(db, job.tenant_id)
        row = db.get(BackgroundJob, job.id, with_for_update=True)
        if row is None:
            return
        row.last_error = f"{type(error).__name__}: {str(error)[:400]}"
        row.locked_at = None
        row.locked_by = None
        if final:
            row.status = "failed"
            row.finished_at = datetime.now(UTC)
        else:
            row.status = "queued"
            row.run_after = datetime.now(UTC) + BACKOFF * job.attempts
        handler = HANDLERS.get(job.kind)
        if final and handler is not None and handler.on_final_failure is not None:
            handler.on_final_failure(db, job.payload)
        db.commit()


def run_one(make_session: sessionmaker[Session], worker_id: str | None = None) -> bool:
    """Run at most one job. Returns False when nothing was runnable."""
    job = _claim(make_session, worker_id or default_worker_id())
    if job is None:
        return False
    handler = HANDLERS.get(job.kind)
    # Run under the id of the request that queued the job (or a fresh one), so its logs, its
    # audit entries and any job it queues in turn carry the same trace.
    trace = correlation_id_var.set(job.correlation_id or uuid.uuid4().hex)
    try:
        if handler is None:
            raise LookupError(f"no handler for job kind {job.kind}")
        with make_session() as db:
            set_tenant(db, job.tenant_id)
            handler.run(db, job.payload)
            row = db.get(BackgroundJob, job.id, with_for_update=True)
            if row is not None:
                row.status = "succeeded"
                row.finished_at = datetime.now(UTC)
                row.locked_at = None
                row.locked_by = None
                row.last_error = None
            db.commit()
        logger.info("job_succeeded", extra={"job_id": str(job.id), "kind": job.kind})
    except Exception as exc:  # a failing job must not stop the worker
        logger.warning(
            "job_failed",
            extra={"job_id": str(job.id), "kind": job.kind, "attempt": job.attempts},
            exc_info=True,
        )
        _finish_failed(make_session, job, exc)
    finally:
        correlation_id_var.reset(trace)
    return True


def run_pending(make_session: sessionmaker[Session], limit: int = 100) -> int:
    """Run runnable jobs until none is left (tests, `worker --once`)."""
    done = 0
    while done < limit and run_one(make_session):
        done += 1
    return done


def default_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def beat(heartbeat: Path | None) -> None:
    """Touch the heartbeat file after a loop that reached the database (`school-api
    worker-health` reads its age). A failed write must never stop the worker."""
    if heartbeat is None:
        return
    try:
        heartbeat.touch()
    except OSError:
        logger.warning("worker_heartbeat_failed")


def run_forever(
    make_session: sessionmaker[Session],
    stop: threading.Event,
    poll_seconds: float = 2.0,
    heartbeat: Path | None = None,
) -> None:
    worker_id = default_worker_id()
    logger.info("worker_started", extra={"worker_id": worker_id})
    while not stop.is_set():
        try:
            ran = run_one(make_session, worker_id)
            beat(heartbeat)
            if not ran:
                stop.wait(poll_seconds)
        except Exception:  # database unavailable: wait and try again
            logger.exception("worker_loop_error")
            stop.wait(poll_seconds * 5)
    logger.info("worker_stopped", extra={"worker_id": worker_id})
