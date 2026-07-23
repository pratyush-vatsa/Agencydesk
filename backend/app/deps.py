from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from .database import get_db
from .auth import decode_token
from . import models

bearer_scheme = HTTPBearer(auto_error=False)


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
) -> SessionContext:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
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
) -> str:
    """
    Superadmin auth is deliberately a separate token type from agency
    session tokens - a superadmin isn't "in" any tenant, so there's no
    agency_id to bake into a normal SessionContext. Getting a platform
    token requires a second explicit step (POST /platform/session) even
    after a normal login, re-verified against user.is_superadmin at that
    moment - the same "don't trust what an earlier step claimed" pattern
    select-context already uses for agency/client context.
    """
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
    payload = decode_token(creds.credentials)
    if not payload or payload.get("type") != "platform":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired platform session")
    return payload["sub"]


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
