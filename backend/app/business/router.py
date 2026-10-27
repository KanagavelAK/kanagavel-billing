from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.business.models import BusinessProfile
from app.business.schemas import BusinessProfileIn, BusinessProfileOut
from app.core import clock
from app.core.db import get_db

router = APIRouter(prefix="/api/business", tags=["business"], dependencies=[Depends(current_user)])


def _profile(db: Session) -> BusinessProfile:
    profile = db.get(BusinessProfile, 1)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Business details are not set up yet")
    return profile


@router.get("")
def get_business(db: Session = Depends(get_db)) -> BusinessProfileOut:
    return BusinessProfileOut.model_validate(_profile(db))


@router.put("")
def update_business(body: BusinessProfileIn, db: Session = Depends(get_db)) -> BusinessProfileOut:
    profile = _profile(db)
    changed = {}
    for field, value in body.model_dump().items():
        old = getattr(profile, field)
        if old != value:
            changed[field] = [old, value]
            setattr(profile, field, value)
    if changed:
        profile.updated_at = clock.utcnow()
        audit.record(db, "business.updated", entity_type="business_profile", changed=changed)
        db.commit()
    return BusinessProfileOut.model_validate(profile)
