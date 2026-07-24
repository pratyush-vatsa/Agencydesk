from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..auth import hash_password, create_login_token, new_secure_token
from ..email_service import send_verification_email
from ..default_templates import seed_default_templates

router = APIRouter(tags=["signup"])

CURRENT_TOS_VERSION = "1.0"
EMAIL_VERIFY_TTL_HOURS = 24


class SignupRequest(BaseModel):
    agency_name: str
    name: str
    email: EmailStr
    password: str
    accepted_tos: bool


@router.post("/signup")
def signup(body: SignupRequest, db: Session = Depends(get_db)):
    """
    The single biggest gap for a sellable product: previously the ONLY way
    an agency came to exist was a seed script. This is real self-serve
    onboarding - create an agency, become its first (and, at this moment,
    only) admin, in one request.
    """
    if not body.accepted_tos:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You must accept the Terms of Service to sign up")

    existing = db.query(models.User).filter(models.User.email == body.email).first()
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An account with this email already exists. Please sign in instead, "
            "or ask an existing admin to invite you to their agency.",
        )

    agency = models.Agency(name=body.agency_name, plan="free", seat_limit=3)
    db.add(agency)
    db.flush()

    user = models.User(
        email=body.email, name=body.name, hashed_password=hash_password(body.password),
        tos_accepted_at=datetime.now(timezone.utc), tos_version=CURRENT_TOS_VERSION,
    )
    db.add(user)
    db.flush()

    db.add(models.AgencyMembership(user_id=user.id, agency_id=agency.id, role=models.AgencyRole.agency_admin))

    # A brand-new agency gets a few ready-to-use project templates instead
    # of an empty Templates page - "Website Redesign," "Logo Design," and
    # "Brand Marketing Campaign" already have sensible tasks pre-scoped
    # internal/client-visible. Fully editable/deletable afterwards - this
    # is a starting point, not something locked in.
    seed_default_templates(db, agency_id=agency.id, created_by_user_id=user.id)

    verify_token = new_secure_token()
    db.add(models.AuthToken(
        user_id=user.id, purpose="email_verify", token=verify_token,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=EMAIL_VERIFY_TTL_HOURS),
    ))
    db.commit()

    sent = send_verification_email(to_email=user.email, token=verify_token)

    return {
        "login_token": create_login_token(user.id),
        "agency_id": agency.id,
        "agency_name": agency.name,
        "email_verification_sent": sent,
    }
