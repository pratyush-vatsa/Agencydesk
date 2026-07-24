import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, SessionContext
from ..calendar_service import is_calendar_configured, build_authorize_url, exchange_code_for_tokens, APP_BASE_URL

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
