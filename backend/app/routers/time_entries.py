from datetime import date as date_type
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import require_agency_staff, SessionContext
from ..access import get_task_or_404

router = APIRouter(tags=["time-entries"])


@router.get("/tasks/{task_id}/time-entries", response_model=list[schemas.TimeEntryOut])
def list_time_entries(task_id: str, session: SessionContext = Depends(require_agency_staff),
                       db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)  # clients never reach here (require_agency_staff)
    return (
        db.query(models.TimeEntry)
        .filter(models.TimeEntry.task_id == task_id, models.TimeEntry.agency_id == session.agency_id)
        .order_by(models.TimeEntry.date)
        .all()
    )


@router.post("/tasks/{task_id}/time-entries", response_model=schemas.TimeEntryOut)
def log_time(task_id: str, body: schemas.TimeEntryCreate,
             session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)
    entry = models.TimeEntry(
        agency_id=session.agency_id, task_id=task_id, user_id=session.user_id,
        duration_minutes=body.duration_minutes, note=body.note,
        date=body.date or date_type.today(),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
