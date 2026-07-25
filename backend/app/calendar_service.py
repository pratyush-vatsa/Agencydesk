"""
Google Calendar sync (due dates + project standups with real Meet links).

Same "works with zero config, does the real thing once configured" pattern
as billing/email - BUT this one is honest about a real limit: unlike
Stripe or SMTP, a working Google Calendar integration needs a real OAuth
app registered in Google Cloud Console (client ID/secret, consent screen,
redirect URI) before the "connect your calendar" button does anything at
all. That's a one-time setup only the deployment operator can do - it
can't be faked or stubbed the way an SMTP fallback can, since the whole
point is a real per-user consent flow.

What's real and working right now, with zero Google credentials:
  - The database model (CalendarIntegration) and connect/disconnect
    endpoints, fully tested.
  - Every trigger point that WOULD push to a real calendar - they check
    is_calendar_configured() first and simply no-op if it's False, so nothing
    breaks; task due dates and standups still work via in-app notifications
    either way.

What needs GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET (a real Google Cloud OAuth
app) to do anything beyond that:
  - The actual OAuth consent redirect and token exchange.
  - Creating/updating real Calendar events (due dates) or Meet-linked
    events (standups).
"""
import os

try:
    import requests
except ImportError:
    requests = None

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET")
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5173")
API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDAR_API = "https://www.googleapis.com/calendar/v3"
SCOPES = "https://www.googleapis.com/auth/calendar.events"


def is_calendar_configured() -> bool:
    return bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)


def build_authorize_url(state: str) -> dict:
    if not is_calendar_configured():
        return {"configured": False}
    redirect_uri = f"{API_BASE_URL}/integrations/calendar/callback"
    params = (
        f"client_id={GOOGLE_CLIENT_ID}&redirect_uri={redirect_uri}&response_type=code"
        f"&scope={SCOPES}&access_type=offline&prompt=consent&state={state}"
    )
    return {"configured": True, "authorize_url": f"{GOOGLE_AUTH_URL}?{params}"}


def exchange_code_for_tokens(code: str):
    if not is_calendar_configured() or requests is None:
        return None
    redirect_uri = f"{API_BASE_URL}/integrations/calendar/callback"
    try:
        resp = requests.post(GOOGLE_TOKEN_URL, data={
            "code": code, "client_id": GOOGLE_CLIENT_ID, "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code",
        }, timeout=10)
        if resp.status_code != 200:
            print(f"[calendar:error] Token exchange failed: {resp.text}")
            return None
        return resp.json()
    except Exception as e:
        print(f"[calendar:error] Token exchange failed: {e}")
        return None


def create_calendar_event(*, access_token: str, calendar_id: str, summary: str,
                           start_iso: str, end_iso: str, attendee_emails: list,
                           with_meet_link: bool = False):
    if not is_calendar_configured() or requests is None:
        return None
    body = {
        "summary": summary,
        "start": {"dateTime": start_iso},
        "end": {"dateTime": end_iso},
        "attendees": [{"email": e} for e in attendee_emails],
    }
    params = {}
    if with_meet_link:
        body["conferenceData"] = {"createRequest": {"requestId": summary[:50]}}
        params["conferenceDataVersion"] = 1
    try:
        resp = requests.post(
            f"{GOOGLE_CALENDAR_API}/calendars/{calendar_id}/events",
            headers={"Authorization": f"Bearer {access_token}"},
            params=params, json=body, timeout=10,
        )
        if resp.status_code >= 300:
            print(f"[calendar:error] Event creation failed: {resp.text}")
            return None
        return resp.json()
    except Exception as e:
        print(f"[calendar:error] Event creation failed: {e}")
        return None


def refresh_access_token(refresh_token: str):
    """
    Access tokens expire (typically after an hour) - this was a real gap:
    create_calendar_event was already being called with whatever access
    token was stored, with no refresh at all, so anything using the
    calendar integration would silently start failing an hour after
    connecting. Every call that actually touches the Google API now goes
    through get_valid_access_token() in calendar_integration.py, which
    calls this first if the stored token has expired.
    """
    if not is_calendar_configured() or requests is None or not refresh_token:
        return None
    try:
        resp = requests.post(GOOGLE_TOKEN_URL, data={
            "refresh_token": refresh_token, "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET, "grant_type": "refresh_token",
        }, timeout=10)
        if resp.status_code != 200:
            print(f"[calendar:error] Token refresh failed: {resp.text}")
            return None
        return resp.json()
    except Exception as e:
        print(f"[calendar:error] Token refresh failed: {e}")
        return None


def list_upcoming_events(*, access_token: str, calendar_id: str, max_results: int = 15):
    """
    The other real gap: the integration only ever connected - nothing
    anywhere actually read back and displayed what's on the person's own
    calendar. This is that missing piece.
    """
    if not is_calendar_configured() or requests is None:
        return None
    from datetime import datetime, timezone
    try:
        resp = requests.get(
            f"{GOOGLE_CALENDAR_API}/calendars/{calendar_id}/events",
            headers={"Authorization": f"Bearer {access_token}"},
            params={
                "timeMin": datetime.now(timezone.utc).isoformat(),
                "maxResults": max_results, "singleEvents": "true", "orderBy": "startTime",
            }, timeout=10,
        )
        if resp.status_code != 200:
            print(f"[calendar:error] Listing events failed: {resp.text}")
            return None
        return resp.json().get("items", [])
    except Exception as e:
        print(f"[calendar:error] Listing events failed: {e}")
        return None

