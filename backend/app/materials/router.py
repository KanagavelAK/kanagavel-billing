from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import case, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.billing.hsn import check_code, is_valid_code
from app.core import clock
from app.core.db import get_db
from app.core.text import name_key
from app.materials.importing import MaterialRow, UnsupportedFile, rows_from_file, rows_from_text
from app.materials.models import Material

router = APIRouter(
    prefix="/api/materials", tags=["materials"], dependencies=[Depends(current_user)]
)

MAX_UPLOAD_BYTES = 2 * 1024 * 1024


class MaterialIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    hsn_sac: Annotated[str, AfterValidator(check_code)] = ""
    unit: str = Field(default="", max_length=20)


class MaterialOut(MaterialIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hsn_sac: str


class ImportText(BaseModel):
    text: str = Field(max_length=500_000)


class ImportResult(BaseModel):
    added: int
    already_there: int


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("")
def list_materials(
    search: str = "", limit: int | None = None, db: Session = Depends(get_db)
) -> list[MaterialOut]:
    """All materials A–Z, or matches for ``search`` (names starting with it come first)."""
    query = select(Material)
    term = " ".join(search.split())
    if term:
        pattern = _like_escape(term)
        starts = Material.name.ilike(f"{pattern}%", escape="\\")
        query = query.where(Material.name.ilike(f"%{pattern}%", escape="\\")).order_by(
            case((starts, 0), else_=1)
        )
    query = query.order_by(Material.name_key)
    if limit:
        query = query.limit(min(limit, 100))
    return [MaterialOut.model_validate(m) for m in db.scalars(query)]


def _duplicate(name: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, f'Material "{name}" already exists')


@router.post("", status_code=status.HTTP_201_CREATED)
def create_material(body: MaterialIn, db: Session = Depends(get_db)) -> MaterialOut:
    material = Material(
        **body.model_dump(), name_key=name_key(body.name), created_at=clock.utcnow()
    )
    db.add(material)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _duplicate(body.name) from None
    audit.record(db, "material.created", entity_type="material", entity_id=str(material.id))
    db.commit()
    return MaterialOut.model_validate(material)


@router.put("/{material_id}")
def update_material(
    material_id: int, body: MaterialIn, db: Session = Depends(get_db)
) -> MaterialOut:
    material = db.get(Material, material_id)
    if material is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Material not found")
    for field, value in body.model_dump().items():
        setattr(material, field, value)
    material.name_key = name_key(body.name)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _duplicate(body.name) from None
    audit.record(db, "material.updated", entity_type="material", entity_id=str(material.id))
    db.commit()
    return MaterialOut.model_validate(material)


@router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(material_id: int, db: Session = Depends(get_db)) -> Response:
    material = db.get(Material, material_id)
    if material is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Material not found")
    db.delete(material)
    audit.record(db, "material.deleted", entity_type="material", entity_id=str(material_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _import(db: Session, rows: list[MaterialRow], source: str) -> ImportResult:
    existing = set(db.scalars(select(Material.name_key)))
    now = clock.utcnow()
    added = already_there = 0
    for row in rows:
        key = name_key(row.name)
        if key in existing:
            already_there += 1
            continue
        existing.add(key)
        db.add(
            Material(
                name=row.name[:200],
                name_key=key[:200],
                hsn_sac=row.hsn_sac if is_valid_code(row.hsn_sac) else "",
                unit=row.unit[:20],
                created_at=now,
            )
        )
        added += 1
    audit.record(db, "material.imported", source=source, added=added, already_there=already_there)
    db.commit()
    return ImportResult(added=added, already_there=already_there)


@router.post("/import-text")
def import_text(body: ImportText, db: Session = Depends(get_db)) -> ImportResult:
    return _import(db, rows_from_text(body.text), "pasted text")


@router.post("/import-file")
async def import_file(file: UploadFile, db: Session = Depends(get_db)) -> ImportResult:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is too big (max 2 MB)")
    try:
        rows = rows_from_file(file.filename or "", data)
    except UnsupportedFile as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    return _import(db, rows, file.filename or "file")
