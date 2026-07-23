from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import get_session, SessionContext

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _serialize(n: models.Notification) -> dict:
    return {
        "id": n.id, "type": n.type, "title": n.title, "body": n.body,
        "project_id": n.project_id, "task_id": n.task_id, "detail": n.detail,
        "read": n.read_at is not None, "created_at": n.created_at.isoformat(),
    }


@router.get("")
def list_notifications(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    """Own notifications only, scoped to the current tenant context - a
    session for Agency A can never see notifications generated in Agency B,
    same isolation rule as everything else."""
    rows = (
        db.query(models.Notification)
        .filter(models.Notification.agency_id == session.agency_id,
                models.Notification.user_id == session.user_id)
        .order_by(models.Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [_serialize(n) for n in rows]


@router.get("/unread-count")
def unread_count(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    count = (
        db.query(func.count(models.Notification.id))
        .filter(models.Notification.agency_id == session.agency_id,
                models.Notification.user_id == session.user_id,
                models.Notification.read_at.is_(None))
        .scalar()
    )
    return {"count": count}


@router.post("/{notification_id}/read")
def mark_read(notification_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    n = (
        db.query(models.Notification)
        .filter(models.Notification.id == notification_id,
                models.Notification.agency_id == session.agency_id,
                models.Notification.user_id == session.user_id)
        .first()
    )
    if not n:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "read"}


@router.post("/read-all")
def mark_all_read(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    (
        db.query(models.Notification)
        .filter(models.Notification.agency_id == session.agency_id,
                models.Notification.user_id == session.user_id,
                models.Notification.read_at.is_(None))
        .update({"read_at": datetime.now(timezone.utc)})
    )
    db.commit()
    return {"status": "ok"}
