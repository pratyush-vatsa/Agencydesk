"""
Slack notifications via Incoming Webhook.

Deliberately NOT a full Slack OAuth app (which needs registering an app in
Slack's developer console, a signing secret, install flow, etc). An
Incoming Webhook is a single URL Slack generates for one channel - an
admin pastes it in, and we can post messages to that channel from then on.
This is what most small teams actually want ("notify our #agency channel")
without the overhead of a real Slack App submission.
"""
import requests
from sqlalchemy.orm import Session

from . import models

REQUEST_TIMEOUT_SECONDS = 5


def post_to_slack(db: Session, *, agency_id: str, text: str) -> bool:
    integration = (
        db.query(models.SlackIntegration)
        .filter(models.SlackIntegration.agency_id == agency_id, models.SlackIntegration.is_active == True)  # noqa: E712
        .first()
    )
    if not integration:
        return False
    try:
        resp = requests.post(integration.webhook_url, json={"text": text}, timeout=REQUEST_TIMEOUT_SECONDS)
        return resp.status_code == 200
    except Exception as e:
        print(f"[slack:error] Failed to post to Slack for agency {agency_id}: {e}")
        return False
