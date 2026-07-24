from datetime import date as date_type, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import require_agency_staff, require_agency_admin, SessionContext
from ..access import get_task_or_404
from ..notifications import notify_time_logged, notify_time_entry_reviewed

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


@router.patch("/time-entries/{entry_id}/approve", response_model=schemas.TimeEntryOut)
def approve_time_entry(entry_id: str, session: SessionContext = Depends(require_agency_admin),
                        db: Session = Depends(get_db)):
    return _review_entry(entry_id, "approved", session, db)


@router.patch("/time-entries/{entry_id}/reject", response_model=schemas.TimeEntryOut)
def reject_time_entry(entry_id: str, session: SessionContext = Depends(require_agency_admin),
                       db: Session = Depends(get_db)):
    return _review_entry(entry_id, "rejected", session, db)


def _review_entry(entry_id: str, approval_status: str, session: SessionContext, db: Session):
    """Shared by approve/reject - a member logs time, an admin signs off
    before it's 'final'. Useful the moment invoicing sits on top of this:
    you don't want to bill a client for hours nobody's reviewed."""
    entry = (
        db.query(models.TimeEntry)
        .filter(models.TimeEntry.id == entry_id, models.TimeEntry.agency_id == session.agency_id)
        .first()
    )
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Time entry not found")

    entry.approval_status = approval_status
    entry.approved_by_user_id = session.user_id
    entry.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(entry)

    task = db.query(models.Task).get(entry.task_id)
    reviewer = db.query(models.User).get(session.user_id)
    if entry.user_id != session.user_id:
        notify_time_entry_reviewed(db, agency_id=session.agency_id, logger_user_id=entry.user_id,
                                    task_title=task.title, approval_status=approval_status,
                                    reviewer_name=reviewer.name, task_id=task.id, project_id=task.project_id)
        db.commit()
    return entry
