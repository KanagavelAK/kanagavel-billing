"""Login, sessions, lockout and password reset for the single user."""

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.models import PasswordResetToken, User, UserSession
from app.auth.passwords import DUMMY_HASH, hash_password, needs_rehash, verify_password
from app.core import clock
from app.mail.sender import Mailer, OutgoingEmail

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
RESET_TOKEN_MINUTES = 30
MAX_RESET_EMAILS_PER_HOUR = 3


class LoginError(Exception):
    """Wrong username or password."""


class AccountLocked(Exception):
    def __init__(self, until: datetime) -> None:
        super().__init__(until)
        self.until = until


class InvalidResetToken(Exception):
    """Reset link is wrong, already used, or expired."""


class SamePassword(Exception):
    """The new password is the one already in use."""


class UnknownIdentifier(Exception):
    """Neither the username nor the recovery email."""


class TooManyResetEmails(Exception):
    """Already sent the most reset emails allowed this hour."""


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_user(db: Session) -> User | None:
    return db.get(User, 1)


def authenticate(db: Session, username: str, password: str) -> User:
    """Check the login; commits failed-attempt counters itself. Raises on failure."""
    user = get_user(db)
    now = clock.utcnow()
    if user is None or user.username.lower() != username.strip().lower():
        verify_password(DUMMY_HASH, password)
        raise LoginError
    if user.locked_until and user.locked_until > now:
        raise AccountLocked(user.locked_until)
    if not verify_password(user.password_hash, password):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_LOGINS:
            user.failed_login_count = 0
            user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
            audit.record(db, "auth.locked")
            db.commit()
            raise AccountLocked(user.locked_until)
        audit.record(db, "auth.login_failed")
        db.commit()
        raise LoginError
    user.failed_login_count = 0
    user.locked_until = None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


def create_session(db: Session, user: User, days: int) -> str:
    """Start a login session and return its token (for the cookie)."""
    now = clock.utcnow()
    db.execute(delete(UserSession).where(UserSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            token_hash=_hash_token(token),
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(days=days),
        )
    )
    return token


def user_for_session(db: Session, token: str) -> User | None:
    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == _hash_token(token),
            UserSession.expires_at > clock.utcnow(),
        )
    )
    return db.get(User, session.user_id) if session else None


def end_session(db: Session, token: str) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == _hash_token(token)))


def end_other_sessions(db: Session, user: User, keep_token: str | None = None) -> None:
    query = delete(UserSession).where(UserSession.user_id == user.id)
    if keep_token:
        query = query.where(UserSession.token_hash != _hash_token(keep_token))
    db.execute(query)


def is_current_password(user: User, password: str) -> bool:
    return verify_password(user.password_hash, password)


def set_password(db: Session, user: User, new_password: str) -> None:
    """Raises SamePassword if ``new_password`` is the current one."""
    if is_current_password(user, new_password):
        raise SamePassword
    user.password_hash = hash_password(new_password)
    user.password_changed_at = clock.utcnow()
    user.failed_login_count = 0
    user.locked_until = None


def mask_email(email: str) -> str:
    """Enough of the address to recognise it: "kana…ak@gmail.com"."""
    name, _, domain = email.partition("@")
    shown = f"{name[:4]}…{name[-2:]}" if len(name) > 7 else f"{name[:2]}…"
    return f"{shown}@{domain}"


def request_password_reset(db: Session, identifier: str, mailer: Mailer, base_url: str) -> str:
    """Email a reset link if ``identifier`` is the username or recovery email.

    Returns the masked address it went to. Single-user app on the owner's own computer: saying
    plainly when nothing matched helps more than hiding it (decided with the owner).
    """
    user = get_user(db)
    wanted = identifier.strip().lower()
    if user is None or wanted not in {user.username.lower(), user.recovery_email.lower()}:
        audit.record(db, "auth.password_reset_unknown")
        db.commit()
        raise UnknownIdentifier
    now = clock.utcnow()
    recent = db.scalar(
        select(func.count())
        .select_from(PasswordResetToken)
        .where(PasswordResetToken.created_at > now - timedelta(hours=1))
    )
    if recent >= MAX_RESET_EMAILS_PER_HOUR:
        audit.record(db, "auth.password_reset_rate_limited")
        db.commit()
        raise TooManyResetEmails

    token = secrets.token_urlsafe(32)
    db.add(
        PasswordResetToken(
            token_hash=_hash_token(token),
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(minutes=RESET_TOKEN_MINUTES),
        )
    )
    link = f"{base_url.rstrip('/')}/reset-password?token={token}"
    mailer.send(
        OutgoingEmail(
            to=user.recovery_email,
            subject="Reset your Kanagavel Billing password",
            body=(
                f"Hello {user.username},\n\n"
                "Someone asked to reset the password for Kanagavel Billing.\n"
                f"Open this link within {RESET_TOKEN_MINUTES} minutes to choose a new password:\n\n"
                f"{link}\n\n"
                "The link works only once. If you didn't ask for this, ignore this email; "
                "your password stays the same.\n"
            ),
        )
    )
    audit.record(db, "auth.password_reset_requested")
    db.commit()
    return mask_email(user.recovery_email)


def reset_password(db: Session, token: str, new_password: str) -> None:
    now = clock.utcnow()
    reset = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == _hash_token(token),
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
    )
    if reset is None:
        raise InvalidResetToken
    user = db.get(User, reset.user_id)
    set_password(db, user, new_password)
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.id != reset.id
        )
    )
    reset.used_at = now
    end_other_sessions(db, user)
    audit.record(db, "auth.password_reset")
    db.commit()
