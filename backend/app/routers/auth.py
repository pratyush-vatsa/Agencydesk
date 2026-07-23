from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..auth import verify_password, create_login_token, create_session_token
from ..deps import get_login_user_id

router = APIRouter(prefix="/auth", tags=["auth"])


def _build_contexts(db: Session, user: models.User) -> list[schemas.ContextOut]:
    contexts = []
    for m in user.agency_memberships:
        # Standby is a deliberate "still has a login, unassigned from
        # everything" state - only a full "removed" blocks access entirely.
        if m.status == models.MembershipStatus.removed:
            continue
        agency = db.query(models.Agency).get(m.agency_id)
        contexts.append(schemas.ContextOut(
            kind="agency", agency_id=m.agency_id, agency_name=agency.name, role=m.role.value,
        ))
    for m in user.client_memberships:
        if m.status != models.MembershipStatus.active:
            continue
        client = db.query(models.Client).get(m.client_id)
        contexts.append(schemas.ContextOut(
            kind="client", agency_id=m.agency_id, agency_name=db.query(models.Agency).get(m.agency_id).name,
            role="client_user", client_id=m.client_id, client_name=client.name,
        ))
    return contexts


@router.post("/login", response_model=schemas.LoginResponse)
def login(body: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == body.email).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    return schemas.LoginResponse(login_token=create_login_token(user.id), contexts=_build_contexts(db, user))


@router.get("/contexts", response_model=schemas.LoginResponse)
def get_contexts(user_id: str = Depends(get_login_user_id), db: Session = Depends(get_db)):
    """
    Lets a caller who already holds a valid login token (e.g. right after
    accepting an invite) re-fetch the context list without re-entering a
    password - used to drop someone straight into the app post-acceptance
    instead of bouncing them back to a login screen.
    """
    user = db.query(models.User).get(user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return schemas.LoginResponse(login_token=create_login_token(user.id), contexts=_build_contexts(db, user))


@router.post("/select-context", response_model=schemas.SessionResponse)
def select_context(
    body: schemas.SelectContextRequest,
    user_id: str = Depends(get_login_user_id),
    db: Session = Depends(get_db),
):
    """
    Turn a verified identity + one *chosen, membership-verified* context into
    a scoped session token. We re-check membership server-side here rather
    than trusting the login response the client echoes back - the client
    could in principle send any agency_id/client_id it wants, so this
    endpoint is the actual gate.
    """
    agency = db.query(models.Agency).get(body.agency_id)
    if not agency:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agency not found")
    user = db.query(models.User).get(user_id)

    if body.kind == "agency":
        m = (
            db.query(models.AgencyMembership)
            .filter(
                models.AgencyMembership.user_id == user_id,
                models.AgencyMembership.agency_id == body.agency_id,
                models.AgencyMembership.status != models.MembershipStatus.removed,
            )
            .first()
        )
        if not m:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No active membership in this agency")
        token = create_session_token(user_id=user_id, agency_id=agency.id, role=m.role.value, name=user.name)
        return schemas.SessionResponse(access_token=token, role=m.role.value,
                                        agency_id=agency.id, agency_name=agency.name, name=user.name,
                                        user_id=user_id)

    elif body.kind == "client":
        if not body.client_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "client_id required")
        m = (
            db.query(models.ClientMembership)
            .filter(
                models.ClientMembership.user_id == user_id,
                models.ClientMembership.client_id == body.client_id,
                models.ClientMembership.agency_id == body.agency_id,
                models.ClientMembership.status == models.MembershipStatus.active,
            )
            .first()
        )
        if not m:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No active client membership")
        token = create_session_token(user_id=user_id, agency_id=agency.id, role="client_user",
                                      client_id=body.client_id, name=user.name)
        return schemas.SessionResponse(access_token=token, role="client_user",
                                        agency_id=agency.id, agency_name=agency.name,
                                        client_id=body.client_id, name=user.name, user_id=user_id)
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "kind must be 'agency' or 'client'")
