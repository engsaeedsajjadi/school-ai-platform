"""Integration tests run against real PostgreSQL and Redis (see docs/operations/LOCAL_SETUP.md)."""

import os
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

# The admin URL owns the schema and runs migrations and fixtures (like a DBA). The app runs as
# a separate, non-superuser role, so PostgreSQL row-level security applies to every app query.
ADMIN_URL = os.environ.get(
    "SCHOOL_TEST_ADMIN_DATABASE_URL",
    os.environ.get(
        "SCHOOL_DATABASE_URL",
        "postgresql+psycopg://school:school_dev_only@localhost:5432/school_test",
    ),
)
APP_ROLE, APP_PASSWORD = "school_app_test", "school_app_test_only"
os.environ["SCHOOL_DATABASE_URL"] = (
    make_url(ADMIN_URL)
    .set(username=APP_ROLE, password=APP_PASSWORD)
    .render_as_string(hide_password=False)
)
# base64 of "0123456789abcdef0123456789abcdef": a public test value, never a real key.
os.environ.setdefault(
    "SCHOOL_DATA_ENCRYPTION_KEY",
    "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",  # gitleaks:allow
)
os.environ.setdefault("SCHOOL_REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("SCHOOL_JWT_SECRET", "test-only-secret-not-for-production-000000")
os.environ.setdefault("SCHOOL_ENVIRONMENT", "test")
os.environ.setdefault("SCHOOL_COOKIE_SECURE", "false")
# The suite sends thousands of requests from one test client within a minute, so the
# API-wide ceiling is off here; tests/test_api_rate_limit.py turns it on and checks it.
os.environ.setdefault("SCHOOL_API_RATE_LIMIT_PER_MINUTE", "0")
os.environ.setdefault("SCHOOL_API_RATE_LIMIT_ANONYMOUS_PER_MINUTE", "0")

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from school_api.core.redis import get_redis
from school_api.core.security import hash_password
from school_api.db.session import get_engine
from school_api.main import create_app
from school_api.modules.identity.models import User
from school_api.modules.tenancy.models import (
    REGION_SCOPED_ROLES,
    SCHOOL_SCOPED_ROLES,
    Membership,
    Organization,
    Region,
    School,
    Tenant,
)

API_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "correct-horse-battery-staple"
TABLES = (
    "billing_events, payments, invoices, invoice_counters, subscriptions, cost_entries, "
    "lead_requests, feedback_entries, platform_settings, plans, "
    "review_logs, review_items, learning_recommendations, learner_profiles, learner_mastery, "
    "unit_prerequisites, "
    "ai_cache, ai_messages, ai_conversations, ai_drafts, ai_requests, "
    "knowledge_chunks, knowledge_sources, ai_policies, "
    "school_transfers, brandings, safety_reports, counseling_notes, "
    "conversation_messages, conversations, guardian_link_requests, attendance_records, "
    "notification_deliveries, notifications, notification_preferences, push_subscriptions, "
    "push_devices, "
    "notification_broadcasts, notification_templates, "
    "live_guests, live_guest_invites, live_files, "
    "live_whiteboard_ops, live_hand_raises, live_poll_votes, live_poll_options, live_polls, "
    "live_messages, live_recordings, live_session_consents, live_session_events, "
    "live_participants, live_rooms, live_sessions, "
    "exam_score_events, exam_answers, exam_attempts, exam_questions, exams, questions, "
    "question_images, question_categories, question_banks, "
    "grade_events, grade_criterion_scores, grades, submission_files, submission_versions, "
    "submissions, assignment_attachments, assignment_group_members, assignment_groups, "
    "assignment_students, assignments, rubric_criteria, rubrics, "
    "sync_operations, content_notes, content_progress, content_downloads, learning_path_items, "
    "learning_paths, content_audiences, content_versions, contents, "
    "curriculum_units, courses, holidays, schedule_entries, schedules, "
    "student_profiles, teacher_profiles, import_rows, import_batches, background_jobs, "
    "teacher_assignments, enrollments, classrooms, subjects, fields, grade_levels, terms, "
    "academic_years, support_access_grants, consent_records, guardian_student_relations, "
    "data_erasure_requests, memberships, schools, regions, password_reset_tokens, auth_sessions, "
    "audit_events, "
    "tenants, organizations, users"
)
admin_engine: Engine = create_engine(ADMIN_URL)
AdminSession = sessionmaker(bind=admin_engine, expire_on_commit=False)


def alembic_config() -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = ADMIN_URL
    return cfg


def _ensure_app_role() -> None:
    with admin_engine.begin() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP_ROLE}
        ).scalar()
        if not exists:
            # Constant, test-only credentials: DDL cannot take bind parameters.
            conn.execute(
                text(
                    f"CREATE ROLE {APP_ROLE} LOGIN NOSUPERUSER NOBYPASSRLS "
                    f"PASSWORD '{APP_PASSWORD}'"
                )
            )
        conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
        conn.execute(
            text(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}"
            )
        )


@pytest.fixture(scope="session", autouse=True)
def _migrated_db() -> Iterator[None]:
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    _ensure_app_role()
    yield
    get_engine().dispose()
    admin_engine.dispose()


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    yield
    for attempt in range(5):
        try:
            _truncate_all()
            break
        except OperationalError as e:
            # With a real media server, a last webhook may still be writing: PostgreSQL then
            # ends one of the two, sometimes this one. Nothing was cleaned, so do it again.
            if attempt == 4 or not isinstance(e.orig, psycopg.errors.DeadlockDetected):
                raise
            time.sleep(0.5)
    get_redis().flushdb()


def _truncate_all() -> None:
    with admin_engine.begin() as conn:
        # The append-only trigger is lifted only for test cleanup, by the table owner.
        append_only = (
            "audit_events",
            "consent_records",
            "grade_events",
            "exam_score_events",
            "live_session_events",
            "live_session_consents",
        )
        for table in append_only:
            conn.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER {table}_no_truncate"))
        conn.execute(text(f"TRUNCATE {TABLES} CASCADE"))
        for table in append_only:
            conn.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER {table}_no_truncate"))


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def db() -> Iterator[Session]:
    """Fixture/assertion session as the schema owner (superuser): bypasses RLS on purpose."""
    with AdminSession() as s:
        yield s


@dataclass
class World:
    """Two isolated tenants with users in several roles, plus a platform admin."""

    platform_admin: User
    tenant_a: Tenant
    tenant_b: Tenant
    owner_a: User
    teacher_a: User
    student_a: User
    owner_b: User
    outsider: User


def make_user(
    db: Session, email: str, platform_role: str | None = None, active: bool = True
) -> User:
    u = User(
        email=email,
        display_name=email.split("@")[0],
        password_hash=hash_password(PASSWORD),
        platform_role=platform_role,
        is_active=active,
    )
    db.add(u)
    db.flush()
    return u


def make_tenant(db: Session, slug: str) -> Tenant:
    org = Organization(name=f"Org {slug}")
    db.add(org)
    db.flush()
    t = Tenant(organization_id=org.id, name=f"Tenant {slug}", slug=slug)
    db.add(t)
    db.flush()
    db.add(School(tenant_id=t.id, name=f"School {slug}", code="main"))
    db.flush()
    return t


def main_school(db: Session, tenant: Tenant) -> School:
    return db.scalars(
        select(School).where(School.tenant_id == tenant.id, School.code == "main")
    ).one()


def make_school(db: Session, tenant: Tenant, code: str) -> School:
    s = School(tenant_id=tenant.id, name=f"School {code}", code=code)
    db.add(s)
    db.flush()
    return s


def make_region(
    db: Session, tenant: Tenant, code: str, kind: str = "province", parent: Region | None = None
) -> Region:
    r = Region(
        tenant_id=tenant.id,
        kind=kind,
        name=f"Region {code}",
        code=code,
        parent_id=parent.id if parent else None,
    )
    db.add(r)
    db.flush()
    return r


def grant(
    db: Session,
    user: User,
    tenant: Tenant,
    role: str,
    school: School | None = None,
    region: Region | None = None,
) -> Membership:
    if school is None and role in SCHOOL_SCOPED_ROLES:
        school = main_school(db, tenant)
    if region is None and role in REGION_SCOPED_ROLES:
        # A region holding the main school, so a regional admin has something in scope.
        region = make_region(db, tenant, f"r-{uuid.uuid4().hex[:8]}")
        main_school(db, tenant).region_id = region.id
    m = Membership(
        tenant_id=tenant.id,
        user_id=user.id,
        role=role,
        school_id=school.id if school else None,
        region_id=region.id if region else None,
    )
    db.add(m)
    db.flush()
    return m


@pytest.fixture
def world(db: Session) -> World:
    admin = make_user(db, "admin@platform.example.com", platform_role="platform_super_admin")
    ta, tb = make_tenant(db, "school-a"), make_tenant(db, "school-b")
    owner_a = make_user(db, "owner@a.example.com")
    teacher_a = make_user(db, "teacher@a.example.com")
    student_a = make_user(db, "student@a.example.com")
    owner_b = make_user(db, "owner@b.example.com")
    outsider = make_user(db, "nobody@x.example.com")
    grant(db, owner_a, ta, "organization_owner")
    grant(db, teacher_a, ta, "teacher")
    grant(db, student_a, ta, "student")
    grant(db, owner_b, tb, "organization_owner")
    db.commit()
    return World(admin, ta, tb, owner_a, teacher_a, student_a, owner_b, outsider)


def login(client: TestClient, email: str, password: str = PASSWORD) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return str(r.json()["access_token"])


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def random_uuid() -> str:
    return str(uuid.uuid4())
