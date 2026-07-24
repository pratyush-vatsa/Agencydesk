import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_admin, SessionContext

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

AVAILABLE_EVENT_TYPES = [
    "task.created", "task.status_changed", "comment.posted", "project.created",
]


class WebhookCreate(BaseModel):
    url: str
    event_types: list[str]


class WebhookUpdate(BaseModel):
    event_types: list[str] | None = None
    is_active: bool | None = None


@router.get("/event-types")
def list_event_types():
    return AVAILABLE_EVENT_TYPES


@router.get("")
def list_webhooks(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    rows = db.query(models.WebhookSubscription).filter(models.WebhookSubscription.agency_id == session.agency_id).all()
    return [
        {"id": w.id, "url": w.url, "event_types": w.event_types, "is_active": w.is_active,
         "created_at": w.created_at.isoformat()}
        for w in rows
    ]


@router.post("")
def create_webhook(body: WebhookCreate, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    bad = [e for e in body.event_types if e not in AVAILABLE_EVENT_TYPES]
    if bad:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown event types: {', '.join(bad)}")

    secret = secrets.token_hex(24)
    sub = models.WebhookSubscription(agency_id=session.agency_id, url=body.url, event_types=body.event_types,
                                      secret=secret, created_by_user_id=session.user_id)
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return {"id": sub.id, "url": sub.url, "event_types": sub.event_types, "secret": secret}


@router.patch("/{webhook_id}")
def update_webhook(webhook_id: str, body: WebhookUpdate, session: SessionContext = Depends(require_agency_admin),
                    db: Session = Depends(get_db)):
    sub = (
        db.query(models.WebhookSubscription)
        .filter(models.WebhookSubscription.id == webhook_id, models.WebhookSubscription.agency_id == session.agency_id)
        .first()
    )
    if not sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Webhook not found")
    if body.event_types is not None:
        bad = [e for e in body.event_types if e not in AVAILABLE_EVENT_TYPES]
        if bad:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown event types: {', '.join(bad)}")
        sub.event_types = body.event_types
    if body.is_active is not None:
        sub.is_active = body.is_active
    db.commit()
    return {"status": "updated"}


@router.delete("/{webhook_id}")
def delete_webhook(webhook_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    sub = (
        db.query(models.WebhookSubscription)
        .filter(models.WebhookSubscription.id == webhook_id, models.WebhookSubscription.agency_id == session.agency_id)
        .first()
    )
    if not sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Webhook not found")
    db.delete(sub)
    db.commit()
    return {"status": "deleted"}
