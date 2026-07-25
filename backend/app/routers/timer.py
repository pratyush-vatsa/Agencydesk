from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, SessionContext
from ..access import get_task_or_404
from ..notifications import notify_time_logged, notify_timer_started

router = APIRouter(tags=["timer"])


@router.get("/timer/active")
def get_active_timer(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    timer = (
        db.query(models.TimerSession)
        .filter(models.TimerSession.agency_id == session.agency_id, models.TimerSession.user_id == session.user_id,
                models.TimerSession.stopped_at.is_(None))
        .first()
    )
    if not timer:
        return None
    return {"id": timer.id, "task_id": timer.task_id, "started_at": timer.started_at.isoformat()}


@router.post("/tasks/{task_id}/timer/start")
def start_timer(task_id: str, session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    task = get_task_or_404(db, session, task_id)

    running = (
        db.query(models.TimerSession)
        .filter(models.TimerSession.agency_id == session.agency_id, models.TimerSession.user_id == session.user_id,
                models.TimerSession.stopped_at.is_(None))
        .first()
    )
    if running:
        _stop_and_log(db, running, session)

    timer = models.TimerSession(agency_id=session.agency_id, task_id=task_id, user_id=session.user_id)
    db.add(timer)
    db.commit()
    db.refresh(timer)

    project = db.query(models.Project).get(task.project_id)
    notify_timer_started(db, agency_id=session.agency_id, task=task, project=project,
                         actor_user_id=session.user_id, actor_role=session.role)
    db.commit()
    return {"id": timer.id, "task_id": timer.task_id, "started_at": timer.started_at.isoformat()}


@router.post("/timer/{timer_id}/stop")
def stop_timer(timer_id: str, session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    timer = (
        db.query(models.TimerSession)
        .filter(models.TimerSession.id == timer_id, models.TimerSession.agency_id == session.agency_id,
                models.TimerSession.user_id == session.user_id, models.TimerSession.stopped_at.is_(None))
        .first()
    )
    if not timer:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No running timer with that id")
    entry = _stop_and_log(db, timer, session)
    db.commit()
    return {"status": "stopped", "time_entry_id": entry.id, "duration_minutes": entry.duration_minutes}


def _stop_and_log(db: Session, timer: models.TimerSession, session: SessionContext) -> models.TimeEntry:
    now = datetime.now(timezone.utc)
    started = timer.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    elapsed_minutes = max(1, round((now - started).total_seconds() / 60))

    task = db.query(models.Task).get(timer.task_id)
    entry = models.TimeEntry(
        agency_id=session.agency_id, task_id=timer.task_id, user_id=session.user_id,
        assignee_user_id_at_time=task.assignee_user_id, duration_minutes=elapsed_minutes,
        note="Logged via timer", started_from_timer=True,
    )
    db.add(entry)
    timer.stopped_at = now
    db.flush()
    timer.resulting_time_entry_id = entry.id

    logger = db.query(models.User).get(session.user_id)
    project = db.query(models.Project).get(task.project_id)
    notify_time_logged(db, agency_id=session.agency_id, logger_name=logger.name, task=task, project=project,
                        duration_minutes=entry.duration_minutes, logger_user_id=session.user_id,
                        assignee_user_id=task.assignee_user_id)
    return entry
