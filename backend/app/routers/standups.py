from datetime import datetime, timedelta, timezone
import hashlib

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_admin, SessionContext
from ..notifications import notify_standup_created, notify_standup_deleted

router = APIRouter(tags=["standups"])


class StandupCreate(BaseModel):
    frequency: str
    time_of_day: str
    day_of_week: int | None = None
    meeting_link: str | None = None


def _generate_persistent_meeting_link(agency_id: str, project_id: str) -> str:
    """
    A real, working meeting link with zero external configuration and zero
    manual entry - the actual reported complaint ('what's the point of a
    daily standup if I have to create a link every time'). Jitsi Meet
    rooms need no API key or account: visiting the URL creates the room on
    the spot, and anyone with the link can join. The room name is derived
    deterministically from (agency, project) - not randomly - so every
    occurrence of THIS project's standup reuses the exact same persistent
    room every time, rather than a fresh one each time it fires.
    """
    room_seed = hashlib.sha256(f"{agency_id}:{project_id}:standup".encode()).hexdigest()[:16]
    return f"https://meet.jit.si/AgencyDesk-{room_seed}"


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


def _project_member_ids(db: Session, project_id: str, organizer_user_id: str) -> set:
    member_ids = {
        r[0] for r in db.query(models.ProjectAssignment.user_id)
        .filter(models.ProjectAssignment.project_id == project_id).all()
    }
    member_ids.add(organizer_user_id)
    return member_ids


@router.get("/projects/{project_id}/standups")
def list_standups(project_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(models.ProjectStandup)
        .filter(models.ProjectStandup.project_id == project_id, models.ProjectStandup.agency_id == session.agency_id)
        .all()
    )
    return [
        {"id": s.id, "frequency": s.frequency, "time_of_day": s.time_of_day, "day_of_week": s.day_of_week,
         "meeting_link": s.meeting_link, "next_run_at": s.next_run_at.isoformat()}
        for s in rows
    ]


@router.post("/projects/{project_id}/standups")
def create_standup(project_id: str, body: StandupCreate, session: SessionContext = Depends(require_agency_admin),
                    db: Session = Depends(get_db)):
    if body.frequency not in ("daily", "weekly"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "frequency must be daily or weekly")
    if body.frequency == "weekly" and body.day_of_week is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "day_of_week required for weekly standups")

    project = db.query(models.Project).filter(models.Project.id == project_id,
                                                models.Project.agency_id == session.agency_id).first()
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")

    # A real, working meeting link every time - auto-generated and reused
    # for every occurrence of this project's standup, unless someone
    # deliberately wants to use their own (Zoom, a real Google Meet link
    # if Calendar is connected, etc.) instead.
    meeting_link = body.meeting_link.strip() if body.meeting_link and body.meeting_link.strip() else \
        _generate_persistent_meeting_link(session.agency_id, project_id)

    standup = models.ProjectStandup(
        agency_id=session.agency_id, project_id=project_id, frequency=body.frequency,
        time_of_day=body.time_of_day, day_of_week=body.day_of_week, meeting_link=meeting_link,
        organizer_user_id=session.user_id,
        next_run_at=_first_run_at(body.frequency, body.time_of_day, body.day_of_week),
    )
    db.add(standup)
    db.commit()
    db.refresh(standup)

    member_ids = _project_member_ids(db, project_id, session.user_id)
    notify_standup_created(db, agency_id=session.agency_id, project=project, member_ids=member_ids,
                            meeting_link=body.meeting_link, actor_user_id=session.user_id)
    db.commit()
    return {"id": standup.id, "next_run_at": standup.next_run_at.isoformat()}


@router.delete("/standups/{standup_id}")
def delete_standup(standup_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    standup = (
        db.query(models.ProjectStandup)
        .filter(models.ProjectStandup.id == standup_id, models.ProjectStandup.agency_id == session.agency_id)
        .first()
    )
    if not standup:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Standup not found")

    project_id, organizer_user_id = standup.project_id, standup.organizer_user_id
    project = db.query(models.Project).get(project_id)
    member_ids = _project_member_ids(db, project_id, organizer_user_id)

    db.delete(standup)
    db.commit()

    notify_standup_deleted(db, agency_id=session.agency_id, project=project, member_ids=member_ids,
                            actor_user_id=session.user_id)
    db.commit()
    return {"status": "deleted"}
