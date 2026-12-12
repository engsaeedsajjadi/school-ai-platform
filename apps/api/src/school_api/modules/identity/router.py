from collections.abc import Callable

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, error_responses, unauthorized
from school_api.core.phone import normalize_phone
from school_api.core.rate_limit import LoginLockedError, LoginRateLimiter
from school_api.core.redis import get_redis
from school_api.core.security import (
    decode_mfa_token,
    hash_password,
    issue_access_token,
    issue_mfa_token,
    verify_password,
)
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.identity import mfa, reset, service
from school_api.modules.identity.deps import (
    Principal,
    get_principal,
    get_principal_allowing_password_change,
)
from school_api.modules.identity.models import AuthSession, User
from school_api.modules.identity.schemas import (
    LoginRequest,
    MfaChallenge,
    MfaVerifyRequest,
    NativeRefreshRequest,
    PasswordChange,
    PasswordResetAccepted,
    PasswordResetConfirm,
    PasswordResetDone,
    PasswordResetRequest,
    TokenResponse,
    TotpConfirm,
    TotpSetup,
    UserOut,
    UserUpdate,
)

router = APIRouter(prefix="/auth", tags=["auth"], responses=error_responses(401, 403, 429, 503))
COOKIE_PATH = "/api/v1/auth"
CSRF_HEADER = "X-Requested-With"
# Sent by the web client only after a retry still met "superseded": see rotate_session.
RECOVER_HEADER = "X-Refresh-Recover"


def get_rate_limiter(settings: Settings = Depends(get_settings)) -> LoginRateLimiter:
    return LoginRateLimiter(get_redis(), settings)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_refresh_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        settings.refresh_cookie_name,
        token,
        max_age=settings.refresh_token_ttl_seconds,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        settings.refresh_cookie_name,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _token_response(
    db: Session, settings: Settings, user: User, session: AuthSession
) -> TokenResponse:
    return TokenResponse(
        access_token=issue_access_token(settings, user.id, session.id),
        expires_in=settings.access_token_ttl_seconds,
        user=service.user_out(db, user),
    )


def _issue(
    db: Session, settings: Settings, response: Response, user: User, issued: service.IssuedSession
) -> TokenResponse:
    """A web session gets its refresh token as a cookie; a native one in the body."""
    out = _token_response(db, settings, user, issued.session)
    if issued.session.client == "native":
        out.refresh_token = issued.refresh_token
        out.refresh_expires_in = settings.refresh_token_ttl_seconds
        response.headers["Cache-Control"] = "no-store"
    else:
        _set_refresh_cookie(response, settings, issued.refresh_token)
    return out


def _require_csrf_header(value: str | None) -> None:
    # Cookie-authenticated endpoints need a custom header: a cross-site form cannot set it,
    # and the API serves no CORS, so a cross-origin script cannot either.
    if value != "fetch":
        raise AppError(403, "csrf_check_failed", f"Missing {CSRF_HEADER}: fetch header")


@router.post("/login", response_model=TokenResponse | MfaChallenge)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
    limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> TokenResponse | MfaChallenge:
    email = service.normalize_email(body.email)
    ip = _client_ip(request)
    try:
        limiter.reserve(email, ip)
    except LoginLockedError as locked:
        if locked.first:  # one audit row per lockout window, not one per blocked guess
            known = service.find_user_by_email(db, email)
            audit.record(
                db,
                "auth.login",
                "denied",
                actor_user_id=known.id if known else None,
                details={"reason": "rate_limited", "scope": locked.scope},
            )
            db.commit()
        raise
    user = service.authenticate(db, email, body.password)
    if user is None:
        known = service.find_user_by_email(db, email)
        audit.record(
            db,
            "auth.login",
            "failure",
            actor_user_id=known.id if known else None,
            details={"reason": "invalid_credentials"},
        )
        db.commit()  # keep the audit row even though the request fails
        raise unauthorized("Invalid email or password")
    limiter.succeeded(email, ip)
    if user.mfa_enabled_at is not None:
        audit.record(db, "auth.login.password_ok", "success", actor_user_id=user.id)
        return MfaChallenge(
            mfa_token=issue_mfa_token(settings, user.id),
            expires_in=settings.mfa_challenge_ttl_seconds,
        )
    issued = service.create_session(
        db, settings, user, request.headers.get("user-agent"), client=body.client
    )
    audit.record(
        db,
        "auth.login",
        "success",
        actor_user_id=user.id,
        target_type="auth_session",
        target_id=issued.session.id,
        details={"client": body.client},
    )
    return _issue(db, settings, response, user, issued)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    x_requested_with: str | None = Header(default=None, alias=CSRF_HEADER),
    x_refresh_recover: str | None = Header(default=None, alias=RECOVER_HEADER),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    _require_csrf_header(x_requested_with)
    token = request.cookies.get(settings.refresh_cookie_name)
    if not token:
        raise unauthorized("No refresh session")
    try:
        issued = service.rotate_session(
            db, token, settings.refresh_race_grace_seconds, recover=x_refresh_recover == "1"
        )
    except service.RefreshError as exc:
        if exc.reason == "superseded":
            # Another tab rotated this session a moment ago; its new cookie is already set
            # in this browser. Keep the session and the cookie; the client retries.
            raise AppError(
                409, "refresh_superseded", "The session was just refreshed; retry"
            ) from None
        if exc.reason in ("reuse_detected", "user_inactive", "wrong_client"):
            audit.record(
                db,
                "auth.refresh",
                "denied",
                actor_user_id=exc.session.user_id if exc.session else None,
                target_type="auth_session",
                target_id=exc.session.id if exc.session else None,
                details={"reason": exc.reason},
            )
        db.commit()  # persist revocation + audit
        _clear_refresh_cookie(response, settings)
        raise AppError(
            401,
            "unauthorized",
            "Refresh session is not valid",
            headers={"set-cookie": response.headers["set-cookie"]},
        ) from None
    user = db.get(User, issued.session.user_id)
    assert user is not None  # noqa: S101  # rotate_session verified it
    if issued.recovered:
        audit.record(
            db,
            "auth.refresh",
            "success",
            actor_user_id=user.id,
            target_type="auth_session",
            target_id=issued.session.id,
            details={"reason": "recovered_superseded"},
        )
    _set_refresh_cookie(response, settings, issued.refresh_token)
    return _token_response(db, settings, user, issued.session)


@router.post("/native/refresh", response_model=TokenResponse)
def native_refresh(
    body: NativeRefreshRequest,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Refresh for the mobile and desktop apps: the token comes in the body, so no cookie and
    no CSRF header are involved. Rotation, reuse detection and the race grace are the same as
    the web path; a web session's token is refused here."""
    try:
        issued = service.rotate_session(
            db, body.refresh_token, settings.refresh_race_grace_seconds, client="native"
        )
    except service.RefreshError as exc:
        if exc.reason == "superseded":
            raise AppError(
                409, "refresh_superseded", "The session was just refreshed; retry"
            ) from None
        if exc.reason in ("reuse_detected", "user_inactive", "wrong_client"):
            audit.record(
                db,
                "auth.refresh",
                "denied",
                actor_user_id=exc.session.user_id if exc.session else None,
                target_type="auth_session",
                target_id=exc.session.id if exc.session else None,
                details={"reason": exc.reason, "client": "native"},
            )
        db.commit()
        raise unauthorized("Refresh session is not valid") from None
    user = db.get(User, issued.session.user_id)
    assert user is not None  # noqa: S101  # rotate_session verified it
    return _issue(db, settings, response, user, issued)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    principal: Principal = Depends(get_principal_allowing_password_change),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> Response:
    session = db.get(AuthSession, principal.session_id)
    if session is not None:
        service.revoke_session(session, "logout")
    audit.record(
        db,
        "auth.logout",
        "success",
        actor_user_id=principal.user.id,
        target_type="auth_session",
        target_id=principal.session_id,
    )
    response.status_code = 204
    _clear_refresh_cookie(response, settings)
    return response


@router.get("/me", response_model=UserOut)
def me(
    principal: Principal = Depends(get_principal_allowing_password_change),
    db: Session = Depends(get_db, scope="function"),
) -> UserOut:
    return service.user_out(db, principal.user)


@router.patch("/me", response_model=UserOut)
def update_me(
    body: UserUpdate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db, scope="function"),
) -> UserOut:
    user = db.get(User, principal.user.id, with_for_update=True)
    assert user is not None  # noqa: S101  # get_principal loaded it
    changed: list[str] = []
    if body.display_name is not None and body.display_name != user.display_name:
        user.display_name = body.display_name
        changed.append("display_name")
    if "phone" in body.model_fields_set:
        phone = None
        if body.phone:
            phone = normalize_phone(body.phone)
            if phone is None:
                raise AppError(
                    422, "validation_error", "Not a valid mobile number", {"field": "phone"}
                )
        if phone != user.phone:
            taken = phone is not None and db.scalar(
                select(User.id).where(User.phone == phone, User.id != user.id)
            )
            if taken:
                raise AppError(
                    409, "conflict", "This number belongs to another account", {"field": "phone"}
                )
            user.phone = phone
            changed.append("phone")
    for field in ("locale", "theme"):
        value = getattr(body, field)
        if value is not None and value != getattr(user, field):
            setattr(user, field, value)
            changed.append(field)
    if changed:
        audit.record(
            db,
            "auth.profile_updated",
            "success",
            actor_user_id=user.id,
            details={"fields": changed},
        )
    return service.user_out(db, user)


def get_mfa_limiter(settings: Settings = Depends(get_settings)) -> mfa.MfaAttemptLimiter:
    return mfa.MfaAttemptLimiter(get_redis(), settings)


@router.post("/password", response_model=UserOut)
def change_password(
    body: PasswordChange,
    principal: Principal = Depends(get_principal_allowing_password_change),
    db: Session = Depends(get_db, scope="function"),
    limiter: mfa.MfaAttemptLimiter = Depends(get_mfa_limiter),
) -> UserOut:
    """Change the password with the current one. Wrong guesses count against the same
    fail-closed per-user limiter as MFA codes, so a stolen access token cannot be used to
    brute-force the password. Every other session of the user is signed out."""
    limiter.reserve(principal.user.id)
    user = db.get(User, principal.user.id, with_for_update=True)
    assert user is not None  # noqa: S101  # get_principal loaded it
    if not verify_password(user.password_hash, body.current_password):
        audit.record(db, "auth.password_changed", "failure", actor_user_id=user.id)
        db.commit()
        raise AppError(422, "invalid_password", "The current password is not correct")
    limiter.succeeded(user.id)
    if verify_password(user.password_hash, body.new_password):
        raise AppError(422, "password_unchanged", "Choose a password you have not used here")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    reset.end_open(db, user.id, "password_changed")
    service.revoke_other_sessions(db, user.id, keep=principal.session_id)
    audit.record(db, "auth.password_changed", "success", actor_user_id=user.id)
    return service.user_out(db, user)


@router.post("/password-reset", response_model=PasswordResetAccepted, status_code=202)
def password_reset_request(
    body: PasswordResetRequest,
    request: Request,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> PasswordResetAccepted:
    """Ask for a one-time reset link by e-mail (REM-014). The answer is the same whether or
    not the address has an account; the e-mail goes out after the response."""
    msg = reset.request(db, settings, body.email, _client_ip(request))
    if msg is not None:
        tasks.add_task(reset.send, settings, msg)
    return PasswordResetAccepted(expires_in_minutes=settings.password_reset_ttl_minutes)


@router.post("/password-reset/confirm", response_model=PasswordResetDone)
def password_reset_confirm(
    body: PasswordResetConfirm,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> PasswordResetDone:
    """Set a new password with the link's token. Every session of the account is signed out;
    the user then signs in, with the second factor if it is on."""
    if not reset.available(settings):
        raise AppError(
            503, "password_reset_unavailable", "Password reset by e-mail is not set up here"
        )
    user = reset.confirm(db, body.token, body.new_password)
    return PasswordResetDone(mfa_required=user.mfa_enabled_at is not None)


@router.post("/mfa/verify", response_model=TokenResponse)
def mfa_verify(
    body: MfaVerifyRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
    limiter: mfa.MfaAttemptLimiter = Depends(get_mfa_limiter),
) -> TokenResponse:
    user_id = decode_mfa_token(settings, body.mfa_token)
    if user_id is None:
        raise unauthorized("The login step has expired. Sign in again.")
    limiter.reserve(user_id)
    user = db.get(User, user_id, with_for_update=True)
    if user is None or not user.is_active or user.mfa_enabled_at is None:
        raise unauthorized("The login step has expired. Sign in again.")
    if not mfa.check_code(settings, user, body.code):
        audit.record(db, "auth.mfa", "failure", actor_user_id=user.id)
        db.commit()
        raise AppError(401, "invalid_code", "The code is not valid")
    limiter.succeeded(user_id)
    issued = service.create_session(
        db, settings, user, request.headers.get("user-agent"), amr="pwd+totp", client=body.client
    )
    audit.record(
        db,
        "auth.login",
        "success",
        actor_user_id=user.id,
        target_type="auth_session",
        target_id=issued.session.id,
        details={"amr": "pwd+totp", "client": body.client},
    )
    return _issue(db, settings, response, user, issued)


@router.post("/mfa/totp/setup", response_model=TotpSetup)
def totp_setup(
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> TotpSetup:
    user = db.get(User, principal.user.id, with_for_update=True)
    assert user is not None  # noqa: S101  # get_principal loaded it
    secret, uri = mfa.start_enrolment(settings, user)
    audit.record(db, "auth.mfa.enrolment_started", "success", actor_user_id=user.id)
    return TotpSetup(secret=secret, otpauth_uri=uri)


def _confirm_factor_change(
    db: Session,
    limiter: mfa.MfaAttemptLimiter,
    user: User,
    password: str,
    code_ok: Callable[[], bool],
    action: str,
) -> None:
    """Shared gate for enabling and disabling TOTP: counts every attempt against the same
    fail-closed per-user limiter as /mfa/verify, and needs the password and a valid code."""
    limiter.reserve(user.id)
    if not verify_password(user.password_hash, password) or not code_ok():
        db.rollback()  # drop any replay-window update from the failed code check
        audit.record(db, action, "failure", actor_user_id=user.id)
        db.commit()
        raise AppError(422, "invalid_password_or_code", "The password or code is not valid")
    limiter.succeeded(user.id)


@router.post("/mfa/totp/enable", response_model=UserOut)
def totp_enable(
    body: TotpConfirm,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
    limiter: mfa.MfaAttemptLimiter = Depends(get_mfa_limiter),
) -> UserOut:
    user = db.get(User, principal.user.id, with_for_update=True)
    assert user is not None  # noqa: S101
    mfa.require_pending_enrolment(user)
    _confirm_factor_change(
        db,
        limiter,
        user,
        body.password,
        lambda: mfa.check_code(settings, user, body.code),
        "auth.mfa.enabled",
    )
    mfa.complete_enrolment(user)
    audit.record(db, "auth.mfa.enabled", "success", actor_user_id=user.id)
    # This request proved both factors afresh (password and code), so the current session
    # may count as pwd+totp; a stolen session without the password cannot get here.
    session = db.get(AuthSession, principal.session_id)
    if session is not None:
        session.amr = "pwd+totp"
    return service.user_out(db, user)


@router.post("/mfa/totp/disable", response_model=UserOut)
def totp_disable(
    body: TotpConfirm,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
    limiter: mfa.MfaAttemptLimiter = Depends(get_mfa_limiter),
) -> UserOut:
    user = db.get(User, principal.user.id, with_for_update=True)
    assert user is not None  # noqa: S101
    mfa.require_enabled(user)
    _confirm_factor_change(
        db,
        limiter,
        user,
        body.password,
        lambda: mfa.check_code(settings, user, body.code),
        "auth.mfa.disabled",
    )
    mfa.remove(user)
    audit.record(db, "auth.mfa.disabled", "success", actor_user_id=user.id)
    return service.user_out(db, user)
