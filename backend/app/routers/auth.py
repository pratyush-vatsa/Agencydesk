import time
from datetime import datetime, timezone, timedelta

import pyotp
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from jose import jwt
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..auth import (
    verify_password, hash_password, create_login_token, create_session_token,
    new_secure_token, SECRET_KEY, ALGORITHM,
)
from ..deps import get_login_user_id, get_session, SessionContext
from ..email_service import send_password_reset_email, send_verification_email

router = APIRouter(prefix="/auth", tags=["auth"])

PASSWORD_RESET_TTL_HOURS = 1
EMAIL_VERIFY_TTL_HOURS = 24
MFA_PENDING_TTL_SECONDS = 5 * 60


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class VerifyEmailRequest(BaseModel):
    token: str


class Verify2FARequest(BaseModel):
    mfa_token: str
    code: str


class Enable2FARequest(BaseModel):
    code: str


def _build_contexts(db: Session, user: models.User) -> list[schemas.ContextOut]:
    contexts = []
    for m in user.agency_memberships:
        if m.status == models.MembershipStatus.removed:
            continue
        agency = db.query(models.Agency).get(m.agency_id)
        if agency.suspended:
            continue
        contexts.append(schemas.ContextOut(
            kind="agency", agency_id=m.agency_id, agency_name=agency.name, role=m.role.value,
        ))
    for m in user.client_memberships:
        if m.status != models.MembershipStatus.active:
            continue
        agency = db.query(models.Agency).get(m.agency_id)
        if agency.suspended:
            continue
        client = db.query(models.Client).get(m.client_id)
        contexts.append(schemas.ContextOut(
            kind="client", agency_id=m.agency_id, agency_name=agency.name,
            role="client_user", client_id=m.client_id, client_name=client.name,
        ))
    return contexts


def _create_mfa_pending_token(user_id: str) -> str:
    payload = {"type": "mfa_pending", "sub": user_id, "exp": time.time() + MFA_PENDING_TTL_SECONDS}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


@router.post("/login")
def login(body: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == body.email).first()
    if not user or user.deleted_at or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    # Password is confirmed correct at this point - checked BEFORE the
    # verification gate so a wrong password never leaks "well, at least
    # your email/password combo would need verifying" as a side channel.
    if not user.email_verified_at:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                             "Please verify your email before signing in. Check your inbox for the "
                             "verification link, or use \"Resend verification email\" if you can't find it.")

    if user.totp_enabled:
        return {"mfa_required": True, "mfa_token": _create_mfa_pending_token(user.id)}

    return schemas.LoginResponse(login_token=create_login_token(user.id), contexts=_build_contexts(db, user), is_superadmin=user.is_superadmin)


@router.post("/login/verify-2fa", response_model=schemas.LoginResponse)
def verify_2fa(body: Verify2FARequest, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(body.mfa_token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired 2FA challenge")
    if payload.get("type") != "mfa_pending":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired 2FA challenge")

    user = db.query(models.User).get(payload["sub"])
    if not user or not user.totp_enabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired 2FA challenge")

    totp = pyotp.TOTP(user.totp_secret)
    if not totp.verify(body.code, valid_window=1):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect authentication code")

    return schemas.LoginResponse(login_token=create_login_token(user.id), contexts=_build_contexts(db, user), is_superadmin=user.is_superadmin)


@router.get("/contexts", response_model=schemas.LoginResponse)
def get_contexts(user_id: str = Depends(get_login_user_id), db: Session = Depends(get_db)):
    user = db.query(models.User).get(user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return schemas.LoginResponse(login_token=create_login_token(user.id), contexts=_build_contexts(db, user), is_superadmin=user.is_superadmin)


@router.post("/select-context", response_model=schemas.SessionResponse)
def select_context(
    body: schemas.SelectContextRequest,
    user_id: str = Depends(get_login_user_id),
    db: Session = Depends(get_db),
):
    agency = db.query(models.Agency).get(body.agency_id)
    if not agency:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agency not found")
    if agency.suspended:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This agency's access is currently suspended")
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
                                        user_id=user_id, is_superadmin=user.is_superadmin, totp_enabled=user.totp_enabled,
                                        brand_name=(agency.brand_name or agency.name), logo_url=agency.logo_url)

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
                                        client_id=body.client_id, name=user.name, user_id=user_id, is_superadmin=user.is_superadmin, totp_enabled=user.totp_enabled,
                                        brand_name=(agency.brand_name or agency.name), logo_url=agency.logo_url)
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "kind must be 'agency' or 'client'")


@router.post("/refresh-session", response_model=schemas.SessionResponse)
def refresh_session(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(session.agency_id)
    user = db.query(models.User).get(session.user_id)

    if not agency or agency.suspended or not user or user.deleted_at:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This access has been revoked")

    if session.role == "client_user":
        m = (
            db.query(models.ClientMembership)
            .filter(models.ClientMembership.user_id == session.user_id,
                    models.ClientMembership.client_id == session.client_id,
                    models.ClientMembership.agency_id == session.agency_id,
                    models.ClientMembership.status == models.MembershipStatus.active)
            .first()
        )
        if not m:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This access has been revoked")
        token = create_session_token(user_id=session.user_id, agency_id=agency.id, role="client_user",
                                      client_id=session.client_id, name=user.name)
        return schemas.SessionResponse(access_token=token, role="client_user", agency_id=agency.id,
                                        agency_name=agency.name, client_id=session.client_id,
                                        name=user.name, user_id=session.user_id, is_superadmin=user.is_superadmin, totp_enabled=user.totp_enabled,
                                        brand_name=(agency.brand_name or agency.name), logo_url=agency.logo_url)

    m = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == session.user_id,
                models.AgencyMembership.agency_id == session.agency_id,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .first()
    )
    if not m:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This access has been revoked")
    token = create_session_token(user_id=session.user_id, agency_id=agency.id, role=m.role.value, name=user.name)
    return schemas.SessionResponse(access_token=token, role=m.role.value, agency_id=agency.id,
                                    agency_name=agency.name, name=user.name, user_id=session.user_id, is_superadmin=user.is_superadmin, totp_enabled=user.totp_enabled,
                                        brand_name=(agency.brand_name or agency.name), logo_url=agency.logo_url)


# ---- password reset ----

@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == body.email, models.User.deleted_at.is_(None)).first()
    if user:
        token = new_secure_token()
        db.add(models.AuthToken(
            user_id=user.id, purpose="password_reset", token=token,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=PASSWORD_RESET_TTL_HOURS),
        ))
        db.commit()
        send_password_reset_email(to_email=user.email, token=token)
    return {"status": "if that email has an account, a reset link has been sent"}


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)):
    row = (
        db.query(models.AuthToken)
        .filter(models.AuthToken.token == body.token, models.AuthToken.purpose == "password_reset")
        .first()
    )
    if not row or row.used_at or row.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired")

    user = db.query(models.User).get(row.user_id)
    user.hashed_password = hash_password(body.new_password)
    row.used_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "password reset"}


# ---- email verification ----

@router.post("/verify-email")
def verify_email(body: VerifyEmailRequest, db: Session = Depends(get_db)):
    row = (
        db.query(models.AuthToken)
        .filter(models.AuthToken.token == body.token, models.AuthToken.purpose == "email_verify")
        .first()
    )
    if not row or row.used_at or row.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This verification link is invalid or has expired")

    user = db.query(models.User).get(row.user_id)
    user.email_verified_at = datetime.now(timezone.utc)
    row.used_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "email verified"}


class ResendVerificationByEmailRequest(BaseModel):
    email: EmailStr


@router.post("/resend-verification-by-email")
def resend_verification_by_email(body: ResendVerificationByEmailRequest, db: Session = Depends(get_db)):
    """
    The existing /auth/resend-verification requires an active login/session
    token - useless for the exact moment someone actually needs it, which is
    right after being blocked at login with no token at all. Same
    anti-enumeration shape as /auth/forgot-password: always the same
    generic response regardless of whether the email exists, is already
    verified, or belongs to a deleted account.
    """
    user = db.query(models.User).filter(models.User.email == body.email, models.User.deleted_at.is_(None)).first()
    if user and not user.email_verified_at:
        token = new_secure_token()
        db.add(models.AuthToken(
            user_id=user.id, purpose="email_verify", token=token,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=EMAIL_VERIFY_TTL_HOURS),
        ))
        db.commit()
        send_verification_email(to_email=user.email, token=token)
    return {"status": "if that email has an unverified account, a new verification link has been sent"}


@router.post("/resend-verification")
def resend_verification(user_id: str = Depends(get_login_user_id), db: Session = Depends(get_db)):
    user = db.query(models.User).get(user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.email_verified_at:
        return {"status": "already verified"}

    token = new_secure_token()
    db.add(models.AuthToken(
        user_id=user.id, purpose="email_verify", token=token,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=EMAIL_VERIFY_TTL_HOURS),
    ))
    db.commit()
    sent = send_verification_email(to_email=user.email, token=token)
    return {"status": "sent" if sent else "email not configured - check server logs for the link"}


# ---- 2FA (TOTP) ----

@router.post("/2fa/setup")
def setup_2fa(user_id: str = Depends(get_login_user_id), db: Session = Depends(get_db)):
    """
    Generates a new pending secret. Deliberately refuses to do this again
    once 2FA is already ENABLED and confirmed - silently regenerating the
    secret at that point would desync the server from whatever's already
    scanned into the person's authenticator app, locking them out on their
    next login with no indication why. Turn it off first (which requires a
    valid current code, proving you still have the working app) if you
    genuinely want to redo setup from scratch.
    """
    user = db.query(models.User).get(user_id)
    if user.totp_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             "2FA is already enabled. Disable it first if you want to set it up again.")
    secret = pyotp.random_base32()
    user.totp_secret = secret
    db.commit()
    uri = pyotp.totp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="AgencyDesk")
    return {"secret": secret, "provisioning_uri": uri}


@router.post("/2fa/enable")
def enable_2fa(body: Enable2FARequest, user_id: str = Depends(get_login_user_id), db: Session = Depends(get_db)):
    user = db.query(models.User).get(user_id)
    if not user.totp_secret:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Call /auth/2fa/setup first")
    if not pyotp.TOTP(user.totp_secret).verify(body.code, valid_window=1):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Incorrect code")
    user.totp_enabled = True
    db.commit()
    return {"status": "2fa enabled"}


@router.post("/2fa/disable")
def disable_2fa(body: Enable2FARequest, user_id: str = Depends(get_login_user_id), db: Session = Depends(get_db)):
    user = db.query(models.User).get(user_id)
    if not user.totp_enabled:
        return {"status": "2fa already disabled"}
    if not pyotp.TOTP(user.totp_secret).verify(body.code, valid_window=1):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Incorrect code")
    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    return {"status": "2fa disabled"}
