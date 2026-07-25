import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, SessionContext
from ..calendar_service import (
    is_calendar_configured, build_authorize_url, exchange_code_for_tokens, APP_BASE_URL,
    refresh_access_token, list_upcoming_events,
)

router = APIRouter(prefix="/integrations/calendar", tags=["integrations"])

_pending_states: dict[str, str] = {}


@router.get("/status")
def calendar_status(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    integration = db.query(models.CalendarIntegration).filter(models.CalendarIntegration.user_id == session.user_id).first()
    return {
        "configured_on_server": is_calendar_configured(),
        "connected": integration is not None,
        "provider": integration.provider if integration else None,
    }


def _get_valid_access_token(db: Session, integration: models.CalendarIntegration) -> str | None:
    """Refreshes the stored access token first if it's expired - the real
    gap that made the integration silently stop working an hour after
    connecting, since nothing was refreshing it before this."""
    if integration.token_expires_at and integration.token_expires_at > datetime.now(timezone.utc):
        return integration.access_token
    tokens = refresh_access_token(integration.refresh_token)
    if not tokens:
        return None
    integration.access_token = tokens.get("access_token")
    integration.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))
    db.commit()
    return integration.access_token


@router.get("/events")
def get_upcoming_events(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    """
    The actual missing piece behind 'what's the point of connecting a
    calendar if I can't see it' - a real list of the person's own
    upcoming events, pulled live from Google Calendar.
    """
    integration = db.query(models.CalendarIntegration).filter(models.CalendarIntegration.user_id == session.user_id).first()
    if not integration:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Calendar not connected")

    access_token = _get_valid_access_token(db, integration)
    if not access_token:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                             "Couldn't refresh your Google Calendar access - try disconnecting and reconnecting.")

    events = list_upcoming_events(access_token=access_token, calendar_id=integration.calendar_id)
    if events is None:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Couldn't fetch events from Google Calendar right now.")

    return [
        {
            "id": e.get("id"),
            "summary": e.get("summary", "(no title)"),
            "start": e.get("start", {}).get("dateTime") or e.get("start", {}).get("date"),
            "end": e.get("end", {}).get("dateTime") or e.get("end", {}).get("date"),
            "hangout_link": e.get("hangoutLink"),
            "html_link": e.get("htmlLink"),
        }
        for e in events
    ]


@router.get("/connect")
def connect_calendar(session: SessionContext = Depends(require_agency_staff)):
    state = secrets.token_hex(16)
    result = build_authorize_url(state)
    if not result.get("configured"):
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED,
                             "Google Calendar isn't configured on this deployment - needs GOOGLE_CLIENT_ID/"
                             "GOOGLE_CLIENT_SECRET set by the operator (see backend/.env.example).")
    _pending_states[state] = session.user_id
    return {"authorize_url": result["authorize_url"]}


@router.get("/callback")
def calendar_callback(code: str = None, state: str = None, db: Session = Depends(get_db)):
    user_id = _pending_states.pop(state, None) if state else None
    if not user_id or not code:
        return RedirectResponse(f"{APP_BASE_URL}/security?calendar=error")

    tokens = exchange_code_for_tokens(code)
    if not tokens:
        return RedirectResponse(f"{APP_BASE_URL}/security?calendar=error")

    existing = db.query(models.CalendarIntegration).filter(models.CalendarIntegration.user_id == user_id).first()
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))
    if existing:
        existing.access_token = tokens.get("access_token")
        existing.refresh_token = tokens.get("refresh_token") or existing.refresh_token
        existing.token_expires_at = expires_at
    else:
        db.add(models.CalendarIntegration(
            user_id=user_id, provider="google", access_token=tokens.get("access_token"),
            refresh_token=tokens.get("refresh_token"), token_expires_at=expires_at, calendar_id="primary",
        ))
    db.commit()
    return RedirectResponse(f"{APP_BASE_URL}/security?calendar=connected")


@router.delete("")
def disconnect_calendar(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    db.query(models.CalendarIntegration).filter(models.CalendarIntegration.user_id == session.user_id).delete()
    db.commit()
    return {"status": "disconnected"}
