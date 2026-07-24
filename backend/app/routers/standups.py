from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, SessionContext

router = APIRouter(tags=["standups"])


class StandupCreate(BaseModel):
    frequency: str
    time_of_day: str
    day_of_week: int | None = None
    meeting_link: str | None = None


def _first_run_at(frequency: str, time_of_day: str, day_of_week: int | None) -> datetime:
    now = datetime.now(timezone.utc)
    hour, minute = (int(x) for x in time_of_day.split(":"))
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    if frequency == "daily":
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate

    days_ahead = (day_of_week - now.weekday()) % 7
    if days_ahead == 0 and candidate <= now:
        days_ahead = 7
    return candidate + timedelta(days=days_ahead)


@router.get("/projects/{project_id}/standups")
def list_standups(project_id: str, session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    rows = (
        db.query(models.ProjectStandup)
        .filter(models.ProjectStandup.project_id == project_id, models.ProjectStandup.agency_id == session.agency_id)
        .all()
    )
    return [
        {"id": s.id, "frequency": s.frequency, "time_of_day": s.time_of_day, "day_of_week": s.day_of_week,
         "meeting_link": s.meeting_link, "is_active": s.is_active, "next_run_at": s.next_run_at.isoformat()}
        for s in rows
    ]


@router.post("/projects/{project_id}/standups")
def create_standup(project_id: str, body: StandupCreate, session: SessionContext = Depends(require_agency_staff),
                    db: Session = Depends(get_db)):
    if body.frequency not in ("daily", "weekly"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "frequency must be daily or weekly")
    if body.frequency == "weekly" and body.day_of_week is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "day_of_week required for weekly standups")
    project = db.query(models.Project).filter(models.Project.id == project_id,
                                                models.Project.agency_id == session.agency_id).first()
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")

    standup = models.ProjectStandup(
        agency_id=session.agency_id, project_id=project_id, frequency=body.frequency,
        time_of_day=body.time_of_day, day_of_week=body.day_of_week, meeting_link=body.meeting_link,
        organizer_user_id=session.user_id,
        next_run_at=_first_run_at(body.frequency, body.time_of_day, body.day_of_week),
    )
    db.add(standup)
    db.commit()
    db.refresh(standup)
    return {"id": standup.id, "next_run_at": standup.next_run_at.isoformat()}


@router.patch("/standups/{standup_id}")
def toggle_standup(standup_id: str, is_active: bool, session: SessionContext = Depends(require_agency_staff),
                    db: Session = Depends(get_db)):
    standup = (
        db.query(models.ProjectStandup)
        .filter(models.ProjectStandup.id == standup_id, models.ProjectStandup.agency_id == session.agency_id)
        .first()
    )
    if not standup:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Standup not found")
    standup.is_active = is_active
    db.commit()
    return {"status": "updated", "is_active": standup.is_active}


@router.delete("/standups/{standup_id}")
def delete_standup(standup_id: str, session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    standup = (
        db.query(models.ProjectStandup)
        .filter(models.ProjectStandup.id == standup_id, models.ProjectStandup.agency_id == session.agency_id)
        .first()
    )
    if not standup:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Standup not found")
    db.delete(standup)
    db.commit()
    return {"status": "deleted"}
