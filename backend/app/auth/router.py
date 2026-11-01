from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth import service
from app.auth.deps import (
    SESSION_COOKIE,
    clear_session_cookie,
    current_user,
    set_session_cookie,
)
from app.auth.models import User
from app.auth.passwords import verify_password
from app.auth.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    Me,
    Message,
    RecoveryEmailUpdate,
    ResetPasswordRequest,
)
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.mail.sender import MailConfig, Mailer, MailError, get_mail_config, get_mailer

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(
    body: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Me:
    try:
        user = service.authenticate(db, body.username, body.password)
    except service.LoginError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password") from None
    except service.AccountLocked as locked:
        minutes = max(1, ceil((locked.until - clock.utcnow()).total_seconds() / 60))
        raise HTTPException(
            status.HTTP_423_LOCKED,
            f"Too many wrong attempts. Try again in {minutes} minute(s).",
        ) from None
    token = service.create_session(db, user, settings.session_days)
    audit.record(db, "auth.login")
    db.commit()
    set_session_cookie(response, token, settings)
    return Me.model_validate(user)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Message:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        service.end_session(db, token)
        db.commit()
    clear_session_cookie(response)
    return Message(message="Logged out")


@router.get("/me")
def me(user: User = Depends(current_user)) -> Me:
    return Me.model_validate(user)


SAME_PASSWORD = "The new password is the same as your current password. Choose a different one."


@router.post("/forgot-password")
def forgot_password(
    body: ForgotPasswordRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    mailer: Mailer = Depends(get_mailer),
    config: MailConfig | None = Depends(get_mail_config),
) -> Message:
    if config is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Email is not set up yet, so a reset link can't be sent. "
            "Reset the password on the office computer with reset-password.bat.",
        )
    try:
        sent_to = service.request_password_reset(db, body.identifier, mailer, settings.app_base_url)
    except service.UnknownIdentifier:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No account has that username or recovery email. Check the spelling and try again.",
        ) from None
    except service.TooManyResetEmails:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"{service.MAX_RESET_EMAILS_PER_HOUR} reset emails were already sent in the last hour. "
            "Use the newest one, or try again later.",
        ) from None
    except MailError:
        db.rollback()
        audit.record(db, "auth.password_reset_email_failed")
        db.commit()
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The email could not be sent. Check the internet connection and the Gmail settings.",
        ) from None
    return Message(message=f"A reset link was sent to {sent_to}.")


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)) -> Message:
    try:
        service.reset_password(db, body.token, body.new_password)
    except service.InvalidResetToken:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This reset link is invalid or has expired. Ask for a new one.",
        ) from None
    except service.SamePassword:
        raise HTTPException(status.HTTP_409_CONFLICT, SAME_PASSWORD) from None
    return Message(message="Password changed. You can log in now.")


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Message:
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    try:
        service.set_password(db, user, body.new_password)
    except service.SamePassword:
        raise HTTPException(status.HTTP_409_CONFLICT, SAME_PASSWORD) from None
    service.end_other_sessions(db, user, keep_token=request.cookies.get(SESSION_COOKIE))
    audit.record(db, "auth.password_changed")
    db.commit()
    return Message(message="Password changed")


@router.put("/recovery-email")
def update_recovery_email(
    body: RecoveryEmailUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Me:
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    user.recovery_email = str(body.recovery_email)
    audit.record(db, "auth.recovery_email_changed")
    db.commit()
    return Me.model_validate(user)
