from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, SessionContext

router = APIRouter(tags=["team-chat"])


class TeamMessageIn(BaseModel):
    body: str


@router.get("/team/chat")
def list_team_messages(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    rows = (
        db.query(models.TeamMessage, models.User)
        .join(models.User, models.TeamMessage.author_user_id == models.User.id)
        .filter(models.TeamMessage.agency_id == session.agency_id)
        .order_by(models.TeamMessage.created_at)
        .limit(200)
        .all()
    )
    return [
        {"id": m.id, "body": m.body, "author_name": u.name, "author_id": u.id,
         "created_at": m.created_at.isoformat()}
        for m, u in rows
    ]


@router.post("/team/chat")
def post_team_message(body: TeamMessageIn, session: SessionContext = Depends(require_agency_staff),
                       db: Session = Depends(get_db)):
    msg = models.TeamMessage(agency_id=session.agency_id, author_user_id=session.user_id, body=body.body)
    db.add(msg)
    db.commit()
    return {"status": "posted"}
