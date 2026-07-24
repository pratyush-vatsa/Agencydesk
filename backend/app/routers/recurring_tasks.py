from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_admin, SessionContext

router = APIRouter(tags=["recurring-tasks"])


class RecurringTaskCreate(BaseModel):
    project_id: str
    title: str
    description: str | None = None
    priority: str = "medium"
    visibility: str = "internal"
    assignee_user_id: str | None = None
    frequency: str
    day_of_week: int | None = None
    day_of_month: int | None = None


def _first_run_at(frequency: str, day_of_week: int | None, day_of_month: int | None) -> datetime:
    now = datetime.now(timezone.utc)
    if frequency == "weekly":
        days_ahead = (day_of_week - now.weekday()) % 7
        days_ahead = days_ahead or 7
        return (now + timedelta(days=days_ahead)).replace(hour=9, minute=0, second=0, microsecond=0)
    target_day = min(day_of_month, 28)
    candidate = now.replace(day=target_day, hour=9, minute=0, second=0, microsecond=0)
    if candidate <= now:
        month = now.month + 1 if now.month < 12 else 1
        year = now.year if now.month < 12 else now.year + 1
        candidate = candidate.replace(year=year, month=month)
    return candidate


@router.get("/recurring-tasks")
def list_recurring_tasks(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    rows = db.query(models.RecurringTaskTemplate).filter(models.RecurringTaskTemplate.agency_id == session.agency_id).all()
    return [
        {"id": r.id, "project_id": r.project_id, "title": r.title, "frequency": r.frequency,
         "day_of_week": r.day_of_week, "day_of_month": r.day_of_month, "is_active": r.is_active,
         "next_run_at": r.next_run_at.isoformat()}
        for r in rows
    ]


@router.post("/recurring-tasks")
def create_recurring_task(body: RecurringTaskCreate, session: SessionContext = Depends(require_agency_admin),
                           db: Session = Depends(get_db)):
    if body.frequency not in ("weekly", "monthly"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "frequency must be weekly or monthly")
    if body.frequency == "weekly" and body.day_of_week is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "day_of_week required for weekly recurrence")
    if body.frequency == "monthly" and body.day_of_month is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "day_of_month required for monthly recurrence")

    project = db.query(models.Project).filter(models.Project.id == body.project_id,
                                                models.Project.agency_id == session.agency_id).first()
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")

    template = models.RecurringTaskTemplate(
        agency_id=session.agency_id, project_id=body.project_id, title=body.title, description=body.description,
        priority=models.TaskPriority(body.priority), visibility=models.Visibility(body.visibility),
        assignee_user_id=body.assignee_user_id, frequency=body.frequency,
        day_of_week=body.day_of_week, day_of_month=body.day_of_month,
        next_run_at=_first_run_at(body.frequency, body.day_of_week, body.day_of_month),
        created_by_user_id=session.user_id,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return {"id": template.id, "next_run_at": template.next_run_at.isoformat()}


@router.patch("/recurring-tasks/{template_id}")
def toggle_recurring_task(template_id: str, is_active: bool,
                           session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    template = (
        db.query(models.RecurringTaskTemplate)
        .filter(models.RecurringTaskTemplate.id == template_id, models.RecurringTaskTemplate.agency_id == session.agency_id)
        .first()
    )
    if not template:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recurring task not found")
    template.is_active = is_active
    db.commit()
    return {"status": "updated", "is_active": template.is_active}


@router.delete("/recurring-tasks/{template_id}")
def delete_recurring_task(template_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    template = (
        db.query(models.RecurringTaskTemplate)
        .filter(models.RecurringTaskTemplate.id == template_id, models.RecurringTaskTemplate.agency_id == session.agency_id)
        .first()
    )
    if not template:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recurring task not found")
    db.delete(template)
    db.commit()
    return {"status": "deleted"}
