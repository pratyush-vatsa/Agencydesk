from datetime import date as date_type, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import require_agency_staff, SessionContext
from ..access import get_task_or_404
from ..notifications import notify_time_logged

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
    task = get_task_or_404(db, session, task_id)
    entry = models.TimeEntry(
        agency_id=session.agency_id, task_id=task_id, user_id=session.user_id,
        # Snapshot who the task was assigned to right now - the assignee can
        # change later, but this entry should keep showing who was actually
        # on the hook for the work when it happened, not whoever holds the
        # task today.
        assignee_user_id_at_time=task.assignee_user_id,
        duration_minutes=body.duration_minutes, note=body.note,
        date=body.date or date_type.today(),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    logger = db.query(models.User).get(session.user_id)
    project = db.query(models.Project).get(task.project_id)
    notify_time_logged(db, agency_id=session.agency_id, logger_name=logger.name, task=task, project=project,
                        duration_minutes=entry.duration_minutes, logger_user_id=session.user_id,
                        assignee_user_id=task.assignee_user_id)
    db.commit()
    return entry


@router.patch("/time-entries/{entry_id}", response_model=schemas.TimeEntryOut)
def update_time_entry(entry_id: str, body: schemas.TimeEntryUpdate,
                       session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    """Fixing a mistaken entry - anyone on staff can correct any entry in
    their own agency (small teams, shared accountability); the edit is
    timestamped so it's visible this wasn't the original log."""
    entry = (
        db.query(models.TimeEntry)
        .filter(models.TimeEntry.id == entry_id, models.TimeEntry.agency_id == session.agency_id)
        .first()
    )
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Time entry not found")
    get_task_or_404(db, session, entry.task_id)  # re-validates project-assignment access for agency_members

    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(entry, k, v)
    entry.edited_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(entry)
    return entry
