"""Bulk import from Excel: students or teachers (phase 3b, ADR-0012), or a whole school's data
in one workbook (D-112, setup.py).

Upload (request) -> validate (worker) -> review (request) -> commit (worker) -> temporary
passwords downloaded once by the uploader (request). Every step stays inside one tenant and
one school the uploader may staff.
"""

import csv
import io
import secrets
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import openpyxl
import openpyxl.xml
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from school_api.core import crypto
from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.core.phone import normalize_phone
from school_api.core.security import hash_password
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.identity.service import normalize_email
from school_api.modules.imports import setup
from school_api.modules.imports.models import IMPORT_ROLE, ImportBatch, ImportRow
from school_api.modules.jobs import service as jobs
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import Membership
from school_api.modules.tenancy.service import get_school

# openpyxl parses XML with defusedxml when it is installed (entity-expansion attacks).
if not openpyxl.xml.DEFUSEDXML:  # pragma: no cover - guarded by the dependency list
    raise RuntimeError("defusedxml must be installed before openpyxl parses uploads")

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 40 * 1024 * 1024  # zip-bomb guard before openpyxl opens the file
MAX_ROWS = 2000
CREDENTIALS_TTL = timedelta(hours=24)
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Accepted header texts per field (Persian template headers first).
HEADERS: dict[str, tuple[str, ...]] = {
    "display_name": ("نام و نام خانوادگی", "نام", "name", "full name", "display name"),
    "email": ("ایمیل", "پست الکترونیک", "email", "e-mail"),
    "phone": ("تلفن همراه", "موبایل", "شماره موبایل", "phone", "mobile"),
}
TEMPLATE_HEADERS = ("نام و نام خانوادگی", "ایمیل", "تلفن همراه")

# No look-alike characters (0/o, 1/l/i): the password is read off paper.
_PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # noqa: S105  # gitleaks:allow (alphabet)


class FileRejectedError(Exception):
    """The whole file is unusable; the code is shown to the uploader."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# --- Parsing --------------------------------------------------------------------------------


def _check_zip(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
    except zipfile.BadZipFile:
        raise FileRejectedError("not_xlsx") from None
    if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED_BYTES or len(infos) > 500:
        raise FileRejectedError("file_too_large")


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def parse_rows(data: bytes) -> list[tuple[int, dict[str, str]]]:
    """Read the first sheet: a header row, then one person per row (empty rows skipped).

    Each row comes with its worksheet row number, so problems point at the right row even
    when blank rows were skipped.
    """
    _check_zip(data)
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many types for malformed files
        raise FileRejectedError("not_xlsx") from None
    try:
        ws = wb.worksheets[0] if wb.worksheets else None
        if ws is None:
            raise FileRejectedError("empty_file")
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None)
        if header is None:
            raise FileRejectedError("empty_file")
        columns: dict[str, int] = {}
        for index, cell in enumerate(header):
            label = _cell_text(cell).lower()
            for field, names in HEADERS.items():
                if label in {n.lower() for n in names} and field not in columns:
                    columns[field] = index
        if "display_name" not in columns or "email" not in columns:
            raise FileRejectedError("missing_columns")
        out: list[tuple[int, dict[str, str]]] = []
        for number, raw in enumerate(rows, start=2):  # row 1 is the header
            values = {f: _cell_text(raw[i]) if i < len(raw) else "" for f, i in columns.items()}
            if not any(values.values()):
                continue
            out.append((number, values))
            if len(out) > MAX_ROWS:
                raise FileRejectedError("too_many_rows")
        if not out:
            raise FileRejectedError("empty_file")
        return out
    finally:
        wb.close()


def template_workbook(kind: str, *, sample: bool = False) -> bytes:
    if kind == "school_setup":
        return setup.template(sample=sample)
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None  # noqa: S101  # a new workbook has one sheet
    ws.title = "دانش‌آموزان" if kind == "students" else "معلمان"
    ws.sheet_view.rightToLeft = True
    ws.append(list(TEMPLATE_HEADERS))
    for col in ("A", "B", "C"):
        ws.column_dimensions[col].width = 32
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --- Requests -------------------------------------------------------------------------------


def _check_can_import(
    db: Session, access: TenantAccess, kind: str, school_id: uuid.UUID
) -> list[str] | None:
    """Refuse an uploader who may not import this kind here. For a school setup workbook, the
    sheets the uploader may write (at least one)."""
    get_school(db, access.tenant.id, school_id)  # 404 outside this tenant
    if kind == "school_setup":
        sheets = setup.allowed_sheets(access, school_id)
        if not sheets:
            raise forbidden()
        return sheets
    if not access.can_grant(IMPORT_ROLE[kind], school_id):
        raise forbidden()
    return None


def _visible_batch(db: Session, access: TenantAccess, batch_id: uuid.UUID) -> ImportBatch:
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id, ImportBatch.tenant_id == access.tenant.id
        )
    )
    scope = access.scope_for(Permission.TENANT_MEMBERS_MANAGE)
    if batch is None or (scope is not None and batch.school_id not in scope):
        raise not_found("import")
    return batch


def create_batch(
    db: Session,
    access: TenantAccess,
    kind: str,
    school_id: uuid.UUID,
    file_name: str,
    data: bytes,
) -> ImportBatch:
    sheets = _check_can_import(db, access, kind, school_id)
    if len(data) > MAX_FILE_BYTES:
        raise AppError(413, "file_too_large", "The file is larger than 2 MB")
    if not data.startswith(b"PK"):
        raise AppError(422, "not_xlsx", "Upload an .xlsx file")
    batch = ImportBatch(
        tenant_id=access.tenant.id,
        school_id=school_id,
        kind=kind,
        file_name=file_name[:255] or "import.xlsx",
        file_data=data,
        created_by_user_id=access.principal.user.id,
        options={"sheets": sheets} if sheets is not None else None,
    )
    db.add(batch)
    db.flush()
    jobs.enqueue(db, access.tenant.id, "import.validate", {"batch_id": str(batch.id)})
    return batch


def list_batches(db: Session, access: TenantAccess) -> list[ImportBatch]:
    query = (
        select(ImportBatch)
        .where(ImportBatch.tenant_id == access.tenant.id)
        .order_by(ImportBatch.created_at.desc())
        .limit(50)
    )
    scope = access.scope_for(Permission.TENANT_MEMBERS_MANAGE)
    if scope is not None:
        query = query.where(ImportBatch.school_id.in_(scope))
    return list(db.scalars(query).all())


def get_batch(
    db: Session, access: TenantAccess, batch_id: uuid.UUID
) -> tuple[ImportBatch, list[ImportRow]]:
    batch = _visible_batch(db, access, batch_id)
    rows = db.scalars(
        select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.row_number)
    ).all()
    return batch, list(rows)


def request_commit(
    db: Session, settings: Settings, access: TenantAccess, batch_id: uuid.UUID
) -> ImportBatch:
    batch = db.scalar(
        select(ImportBatch)
        .where(ImportBatch.id == _visible_batch(db, access, batch_id).id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert batch is not None  # noqa: S101  # just found
    sheets = _check_can_import(db, access, batch.kind, batch.school_id)
    if sheets is not None:
        # Rights taken away since the upload apply; rights added since do not widen it.
        before = set((batch.options or {}).get("sheets", []))
        batch.options = {**(batch.options or {}), "sheets": [k for k in sheets if k in before]}
    if batch.status != "validated":
        raise AppError(
            409, "conflict", "Only a validated import can be committed", {"field": "status"}
        )
    if settings.data_encryption_key is None:
        # New accounts get temporary passwords, which are only kept encrypted.
        raise AppError(503, "not_configured", "Encryption key is not configured")
    _check_plan(db, settings, batch)
    batch.status = "committing"
    jobs.enqueue(db, access.tenant.id, "import.commit", {"batch_id": str(batch.id)})
    return batch


def _check_plan(db: Session, settings: Settings, batch: ImportBatch) -> None:
    """The plan's student or teacher limit, for the people this import would add."""
    from school_api.modules.billing import entitlements

    role = IMPORT_ROLE.get(batch.kind)
    if role not in ("student", "teacher"):
        return  # a school setup workbook checks the plan row by row
    emails = set(
        db.scalars(
            select(ImportRow.email).where(
                ImportRow.batch_id == batch.id,
                ImportRow.status == "valid",
                ImportRow.email.is_not(None),
            )
        )
    )
    if not emails:
        return
    already = db.scalar(
        select(func.count(func.distinct(Membership.user_id)))
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.tenant_id == batch.tenant_id,
            Membership.role == role,
            Membership.status == "active",
            User.email.in_(emails),
        )
    )
    entitlements.check(
        db,
        batch.tenant_id,
        "students" if role == "student" else "teachers",
        len(emails) - int(already or 0),
        settings,
    )


def take_credentials(
    db: Session, settings: Settings, access: TenantAccess, batch_id: uuid.UUID
) -> str:
    """The new accounts' temporary passwords as CSV, once, for the uploader only."""
    batch = db.scalar(
        select(ImportBatch)
        .where(ImportBatch.id == _visible_batch(db, access, batch_id).id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert batch is not None  # noqa: S101
    if batch.created_by_user_id != access.principal.user.id:
        raise forbidden()
    now = datetime.now(UTC)
    if batch.credentials_enc is None or (
        batch.credentials_expires_at is not None and batch.credentials_expires_at <= now
    ):
        batch.credentials_enc = None
        raise AppError(410, "credentials_gone", "The temporary passwords are no longer available")
    content = crypto.decrypt(settings, batch.credentials_enc, f"import:{batch.id}")
    batch.credentials_enc = None
    batch.credentials_expires_at = None
    return content


# --- Worker handlers ------------------------------------------------------------------------


def _load_for_job(db: Session, payload: dict[str, Any]) -> ImportBatch | None:
    return db.scalar(
        select(ImportBatch)
        .where(ImportBatch.id == uuid.UUID(payload["batch_id"]))
        .with_for_update()
    )


def _existing_members(db: Session, batch: ImportBatch, user_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    if not user_ids:
        return set()
    return set(
        db.scalars(
            select(Membership.user_id).where(
                Membership.tenant_id == batch.tenant_id,
                Membership.role == IMPORT_ROLE[batch.kind],
                # The same role at another school is a different membership to add.
                Membership.school_id == batch.school_id,
                Membership.user_id.in_(user_ids),
            )
        ).all()
    )


def validate_batch(db: Session, payload: dict[str, Any]) -> None:
    batch = _load_for_job(db, payload)
    if batch is None or batch.status != "validating" or batch.file_data is None:
        return  # already handled by an earlier attempt
    db.query(ImportRow).filter(ImportRow.batch_id == batch.id).delete()
    if batch.kind == "school_setup":
        _validate_setup(db, batch)
        return
    try:
        parsed = parse_rows(batch.file_data)
    except FileRejectedError as rejected:
        batch.status = "invalid"
        batch.error = rejected.code
        batch.file_data = None
        return

    emails = [normalize_email(r["email"]) for _, r in parsed if r["email"]]
    users = (
        {u.email: u for u in db.scalars(select(User).where(User.email.in_(emails))).all()}
        if emails
        else {}
    )
    members = _existing_members(db, batch, {u.id for u in users.values()})
    seen_emails: set[str] = set()
    seen_phones: set[str] = set()
    valid = invalid = 0
    for number, values in parsed:
        issues: list[str] = []
        name = " ".join(values["display_name"].split())
        if not name:
            issues.append("name_required")
        elif len(name) > 200:
            issues.append("name_too_long")
        email: str | None = None
        if not values["email"]:
            issues.append("email_required")
        else:
            try:
                email = normalize_email(
                    validate_email(values["email"], check_deliverability=False).normalized
                )
            except EmailNotValidError:
                issues.append("email_invalid")
        if email is not None:
            if email in seen_emails:
                issues.append("email_duplicate_in_file")
            seen_emails.add(email)
        phone: str | None = None
        if values.get("phone"):
            phone = normalize_phone(values["phone"])
            if phone is None:
                issues.append("phone_invalid")
            elif phone in seen_phones:
                issues.append("phone_duplicate_in_file")
            else:
                seen_phones.add(phone)
        existing = users.get(email) if email else None
        status = "invalid" if issues else "valid"
        if not issues and existing is not None:
            if not existing.is_active:
                issues.append("account_disabled")
                status = "invalid"
            elif existing.id in members:
                issues.append("already_member")
                status = "skipped"
            else:
                issues.append("existing_account")
        if not issues and phone is not None:
            owner = db.scalar(select(User.id).where(User.phone == phone))
            if owner is not None:
                issues.append("phone_taken")
                status = "invalid"
        if status == "invalid":
            invalid += 1
        elif status == "valid":
            valid += 1
        db.add(
            ImportRow(
                tenant_id=batch.tenant_id,
                batch_id=batch.id,
                row_number=number,
                display_name=name[:200] or None,
                email=email or (values["email"][:320] or None),
                phone=phone,
                status=status,
                issues=issues,
                user_id=existing.id if existing is not None else None,
            )
        )
    batch.total_rows = len(parsed)
    batch.valid_rows = valid
    batch.invalid_rows = invalid
    batch.status = "validated" if valid > 0 else "invalid"
    batch.error = None if valid > 0 else "no_valid_rows"


def _temporary_password() -> str:
    return "-".join("".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(4)) for _ in range(4))


def commit_batch(db: Session, payload: dict[str, Any]) -> None:
    batch = _load_for_job(db, payload)
    if batch is None or batch.status != "committing":
        return
    settings = get_settings()
    if batch.kind == "school_setup":
        _commit_setup(db, settings, batch)
        return
    role = IMPORT_ROLE[batch.kind]
    rows = db.scalars(
        select(ImportRow)
        .where(ImportRow.batch_id == batch.id, ImportRow.status == "valid")
        .order_by(ImportRow.row_number)
    ).all()
    credentials: list[tuple[str, str, str]] = []
    created = linked = 0
    for row in rows:
        assert row.email is not None and row.display_name is not None  # noqa: S101
        user = db.scalar(select(User).where(User.email == row.email))
        if user is None:
            password = _temporary_password()
            phone_free = row.phone is None or (
                db.scalar(select(User.id).where(User.phone == row.phone)) is None
            )
            user = User(
                email=row.email,
                display_name=row.display_name,
                phone=row.phone if phone_free else None,
                password_hash=hash_password(password),
                must_change_password=True,
            )
            db.add(user)
            db.flush()
            credentials.append((row.display_name, row.email, password))
            row.status = "created"
            created += 1
        else:
            row.status = "linked"
            linked += 1
        row.user_id = user.id
        has_role = db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.tenant_id == batch.tenant_id,
                Membership.user_id == user.id,
                Membership.role == role,
                Membership.school_id == batch.school_id,
            )
        )
        if not has_role:
            db.add(
                Membership(
                    tenant_id=batch.tenant_id, user_id=user.id, role=role, school_id=batch.school_id
                )
            )
        else:
            row.status = "skipped"
            row.issues = [*row.issues, "already_member"]
            linked -= 1
    db.flush()
    if credentials:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["نام و نام خانوادگی", "ایمیل", "رمز موقت"])
        writer.writerows(credentials)
        batch.credentials_enc = crypto.encrypt(settings, buf.getvalue(), f"import:{batch.id}")
        batch.credentials_expires_at = datetime.now(UTC) + CREDENTIALS_TTL
        # Erased at expiry even if nobody downloads them.
        jobs.enqueue(
            db,
            batch.tenant_id,
            "import.purge_credentials",
            {"batch_id": str(batch.id)},
            run_after=batch.credentials_expires_at,
        )
    batch.created_accounts = created
    batch.linked_accounts = linked
    batch.status = "committed"
    batch.file_data = None
    audit.record(
        db,
        "import.committed",
        "success",
        actor_user_id=batch.created_by_user_id,
        tenant_id=batch.tenant_id,
        target_type="import_batch",
        target_id=batch.id,
        details={"kind": batch.kind, "created": created, "linked": linked},
    )


# --- School setup workbook (D-112) -----------------------------------------------------------


def _setup_run(db: Session, batch: ImportBatch, *, dry_run: bool) -> setup.Run:
    school = get_school(db, batch.tenant_id, batch.school_id)

    def make_password() -> tuple[str, str]:
        if dry_run:
            return "", "!dry-run"  # never stored: the dry run is rolled back
        password = _temporary_password()
        return password, hash_password(password)

    return setup.Run(
        db=db,
        school=school,
        actor_id=batch.created_by_user_id,
        dry_run=dry_run,
        allowed=set((batch.options or {}).get("sheets", [])),
        make_password=make_password,
    )


def _count(summary: dict[str, dict[str, int]], sheet: str, status: str) -> None:
    per = summary.setdefault(sheet, {})
    per[status] = per.get(status, 0) + 1


def _validate_setup(db: Session, batch: ImportBatch) -> None:
    """Dry run: import everything inside a savepoint, record each row's result, roll back."""
    assert batch.file_data is not None  # noqa: S101 - checked by the caller
    try:
        _check_zip(batch.file_data)  # zip-bomb guard before openpyxl opens it
        parsed = setup.parse_workbook(batch.file_data)
    except (FileRejectedError, setup.FileProblemError) as problem:
        batch.status, batch.error, batch.file_data = "invalid", problem.code, None
        return
    outer = db.begin_nested()
    results = list(setup.apply(_setup_run(db, batch, dry_run=True), parsed))
    outer.rollback()
    summary: dict[str, dict[str, int]] = {}
    valid = invalid = 0
    for r in results:
        _count(summary, r.row.sheet, r.status)
        valid += r.status == "valid"
        invalid += r.status == "invalid"
        db.add(
            ImportRow(
                tenant_id=batch.tenant_id,
                batch_id=batch.id,
                sheet=r.row.sheet,
                row_number=r.row.number,
                display_name=r.label or None,
                status=r.status,
                issues=r.issues,
                data=setup.preview_data(r.row),
            )
        )
    batch.total_rows = len(results)
    batch.valid_rows = valid
    batch.invalid_rows = invalid
    batch.summary = {"validation": summary}
    batch.status = "validated" if valid > 0 else "invalid"
    batch.error = None if valid > 0 else "no_valid_rows"


def _commit_setup(db: Session, settings: Settings, batch: ImportBatch) -> None:
    assert batch.file_data is not None  # noqa: S101 - kept until the commit
    parsed = setup.parse_workbook(batch.file_data)
    rows = {
        (r.sheet, r.row_number): r
        for r in db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id))
    }
    credentials: list[tuple[str, str, str, str]] = []
    summary: dict[str, dict[str, int]] = {}
    created = linked = 0
    # Rows that failed validation are not tried again; the rest go through the same code.
    todo = [p for p in parsed if (row := rows.get((p.sheet, p.number))) and row.status != "invalid"]
    for result in setup.apply(_setup_run(db, batch, dry_run=False), todo):
        row = rows[(result.row.sheet, result.row.number)]
        row.status, row.issues = result.status, result.issues
        _count(summary, result.row.sheet, result.status)
        outcome = result.outcome
        if outcome is None or outcome.user_id is None:
            continue
        row.user_id = outcome.user_id
        if outcome.new_password:
            created += 1
            user = db.get(User, outcome.user_id)
            assert user is not None  # noqa: S101
            credentials.append(
                (
                    user.display_name,
                    user.email,
                    setup.ROLE_LABELS.get(outcome.role or "", ""),
                    outcome.new_password,
                )
            )
        else:
            linked += 1
    for row in rows.values():
        row.data = None  # the cells were only for the preview
        if row.status == "valid":  # validated but not reached (cannot happen; kept honest)
            row.status = "invalid"
            row.issues = [*row.issues, "not_imported"]
    db.flush()
    if credentials:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["نام و نام خانوادگی", "ایمیل", "نقش", "رمز موقت"])
        writer.writerows(credentials)
        batch.credentials_enc = crypto.encrypt(settings, buf.getvalue(), f"import:{batch.id}")
        batch.credentials_expires_at = datetime.now(UTC) + CREDENTIALS_TTL
        jobs.enqueue(
            db,
            batch.tenant_id,
            "import.purge_credentials",
            {"batch_id": str(batch.id)},
            run_after=batch.credentials_expires_at,
        )
    batch.summary = {**(batch.summary or {}), "commit": summary}
    batch.created_accounts = created
    batch.linked_accounts = linked
    batch.status = "committed"
    batch.file_data = None
    audit.record(
        db,
        "import.committed",
        "success",
        actor_user_id=batch.created_by_user_id,
        tenant_id=batch.tenant_id,
        target_type="import_batch",
        target_id=batch.id,
        details={"kind": batch.kind, "created": created, "linked": linked, "sheets": summary},
    )


def _mark_failed(db: Session, payload: dict[str, Any]) -> None:
    batch = _load_for_job(db, payload)
    if batch is not None and batch.status in ("validating", "committing"):
        batch.status = "failed"
        batch.error = "processing_failed"


def purge_credentials(db: Session, payload: dict[str, Any]) -> None:
    """Erase the encrypted temporary passwords once their download window has passed."""
    batch = _load_for_job(db, payload)
    if batch is None or batch.credentials_enc is None:
        return  # downloaded already, or the batch is gone
    expires = batch.credentials_expires_at
    if expires is not None and expires > datetime.now(UTC):
        jobs.enqueue(db, batch.tenant_id, "import.purge_credentials", payload, run_after=expires)
        return
    batch.credentials_enc = None
    batch.credentials_expires_at = None


def _purge_failed(db: Session, payload: dict[str, Any]) -> None:
    """Nothing to mark: the next download attempt refuses expired passwords anyway."""


jobs.register("import.validate", jobs.JobHandler(validate_batch, _mark_failed))
jobs.register("import.purge_credentials", jobs.JobHandler(purge_credentials, _purge_failed))
jobs.register("import.commit", jobs.JobHandler(commit_batch, _mark_failed))
