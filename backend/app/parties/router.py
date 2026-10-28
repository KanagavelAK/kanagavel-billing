"""List / add / edit / delete for companies and suppliers (same API, different tables)."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.core import clock
from app.core.db import get_db
from app.core.text import name_key
from app.parties.models import Company, Supplier
from app.parties.schemas import PartyIn, PartyOut

PartyModel = type[Company] | type[Supplier]


def party_router(model: PartyModel, *, prefix: str, entity: str, label: str) -> APIRouter:
    """``entity`` is used in the audit log ("company"), ``label`` in messages ("Company")."""
    router = APIRouter(
        prefix=prefix, tags=[prefix.rsplit("/", 1)[-1]], dependencies=[Depends(current_user)]
    )

    def get_or_404(db: Session, party_id: int):
        party = db.get(model, party_id)
        if party is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label} not found")
        return party

    def duplicate_name(name: str) -> HTTPException:
        return HTTPException(status.HTTP_409_CONFLICT, f'{label} "{name}" already exists')

    @router.get("")
    def list_parties(db: Session = Depends(get_db)) -> list[PartyOut]:
        return [
            PartyOut.model_validate(p) for p in db.scalars(select(model).order_by(model.name_key))
        ]

    @router.post("", status_code=status.HTTP_201_CREATED)
    def create_party(body: PartyIn, db: Session = Depends(get_db)) -> PartyOut:
        now = clock.utcnow()
        party = model(
            **body.model_dump(), name_key=name_key(body.name), created_at=now, updated_at=now
        )
        db.add(party)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise duplicate_name(body.name) from None
        audit.record(
            db, f"{entity}.created", entity_type=entity, entity_id=str(party.id), name=party.name
        )
        db.commit()
        return PartyOut.model_validate(party)

    @router.get("/{party_id}")
    def get_party(party_id: int, db: Session = Depends(get_db)) -> PartyOut:
        return PartyOut.model_validate(get_or_404(db, party_id))

    @router.put("/{party_id}")
    def update_party(party_id: int, body: PartyIn, db: Session = Depends(get_db)) -> PartyOut:
        party = get_or_404(db, party_id)
        changed = {}
        for field, value in body.model_dump().items():
            if getattr(party, field) != value:
                changed[field] = [getattr(party, field), value]
                setattr(party, field, value)
        if not changed:
            return PartyOut.model_validate(party)
        party.name_key = name_key(body.name)
        party.updated_at = clock.utcnow()
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise duplicate_name(body.name) from None
        audit.record(
            db, f"{entity}.updated", entity_type=entity, entity_id=str(party.id), changed=changed
        )
        db.commit()
        return PartyOut.model_validate(party)

    @router.delete("/{party_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_party(party_id: int, db: Session = Depends(get_db)) -> Response:
        party = get_or_404(db, party_id)
        name = party.name
        db.delete(party)
        try:
            db.flush()
        except IntegrityError:  # bills refer to it
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"{label} has bills, so it can't be deleted"
            ) from None
        audit.record(
            db, f"{entity}.deleted", entity_type=entity, entity_id=str(party_id), name=name
        )
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router


companies_router = party_router(Company, prefix="/api/companies", entity="company", label="Company")
suppliers_router = party_router(
    Supplier, prefix="/api/suppliers", entity="supplier", label="Supplier"
)
