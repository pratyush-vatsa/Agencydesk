from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_admin, SessionContext
from ..slack_service import post_to_slack

router = APIRouter(prefix="/integrations/slack", tags=["integrations"])


class SlackSetRequest(BaseModel):
    webhook_url: str


@router.get("")
def slack_status(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    integration = db.query(models.SlackIntegration).filter(models.SlackIntegration.agency_id == session.agency_id).first()
    if not integration:
        return {"connected": False}
    return {"connected": True, "is_active": integration.is_active, "webhook_url_preview": integration.webhook_url[:40] + "..."}


@router.put("")
def set_slack_webhook(body: SlackSetRequest, session: SessionContext = Depends(require_agency_admin),
                       db: Session = Depends(get_db)):
    integration = db.query(models.SlackIntegration).filter(models.SlackIntegration.agency_id == session.agency_id).first()
    if integration:
        integration.webhook_url = body.webhook_url
        integration.is_active = True
    else:
        integration = models.SlackIntegration(agency_id=session.agency_id, webhook_url=body.webhook_url,
                                               created_by_user_id=session.user_id)
        db.add(integration)
    db.commit()
    return {"status": "saved"}


@router.post("/test")
def send_test_message(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    sent = post_to_slack(db, agency_id=session.agency_id, text="\U0001F44B This is a test message from AgencyDesk.")
    if not sent:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             "Couldn't deliver a test message - check the webhook URL is correct and active.")
    return {"status": "sent"}


@router.delete("")
def disconnect_slack(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    db.query(models.SlackIntegration).filter(models.SlackIntegration.agency_id == session.agency_id).delete()
    db.commit()
    return {"status": "disconnected"}
