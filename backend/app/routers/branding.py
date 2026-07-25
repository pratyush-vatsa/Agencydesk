import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_admin, get_session, SessionContext
from ..notifications import notify_branding_changed

router = APIRouter(prefix="/agency/branding", tags=["branding"])

STORAGE_ROOT = os.environ.get("FILE_STORAGE_ROOT", os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))
MAX_LOGO_BYTES = 3 * 1024 * 1024


class BrandingUpdate(BaseModel):
    brand_name: str | None = None


@router.get("")
def get_branding(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(session.agency_id)
    return {"brand_name": agency.brand_name or agency.name, "logo_url": agency.logo_url}


@router.put("")
def set_brand_name(body: BrandingUpdate, session: SessionContext = Depends(require_agency_admin),
                    db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(session.agency_id)
    agency.brand_name = body.brand_name
    db.commit()
    notify_branding_changed(db, agency_id=session.agency_id, actor_user_id=session.user_id, change_description="name")
    db.commit()
    return {"brand_name": agency.brand_name or agency.name}


@router.post("/logo")
def upload_logo(file: UploadFile = File(...), session: SessionContext = Depends(require_agency_admin),
                 db: Session = Depends(get_db)):
    contents = file.file.read(MAX_LOGO_BYTES + 1)
    if len(contents) > MAX_LOGO_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Logo too large (max 3MB)")
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Logo must be an image file")

    logo_dir = os.path.join(STORAGE_ROOT, session.agency_id, "branding")
    os.makedirs(logo_dir, exist_ok=True)
    stored_name = f"logo_{uuid.uuid4().hex}_{file.filename}"
    with open(os.path.join(logo_dir, stored_name), "wb") as out:
        out.write(contents)

    agency = db.query(models.Agency).get(session.agency_id)
    agency.logo_url = f"/agency/branding/logo/{session.agency_id}/{stored_name}"
    db.commit()
    notify_branding_changed(db, agency_id=session.agency_id, actor_user_id=session.user_id, change_description="logo")
    db.commit()
    return {"logo_url": agency.logo_url}


@router.get("/logo/{agency_id}/{filename}")
def get_logo(agency_id: str, filename: str):
    path = os.path.join(STORAGE_ROOT, agency_id, "branding", filename)
    if not os.path.isfile(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Logo not found")
    return FileResponse(path)


@router.delete("/logo")
def remove_logo(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(session.agency_id)
    agency.logo_url = None
    db.commit()
    notify_branding_changed(db, agency_id=session.agency_id, actor_user_id=session.user_id, change_description="logo (removed)")
    db.commit()
    return {"status": "removed"}
