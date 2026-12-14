"""Operator commands. Passwords are read from the environment or an interactive prompt only."""

import argparse
import getpass
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select, text

from school_api.core.security import MIN_PASSWORD_LENGTH, hash_password
from school_api.db.session import get_sessionmaker
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.identity.service import normalize_email

_EMAIL: TypeAdapter[EmailStr] = TypeAdapter(EmailStr)
PASSWORD_ENV = "SCHOOL_BOOTSTRAP_ADMIN_PASSWORD"  # noqa: S105  # env var name, not a value
RESET_PASSWORD_ENV = "SCHOOL_RESET_PASSWORD"  # noqa: S105  # env var name, not a value


def _read_password(env: str = PASSWORD_ENV) -> str:
    pw = os.environ.get(env)
    if pw is None:
        if not sys.stdin.isatty():
            raise SystemExit(f"Set {env} or run interactively.")
        pw = getpass.getpass("Password: ")
        if pw != getpass.getpass("Repeat password: "):
            raise SystemExit("Passwords do not match.")
    if len(pw) < MIN_PASSWORD_LENGTH:
        raise SystemExit(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    return pw


# Fixed key for pg_advisory_xact_lock; any constant works as long as it is not reused.
_BOOTSTRAP_LOCK_KEY = 0x5C4001_B007


def bootstrap_admin(email: str, display_name: str) -> int:
    """Create the first platform super admin. Refuses if one already exists."""
    try:
        # Same rule (and normalisation) as the login endpoint, so the stored address is the
        # one a sign-in will look up.
        email = str(_EMAIL.validate_python(email))
    except ValidationError:
        print("Invalid email address.")
        return 1
    with get_sessionmaker()() as db:
        # Serialise concurrent bootstraps: the check-then-insert below is only atomic while
        # this transaction-scoped lock is held, so two runs cannot both see "no admin yet".
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _BOOTSTRAP_LOCK_KEY})
        existing = db.scalar(select(User.id).where(User.platform_role == "platform_super_admin"))
        if existing is not None:
            print("A platform super admin already exists; refusing to create another.")
            return 1
        if db.scalar(select(User.id).where(User.email == normalize_email(email))) is not None:
            print("A user with this email already exists.")
            return 1
        user = User(
            email=normalize_email(email),
            display_name=display_name,
            password_hash=hash_password(_read_password()),
            platform_role="platform_super_admin",
        )
        db.add(user)
        db.flush()
        audit.record(
            db, "platform.bootstrap_admin", "success", target_type="user", target_id=user.id
        )
        db.commit()
        print(f"Created platform super admin {user.id}")
        return 0


def reset_credentials(email: str, clear_mfa: bool) -> int:
    """Operator recovery for a user who forgot the password or lost the authenticator.

    The app has no self-service reset (no reset e-mail yet), and admins must use MFA in
    production, so without this a locked-out admin could only be fixed by editing the
    database. Sets a one-time password the user must change at the next sign-in, optionally
    turns MFA off (the user enrols again), signs out every session and records an audit event.
    Verify the person's identity out of band before running it.
    """
    from school_api.modules.identity.models import AuthSession
    from school_api.modules.identity.service import revoke_session

    try:
        email = str(_EMAIL.validate_python(email))
    except ValidationError:
        print("Invalid email address.")
        return 1
    new_hash = hash_password(_read_password(RESET_PASSWORD_ENV))
    with get_sessionmaker()() as db:
        user = db.scalar(select(User).where(User.email == normalize_email(email)).with_for_update())
        if user is None:
            print("No user with this email.")
            return 1
        user.password_hash = new_hash
        user.must_change_password = True
        if clear_mfa:
            user.mfa_totp_secret_enc = None
            user.mfa_enabled_at = None
            user.mfa_last_timestep = None
        sessions = db.scalars(
            select(AuthSession).where(
                AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)
            )
        ).all()
        for session in sessions:
            revoke_session(session, "credentials_reset")
        audit.record(
            db,
            "platform.credentials_reset",
            "success",
            target_type="user",
            target_id=user.id,
            details={"mfa_cleared": clear_mfa, "sessions_revoked": len(sessions)},
        )
        db.commit()
        print(
            f"Reset credentials of user {user.id}: new one-time password set, "
            f"{len(sessions)} session(s) signed out" + (", MFA turned off." if clear_mfa else ".")
        )
        return 0


def seed_dev() -> int:
    """Create the fake demo tenant (development and test only)."""
    from school_api.core.config import get_settings
    from school_api.dev_seed import DOMAIN, PEOPLE, SEED_PASSWORD_ENV, seed

    settings = get_settings()
    if settings.environment not in ("development", "test"):
        print("seed-dev refuses to run outside development/test.")
        return 1
    password = _read_password(SEED_PASSWORD_ENV)
    with get_sessionmaker()() as db:
        try:
            tenant = seed(db, settings, password)
        except RuntimeError as exc:
            print(str(exc))
            return 1
        db.commit()
        print(f"Seeded tenant {tenant.slug} ({tenant.id}).")
        print(f"Accounts ({SEED_PASSWORD_ENV} is the password for all):")
        for p in PEOPLE:
            print(f"  {p.key}@{DOMAIN}  {p.role}")
        return 0


def seed_load(args: argparse.Namespace) -> int:
    """Create the bulk load-test tenant (development and test only)."""

    from school_api.core.config import get_settings
    from school_api.dev_seed import SEED_PASSWORD_ENV
    from school_api.load_seed import LoadShape
    from school_api.load_seed import seed_load as run

    settings = get_settings()
    if settings.environment not in ("development", "test"):
        print("seed-load refuses to run outside development/test.")
        return 1
    password = _read_password(SEED_PASSWORD_ENV)
    shape = LoadShape(
        schools=args.schools,
        classes_per_school=args.classes,
        students_per_class=args.students,
        attendance_days=args.days,
        notifications_per_student=args.notifications,
        assignments_per_teaching=args.assignments,
    )
    out = Path(args.fixture)
    if out.exists():
        print(f"{out} already exists; refusing to overwrite it.")
        return 1
    with get_sessionmaker()() as db:
        try:
            fixture = run(db, settings, password, shape)
        except (RuntimeError, ValueError) as exc:
            print(str(exc))
            return 1
        db.commit()
    out.write_text(json.dumps(fixture.as_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Seeded tenant load-test ({fixture.tenant_id}); fixture written to {out}.")
    for name, n in fixture.counts.items():
        print(f"  {name}: {n}")
    return 0


ROLE_NAME_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def grant_app_role(role: str) -> int:
    """Give the runtime role table access, after migrations, as the schema owner.

    The role itself is created by the operator (see deploy/postgres/init) and must not be a
    superuser or bypass row-level security, otherwise tenant isolation in the database is off.
    """
    if not ROLE_NAME_RE.match(role):
        print("Invalid role name.")
        return 1
    with get_sessionmaker()() as db:
        row = db.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = :r"), {"r": role}
        ).first()
        if row is None:
            print(f"Role {role} does not exist; create it first.")
            return 1
        if row.rolsuper or row.rolbypassrls:
            print(f"Role {role} is a superuser or bypasses RLS; refusing.")
            return 1
        ident = db.get_bind().dialect.identifier_preparer.quote(role)
        db.execute(text(f"GRANT USAGE ON SCHEMA public TO {ident}"))
        db.execute(
            text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {ident}")
        )
        db.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {ident}"))
        db.commit()
    print(f"Granted table access to {role}.")
    return 0


def openapi_document() -> str:
    """The committed API contract (docs/api/openapi.json); a test keeps it in sync."""
    from school_api.main import create_app

    return json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def serve(host: str, port: int, workers: int | None) -> int:
    """Run the API with uvicorn, as the production image does (one process per CPU core).

    With more than one process, request metrics go to files in the multiprocess directory
    (emptied here, so counters from an earlier run are not added in) and GET /metrics adds
    them up. Replaces this process with uvicorn, so signals reach it directly.
    """
    import shutil

    from school_api.core.config import get_settings

    settings = get_settings()
    n = workers if workers is not None else settings.api_workers
    if n < 1:
        print("--workers must be 1 or more.")
        return 1
    if n > 1:
        mp = Path(settings.metrics_multiproc_dir)
        try:
            if mp.exists():
                shutil.rmtree(mp)
            mp.mkdir(parents=True, mode=0o700)
        except OSError as exc:
            print(f"Cannot prepare the metrics directory {mp}: {exc.strerror}")
            return 1
        os.environ["PROMETHEUS_MULTIPROC_DIR"] = str(mp)
    argv = [
        "uvicorn",
        "school_api.asgi:app",
        "--host",
        host,
        "--port",
        str(port),
        # FORWARDED_ALLOW_IPS must list only the edge / web tier, or client IPs can be spoofed.
        "--proxy-headers",
        # The app logs each request itself, by route template (core/middleware.py).
        "--no-access-log",
        "--timeout-graceful-shutdown",
        "20",
        "--workers",
        str(n),
    ]
    sys.stdout.flush()
    os.execvp(argv[0], argv)  # noqa: S606  # fixed program, arguments built above
    return 1  # pragma: no cover  # execvp does not return


def run_worker(once: bool = False) -> int:
    """Runs as the application role, like the API: RLS applies to every job's work."""
    import signal
    import threading

    from school_api.core.config import get_settings
    from school_api.core.logging import configure_logging
    from school_api.modules.adaptive import service as _adaptive  # noqa: F401  # registers handlers
    from school_api.modules.ai import rag as _rag  # noqa: F401  # registers handlers
    from school_api.modules.ai import service as _ai  # noqa: F401  # registers handlers
    from school_api.modules.imports import service as _imports  # noqa: F401  # registers handlers
    from school_api.modules.jobs import service as jobs
    from school_api.modules.lms import service as _lms  # noqa: F401  # registers handlers
    from school_api.modules.notifications import broadcasts as _broadcasts  # noqa: F401
    from school_api.modules.notifications import events
    from school_api.modules.privacy import service as _privacy  # registers handlers

    # The worker logs the same JSON lines as the API, so one log pipeline reads both.
    configure_logging(get_settings().log_level)
    make_session = get_sessionmaker()
    if once:
        print(f"Ran {jobs.run_pending(make_session)} job(s).")
        return 0
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    settings = get_settings()

    def sweeper() -> None:
        # Timed notifications (due soon, results, alerts, weekly reports). Several workers may
        # run this loop: an advisory lock lets one of them sweep at a time.
        while not stop.wait(settings.notify_sweep_interval_seconds):
            try:
                events.sweep(make_session, settings)
            except Exception:
                logging.getLogger("school_api.notifications").exception("sweep_loop_error")

    threading.Thread(target=sweeper, name="notification-sweep", daemon=True).start()

    def billing_sweeper() -> None:
        # Renewals, past due and suspension (phase 12). Only on a SaaS server.
        from school_api.modules.billing import service as billing

        while not stop.wait(settings.billing_sweep_interval_seconds):
            try:
                billing.sweep(make_session)
            except Exception:
                logging.getLogger("school_api.billing").exception("billing_sweep_loop_error")

    if settings.billing_mode == "saas" and settings.billing_sweep_interval_seconds > 0:
        threading.Thread(target=billing_sweeper, name="billing-sweep", daemon=True).start()

    def recording_purger() -> None:
        # Class recordings past their retention date (privacy): first pass a minute after start.
        from school_api.modules.live import service as live

        wait = min(60, settings.live_recording_purge_interval_seconds)
        while not stop.wait(wait):
            wait = settings.live_recording_purge_interval_seconds
            try:
                live.purge_all(make_session, settings)
            except Exception:
                logging.getLogger("school_api.live").exception("recording_purge_loop_error")

    if settings.live_recording_purge_interval_seconds > 0:
        threading.Thread(target=recording_purger, name="recording-purge", daemon=True).start()

    def recording_syncer() -> None:
        # Recordings whose webhook was lost or whose stop failed must not stay open forever.
        from school_api.modules.live import service as live
        from school_api.modules.live.provider import provider_for

        while not stop.wait(settings.live_recording_sync_interval_seconds):
            try:
                provider = provider_for(settings)
                if provider is not None:
                    live.sync_recordings(make_session, settings, provider)
            except Exception:
                logging.getLogger("school_api.live").exception("recording_sync_loop_error")

    if settings.live_recording_sync_interval_seconds > 0:
        threading.Thread(target=recording_syncer, name="recording-sync", daemon=True).start()

    def retention_purger() -> None:
        # Data kept only for a while (REM-014, D-109): first pass five minutes after start.
        wait = min(300, settings.retention_purge_interval_seconds)
        while not stop.wait(wait):
            wait = settings.retention_purge_interval_seconds
            try:
                _privacy.purge_all(make_session, settings)
            except Exception:
                logging.getLogger("school_api.privacy").exception("retention_purge_loop_error")

    if settings.retention_purge_interval_seconds > 0:
        threading.Thread(target=retention_purger, name="retention-purge", daemon=True).start()
    beat = Path(settings.worker_heartbeat_file) if settings.worker_heartbeat_file else None
    jobs.run_forever(make_session, stop, heartbeat=beat)
    return 0


def worker_health(max_age_seconds: int) -> int:
    """Exit 0 when this container's worker reached the database within max_age_seconds."""
    from school_api.core.config import get_settings

    path = get_settings().worker_heartbeat_file
    if not path:
        print("worker: SCHOOL_WORKER_HEARTBEAT_FILE is not set", file=sys.stderr)
        return 1
    beat = Path(path)
    try:
        age = time.time() - beat.stat().st_mtime
    except OSError:
        print("worker: no heartbeat yet", file=sys.stderr)
        return 1
    if age > max_age_seconds:
        print(f"worker: last heartbeat {int(age)} s ago", file=sys.stderr)
        return 1
    return 0


def storage_init(wait_seconds: float = 60.0) -> int:
    """Create the content bucket if it does not exist (idempotent; run at deploy time).

    A store that has just started can answer on its S3 port before it can create a bucket
    (SeaweedFS registers its filer a few seconds later), so a failed attempt is retried for up
    to ``wait_seconds``. Storage that is not configured at all fails at once.
    """
    from school_api.core.config import get_settings
    from school_api.core.storage import StorageUnavailableError, get_store, storage_configured

    settings = get_settings()
    if not storage_configured(settings):
        print("Object storage is not configured or not reachable.", file=sys.stderr)
        return 1
    store = get_store(settings)
    deadline = time.monotonic() + max(wait_seconds, 0.0)
    delay = 1.0
    while True:
        try:
            store.ensure_bucket()
            break
        except StorageUnavailableError as exc:
            if time.monotonic() + delay > deadline:
                # The kind of failure, not its text: that can carry the endpoint and key id.
                cause = type(exc.__cause__).__name__ if exc.__cause__ else "unknown"
                print(
                    f"Object storage is not configured or not reachable ({cause}).",
                    file=sys.stderr,
                )
                return 1
            time.sleep(delay)
            delay = min(delay * 2, 5.0)
    print(f"Bucket {store.bucket} is ready.")
    return 0


def storage_backup(out: str) -> int:
    """Copy every object of the content bucket under ``out`` with a checksum manifest."""
    from school_api.core.config import get_settings
    from school_api.core.storage import StorageUnavailableError, get_store
    from school_api.core.storage_backup import BackupError, backup_bucket

    try:
        summary = backup_bucket(get_store(get_settings()), Path(out))
    except StorageUnavailableError:
        print("Object storage is not configured or not reachable.", file=sys.stderr)
        return 1
    except BackupError as exc:
        print(f"Backup refused: {exc}", file=sys.stderr)
        return 1
    print(f"Copied {summary.objects} object(s), {summary.bytes} bytes.")
    return 0


def storage_restore(src: str, verify_only: bool) -> int:
    """Check a copy against its manifest and, unless asked only to check, upload it."""
    from school_api.core.config import get_settings
    from school_api.core.storage import StorageUnavailableError, get_store
    from school_api.core.storage_backup import BackupError, restore_bucket, verify_backup

    try:
        if verify_only:
            summary = verify_backup(Path(src))
        else:
            summary = restore_bucket(get_store(get_settings()), Path(src))
    except StorageUnavailableError:
        print("Object storage is not configured or not reachable.", file=sys.stderr)
        return 1
    except BackupError as exc:
        print(f"Restore refused: {exc}", file=sys.stderr)
        return 1
    verb = "Checked" if verify_only else "Restored"
    print(f"{verb} {summary.objects} object(s), {summary.bytes} bytes.")
    return 0


def purge_recordings() -> int:
    """Delete class recordings past their retention date (the worker also runs it on a timer)."""
    from school_api.core.config import get_settings
    from school_api.modules.live.service import purge_all

    total = purge_all(get_sessionmaker(), get_settings())
    if total is None:
        print("Another worker is purging recordings now.")
        return 0
    print(f"Purged {total} recording(s).")
    return 0


def purge_retention() -> int:
    """Delete what the retention policy keeps only for a while (the worker runs it on a timer).
    Prints counts per kind of data, never the data."""
    from school_api.modules.privacy.service import purge_all

    counts = purge_all(get_sessionmaker())
    if counts is None:
        print("Another worker is running the retention pass now.")
        return 0
    if not counts:
        print("Nothing was past its retention period.")
    for kind, n in sorted(counts.items()):
        print(f"{kind}: {n}")
    return 0


def notifications_sweep() -> int:
    """One pass of the timed notifications (the worker also runs it on a timer)."""
    from school_api.modules.notifications import events

    sent = events.sweep(get_sessionmaker())
    if sent is None:
        print("Another worker is sweeping; nothing done.")
        return 0
    print(f"Queued {sent} notification(s).")
    return 0


def billing_sweep() -> int:
    """Move every subscription forward once (the worker also runs it on a timer)."""
    from school_api.modules.billing import service as billing

    counts = billing.sweep(get_sessionmaker())
    if counts is None:
        print("Another worker is sweeping; nothing done.")
        return 0
    print(", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "Nothing to do.")
    return 0


def vapid_keygen() -> str:
    """A fresh P-256 key for Web Push, in PEM. Printed once; store it in the secret manager."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="school-api")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("bootstrap-admin", help="Create the first platform super admin")
    b.add_argument("--email", required=True)
    b.add_argument("--display-name", required=True)
    rc = sub.add_parser(
        "reset-credentials",
        help="Set a one-time password for a locked-out user (from SCHOOL_RESET_PASSWORD)",
    )
    rc.add_argument("--email", required=True)
    rc.add_argument("--clear-mfa", action="store_true", help="Also turn the user's MFA off")
    sub.add_parser("openapi", help="Print the OpenAPI document")
    g = sub.add_parser("grant-app-role", help="Grant the runtime DB role access (run as owner)")
    g.add_argument("--role", required=True)
    sub.add_parser("seed-dev", help="Create fake demo data (development/test only)")
    sl = sub.add_parser("seed-load", help="Create bulk fake data for load tests (dev/test only)")
    sl.add_argument("--fixture", required=True, help="New JSON file for ids and emails")
    sl.add_argument("--schools", type=int, default=2)
    sl.add_argument("--classes", type=int, default=10, help="Classes per school")
    sl.add_argument("--students", type=int, default=30, help="Students per class")
    sl.add_argument("--days", type=int, default=40, help="School days of attendance")
    sl.add_argument("--notifications", type=int, default=20, help="Per student")
    sl.add_argument("--assignments", type=int, default=5, help="Per class and subject")
    si = sub.add_parser("storage-init", help="Create the content bucket if it is missing")
    si.add_argument(
        "--wait", type=float, default=60.0, help="Seconds to wait for a store that is starting"
    )
    sb = sub.add_parser("storage-backup", help="Copy the content bucket to a directory")
    sb.add_argument("--out", required=True, help="Empty directory to write the copy to")
    sr = sub.add_parser("storage-restore", help="Upload a copy made by storage-backup")
    sr.add_argument("--from", dest="src", required=True, help="Directory of the copy")
    sr.add_argument("--verify-only", action="store_true", help="Only check the checksums")
    sub.add_parser("purge-recordings", help="Delete class recordings past their retention")
    sub.add_parser("purge-retention", help="Delete data past its retention period (D-109)")
    sub.add_parser("notifications-sweep", help="Queue the timed notifications once")
    sub.add_parser("billing-sweep", help="Renew, mark past due and suspend subscriptions once")
    sub.add_parser("vapid-keygen", help="Print a new Web Push (VAPID) private key in PEM")
    sv = sub.add_parser("serve", help="Run the API with uvicorn (production entry point)")
    sv.add_argument("--host", default="0.0.0.0")  # noqa: S104  # inside its container
    sv.add_argument("--port", type=int, default=8000)
    sv.add_argument("--workers", type=int, default=None, help="Default: SCHOOL_API_WORKERS")
    w = sub.add_parser("worker", help="Run background jobs and timed notifications until stopped")
    w.add_argument("--once", action="store_true", help="Run what is pending, then exit")
    wh = sub.add_parser("worker-health", help="Exit 0 if this container's worker is alive")
    wh.add_argument("--max-age", type=int, default=300, help="Seconds since the last heartbeat")
    args = parser.parse_args(argv)
    if args.command == "serve":
        return serve(args.host, args.port, args.workers)
    if args.command == "worker":
        return run_worker(once=args.once)
    if args.command == "worker-health":
        return worker_health(args.max_age)
    if args.command == "bootstrap-admin":
        return bootstrap_admin(args.email, args.display_name)
    if args.command == "reset-credentials":
        return reset_credentials(args.email, args.clear_mfa)
    if args.command == "grant-app-role":
        return grant_app_role(args.role)
    if args.command == "storage-init":
        return storage_init(args.wait)
    if args.command == "storage-backup":
        return storage_backup(args.out)
    if args.command == "storage-restore":
        return storage_restore(args.src, args.verify_only)
    if args.command == "purge-recordings":
        return purge_recordings()
    if args.command == "purge-retention":
        return purge_retention()
    if args.command == "notifications-sweep":
        return notifications_sweep()
    if args.command == "billing-sweep":
        return billing_sweep()
    if args.command == "seed-dev":
        return seed_dev()
    if args.command == "seed-load":
        return seed_load(args)
    if args.command == "vapid-keygen":
        sys.stdout.write(vapid_keygen())
        return 0
    if args.command == "openapi":
        sys.stdout.write(openapi_document())
        return 0
    return 2  # pragma: no cover


if __name__ == "__main__":
    raise SystemExit(main())
