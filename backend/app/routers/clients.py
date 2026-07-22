from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import require_agency_staff, SessionContext

router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("", response_model=list[schemas.ClientOut])
def list_clients(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    # Filtering by session.agency_id (from the verified token) is the whole
    # isolation story here - not by anything the caller passed in.
    return db.query(models.Client).filter(models.Client.agency_id == session.agency_id).all()


@router.post("", response_model=schemas.ClientOut)
def create_client(body: schemas.ClientCreate, session: SessionContext = Depends(require_agency_staff),
                   db: Session = Depends(get_db)):
    client = models.Client(agency_id=session.agency_id, name=body.name)
    db.add(client)
    db.commit()
    db.refresh(client)
    return client
