from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import require_agency_staff, require_agency_admin, SessionContext

router = APIRouter(prefix="/clients", tags=["clients"])


def _get_client_or_404(db: Session, session: SessionContext, client_id: str) -> models.Client:
    client = (
        db.query(models.Client)
        .filter(models.Client.id == client_id, models.Client.agency_id == session.agency_id)
        .first()
    )
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")
    return client


@router.get("", response_model=list[schemas.ClientOut])
def list_clients(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    return db.query(models.Client).filter(models.Client.agency_id == session.agency_id).all()


@router.post("", response_model=schemas.ClientOut)
def create_client(body: schemas.ClientCreate, session: SessionContext = Depends(require_agency_staff),
                   db: Session = Depends(get_db)):
    client = models.Client(agency_id=session.agency_id, name=body.name, website=body.website,
                            contact_email=body.contact_email, contact_phone=body.contact_phone,
                            notes=body.notes)
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


@router.patch("/{client_id}", response_model=schemas.ClientOut)
def update_client(client_id: str, body: schemas.ClientUpdate,
                   session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    client = _get_client_or_404(db, session, client_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(client, k, v)
    db.commit()
    db.refresh(client)
    return client


@router.delete("/{client_id}")
def delete_client(client_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    client = _get_client_or_404(db, session, client_id)
    has_projects = db.query(models.Project).filter(models.Project.client_id == client_id).first()
    if has_projects:
        raise HTTPException(status.HTTP_409_CONFLICT,
                             "This client has projects on record - archive or delete those first.")
    db.delete(client)
    db.commit()
    return {"status": "deleted"}


@router.get("/{client_id}/detail")
def get_client_detail(client_id: str, session: SessionContext = Depends(require_agency_staff),
                       db: Session = Depends(get_db)):
    client = _get_client_or_404(db, session, client_id)
    projects = db.query(models.Project).filter(models.Project.client_id == client_id).all()
    contacts = (
        db.query(models.ClientMembership, models.User)
        .join(models.User, models.ClientMembership.user_id == models.User.id)
        .filter(models.ClientMembership.client_id == client_id)
        .all()
    )
    return {
        "id": client.id, "name": client.name, "website": client.website,
        "contact_email": client.contact_email, "contact_phone": client.contact_phone,
        "notes": client.notes,
        "projects": [{"id": p.id, "name": p.name, "description": p.description} for p in projects],
        "contacts": [
            {"user_id": u.id, "name": u.name, "email": u.email, "status": m.status}
            for m, u in contacts
        ],
    }
