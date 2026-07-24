from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

import hashlib

from .database import get_db
from .auth import decode_token
from . import models

bearer_scheme = HTTPBearer(auto_error=False)

API_KEY_PREFIX = "ad_live_"


@dataclass
class SessionContext:
    """
    Everything a request handler needs to know about *who is asking* and
    *which single tenant they are currently allowed to touch*.

    This is built exclusively from the verified JWT - never from a query
    param, header, or request body supplied agency_id/client_id. That is the
    crux of tenant isolation: there is no code path where a handler trusts a
    client-supplied tenant id.
    """
    user_id: str
    agency_id: str
    role: str  # agency_admin | agency_member | client_user
    client_id: Optional[str]  # set only when role == client_user
    name: str = ""

    @property
    def is_agency_admin(self) -> bool:
        return self.role == "agency_admin"

    @property
    def is_agency_staff(self) -> bool:
        return self.role in ("agency_admin", "agency_member")

    @property
    def is_client(self) -> bool:
        return self.role == "client_user"


def get_login_user_id(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> str:
    """Used only by /auth/contexts and /auth/select-context."""
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
    payload = decode_token(creds.credentials)
    if not payload or payload.get("type") not in ("login", "session"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    return payload["sub"]


def get_session(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> SessionContext:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")

    # API keys look nothing like a JWT (no dots, fixed prefix) - check that
    # cheaply before ever trying to decode as a token, so a well-formed key
    # doesn't have to fail JWT parsing first.
    if creds.credentials.startswith(API_KEY_PREFIX):
        key_hash = hashlib.sha256(creds.credentials.encode()).hexdigest()
        api_key = (
            db.query(models.ApiKey)
            .filter(models.ApiKey.key_hash == key_hash, models.ApiKey.revoked_at.is_(None))
            .first()
        )
        if not api_key:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or revoked API key")
        from datetime import datetime, timezone
        api_key.last_used_at = datetime.now(timezone.utc)
        db.commit()
        creator = db.query(models.User).get(api_key.created_by_user_id)
        # An API key grants full agency-staff access, scoped to the one
        # agency it was created for - the same endpoints the frontend uses,
        # not a separate reduced surface.
        return SessionContext(
            user_id=api_key.created_by_user_id, agency_id=api_key.agency_id, role="agency_admin",
            client_id=None, name=f"API key ({api_key.name})" if not creator else creator.name,
        )

    payload = decode_token(creds.credentials)
    if not payload or payload.get("type") != "session":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    return SessionContext(
        user_id=payload["sub"],
        agency_id=payload["agency_id"],
        role=payload["role"],
        client_id=payload.get("client_id"),
        name=payload.get("name", ""),
    )


def require_agency_staff(session: SessionContext = Depends(get_session)) -> SessionContext:
    if not session.is_agency_staff:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Agency staff only")
    return session


def require_agency_admin(session: SessionContext = Depends(get_session)) -> SessionContext:
    if not session.is_agency_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Agency admin only")
    return session


def require_client(session: SessionContext = Depends(get_session)) -> SessionContext:
    if not session.is_client:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Client access only")
    return session


def get_platform_user_id(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> str:
    """
    Accepts either a dedicated 'platform' token, or a normal agency/client
    'session' token IF the underlying user is genuinely a superadmin right
    now - re-checked against the database on every call, never trusting
    the token's own claims for this. This lets someone who's a superadmin
    AND an ordinary agency_admin jump straight into platform mode from
    their existing agency session with one click, without a separate
    login/token-exchange round trip - while a session token belonging to a
    non-superadmin is rejected exactly as before.
    """
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
    payload = decode_token(creds.credentials)
    if not payload or payload.get("type") not in ("platform", "session"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired platform session")

    user_id = payload["sub"]
    user = db.query(models.User).get(user_id)
    if not user or not user.is_superadmin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not a platform operator")
    return user_id


def assignable_project_ids(db: Session, session: SessionContext):
    """Project ids an agency_member may act on (admins bypass this entirely)."""
    rows = (
        db.query(models.ProjectAssignment.project_id)
        .filter(
            models.ProjectAssignment.agency_id == session.agency_id,
            models.ProjectAssignment.user_id == session.user_id,
        )
        .all()
    )
    return {r[0] for r in rows}
