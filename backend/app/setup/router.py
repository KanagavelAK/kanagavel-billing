"""First-run setup: create the login and the business details (only once)."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth import service as auth
from app.auth.deps import set_session_cookie
from app.auth.models import User
from app.auth.passwords import hash_password
from app.auth.schemas import Me, NewPassword, Username
from app.business.models import BusinessProfile
from app.business.schemas import BusinessProfileIn
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.mail.sender import MailConfig, get_mail_config

router = APIRouter(prefix="/api/setup", tags=["setup"])


class SetupStatus(BaseModel):
    setup_required: bool
    email_configured: bool
    business_name: str  # shown on the login screen; "" until setup is done


class SetupRequest(BaseModel):
    username: Username
    password: NewPassword
    recovery_email: EmailStr
    business: BusinessProfileIn


@router.get("/status")
def setup_status(
    db: Session = Depends(get_db), config: MailConfig | None = Depends(get_mail_config)
) -> SetupStatus:
    business = db.get(BusinessProfile, 1)
    return SetupStatus(
        setup_required=auth.get_user(db) is None,
        email_configured=config is not None,
        business_name=business.name if business else "",
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def complete_setup(
    body: SetupRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Me:
    already_done = HTTPException(status.HTTP_409_CONFLICT, "Setup is already done")
    if auth.get_user(db) is not None:
        raise already_done
    now = clock.utcnow()
    user = User(
        id=1,
        username=body.username,
        password_hash=hash_password(body.password),
        recovery_email=str(body.recovery_email),
        password_changed_at=now,
        created_at=now,
    )
    profile = BusinessProfile(id=1, updated_at=now, **body.business.model_dump())
    db.add_all([user, profile])
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise already_done from None
    token = auth.create_session(db, user, settings.session_days)
    audit.record(db, "setup.completed", username=user.username)
    db.commit()
    set_session_cookie(response, token, settings)
    return Me.model_validate(user)
