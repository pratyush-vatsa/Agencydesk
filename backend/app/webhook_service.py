"""
Outgoing webhooks: agencies register a URL + which event types they want,
and we POST a signed JSON payload whenever one happens. This IS the
integration point a Zapier/Make "trigger" would call - those platforms just
need a URL to receive HTTP POSTs, which is exactly what this provides.

Every delivery is signed with HMAC-SHA256 over the raw body, using the
subscription's own secret, in an X-AgencyDesk-Signature header - the same
pattern Stripe/GitHub webhooks use, so the receiving end (a Zapier "Catch
Hook", a Make scenario, or a hand-rolled endpoint) can verify a payload
genuinely came from AgencyDesk and wasn't forged by someone who guessed the
URL.
"""
import hashlib
import hmac
import json

import requests
from sqlalchemy.orm import Session

from . import models

REQUEST_TIMEOUT_SECONDS = 5


def _sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def dispatch_event(db: Session, *, agency_id: str, event_type: str, data: dict):
    subs = (
        db.query(models.WebhookSubscription)
        .filter(models.WebhookSubscription.agency_id == agency_id,
                models.WebhookSubscription.is_active == True)  # noqa: E712
        .all()
    )
    if not subs:
        return

    payload = {"event": event_type, "data": data}
    body = json.dumps(payload).encode()

    for sub in subs:
        if event_type not in (sub.event_types or []):
            continue
        try:
            signature = _sign(sub.secret, body)
            requests.post(
                sub.url, data=body,
                headers={"Content-Type": "application/json", "X-AgencyDesk-Signature": signature},
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except Exception as e:
            print(f"[webhook:error] Delivery to {sub.url} failed for {event_type}: {e}")
