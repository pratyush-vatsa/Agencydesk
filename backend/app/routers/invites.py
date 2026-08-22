from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..auth import new_invite_token, hash_password, create_login_token, verify_password
from ..deps import require_agency_admin, SessionContext
from ..email_service import send_invite_email, is_email_configured
from ..notifications import notify_invite_accepted, notify_client_account_created

router = APIRouter(prefix="/invites", tags=["invites"])


def _invite_created_response(invite: models.Invite, sent: bool) -> "schemas.InviteCreatedOut":
    return schemas.InviteCreatedOut(
        id=invite.id, email=invite.email, role=invite.role.value, status=invite.status.value,
        client_id=invite.client_id, token=invite.token,
        email_sent=sent, email_configured=is_email_configured(),
    )


@router.post("", response_model=schemas.InviteCreatedOut)
def create_or_resend_invite(
    body: schemas.InviteCreate,
    session: SessionContext = Depends(require_agency_admin),
    db: Session = Depends(get_db),
):
    if body.role not in ("agency_admin", "agency_member", "client_user"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid role")
    if body.role == "client_user" and not body.client_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "client_id required for client_user invites")

    # Emails are case-insensitive everywhere else in the system (login,
    # existing-user lookups) - normalizing here too means an invite to
    # "Rohan@example.org" and a login as "rohan@example.org" are recognized as
    # the same address, and the domain-match check below isn't fooled by
    # case differences either.
    body.email = body.email.lower()

    agency = db.query(models.Agency).get(session.agency_id)

    if body.role in ("agency_admin", "agency_member"):
        # Staff must share the agency's email domain - clients are
        # external by definition, so this only applies to staff roles.
        # Agencies that predate this feature (agency.email_domain is
        # None) skip the check entirely rather than retroactively
        # blocking invites for something that was never asked of them.
        if agency.email_domain:
            invited_domain = body.email.split("@")[-1].lower()
            if invited_domain != agency.email_domain:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    f"Staff invites must use an @{agency.email_domain} email address to match your "
                    f"agency's domain. \"{body.email}\" doesn't match.",
                )

        # Client contacts don't count toward seats - only staff do. Checked
        # here (invite time) rather than at accept time, so an admin finds
        # out immediately rather than after the invitee has already gone
        # through the whole signup flow.
        seats_used = (
            db.query(func.count(models.AgencyMembership.id))
            .filter(models.AgencyMembership.agency_id == session.agency_id,
                    models.AgencyMembership.status != models.MembershipStatus.removed)
            .scalar()
        )
        if seats_used >= agency.seat_limit:
            raise HTTPException(
                status.HTTP_402_PAYMENT_REQUIRED,
                f"Your {agency.plan} plan is limited to {agency.seat_limit} seats "
                f"({seats_used} in use). Upgrade your plan to invite more team members.",
            )

    # "Resending an invite shouldn't duplicate it": look for an existing
    # PENDING invite for this exact (agency, email, role, client) slot first.
    # The partial unique index on invites backs this up at the DB level too -
    # if two admins click "invite" at the same instant, one INSERT wins and
    # the other hits IntegrityError, which we catch below and turn into a
    # clean "reused existing invite" response instead of a 500.
    existing = (
        db.query(models.Invite)
        .filter(
            models.Invite.agency_id == session.agency_id,
            models.Invite.email == body.email,
            models.Invite.role == body.role,
            models.Invite.client_id == body.client_id,
            models.Invite.status == models.InviteStatus.pending,
        )
        .first()
    )
    if existing:
        existing.token = new_invite_token()  # refresh token on resend
        db.commit()
        db.refresh(existing)
        sent = send_invite_email(to_email=existing.email, agency_name=agency.name,
                                  role=existing.role.value, token=existing.token)
        return _invite_created_response(existing, sent)

    invite = models.Invite(
        agency_id=session.agency_id,
        email=body.email,
        role=body.role,
        client_id=body.client_id,
        token=new_invite_token(),
        invited_by_user_id=session.user_id,
    )
    db.add(invite)
    try:
        db.commit()
    except IntegrityError:
        # Lost a race to another concurrent invite request for the same slot.
        db.rollback()
        existing = (
            db.query(models.Invite)
            .filter(
                models.Invite.agency_id == session.agency_id,
                models.Invite.email == body.email,
                models.Invite.role == body.role,
                models.Invite.client_id == body.client_id,
                models.Invite.status == models.InviteStatus.pending,
            )
            .first()
        )
        return _invite_created_response(existing, False)
    db.refresh(invite)
    sent = send_invite_email(to_email=invite.email, agency_name=agency.name,
                              role=invite.role.value, token=invite.token)
    return _invite_created_response(invite, sent)


@router.get("/preview/{token}")
def preview_invite(token: str, db: Session = Depends(get_db)):
    """
    Deliberately unauthenticated (same as accepting the invite itself is) -
    just enough for the acceptance form to know whether to show staff-
    flavored or client-flavored copy and fields BEFORE the person submits
    anything. Returns nothing beyond email/role - not agency internals.
    """
    invite = db.query(models.Invite).filter(models.Invite.token == token).first()
    if not invite or invite.status != models.InviteStatus.pending:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found or already used")
    return {"email": invite.email, "role": invite.role.value}


@router.post("/accept")
def accept_invite(body: schemas.AcceptInviteRequest, db: Session = Depends(get_db)):
    invite = db.query(models.Invite).filter(models.Invite.token == body.token).first()
    if not invite:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invalid invite token")

    # Atomic, race-safe accept: flip pending -> accepted with a conditional
    # UPDATE. Only the request that actually performs this transition (rows
    # matched == 1) gets to create the user/membership. A second, concurrent
    # "accept" for the same token (double click, retried request) will match
    # zero rows here and be told the invite was already used - it will never
    # create a second account.
    updated = (
        db.query(models.Invite)
        .filter(models.Invite.id == invite.id, models.Invite.status == models.InviteStatus.pending)
        .update({"status": models.InviteStatus.accepted})
    )
    db.commit()
    if updated == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Invite already used or revoked")

    # Identity is global by email: reuse the existing User row if this email
    # already has an account (e.g. accepting a second agency's invite for
    # someone who's already signed up elsewhere), otherwise create one.
    #
    # SECURITY: when reusing an existing account, the password they typed
    # MUST match that account's real password - previously this branch
    # skipped verification entirely and logged the caller into the existing
    # account regardless of what they typed, which is a real account-takeover
    # bug for anyone who could get a fresh invite link sent to that email.
    #
    # EXCEPTION: if that identity has been fully removed everywhere (no
    # active/standby membership in any agency, no active client membership
    # anywhere), their old password is treated as dead rather than a wall
    # nobody can get through - a fresh invite fully re-provisions the
    # account with a brand-new password. This is safe specifically because
    # "no active access anywhere" means the account isn't currently
    # protecting anything; if it were still active anywhere else, the
    # password check above stays mandatory.
    user = db.query(models.User).filter(models.User.email == invite.email).first()
    if user:
        if not verify_password(body.password, user.hashed_password):
            still_has_access = (
                db.query(models.AgencyMembership)
                .filter(models.AgencyMembership.user_id == user.id,
                        models.AgencyMembership.status != models.MembershipStatus.removed)
                .first()
                or db.query(models.ClientMembership)
                .filter(models.ClientMembership.user_id == user.id,
                        models.ClientMembership.status == models.MembershipStatus.active)
                .first()
            )
            if still_has_access:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "An account with this email already exists. Please sign in instead - "
                    "this invite has been used to grant access, but your existing password still applies.",
                )
            # Fully dormant identity - this invite resets it with a new name/password.
            user.name = body.name
            user.hashed_password = hash_password(body.password)
    else:
        user = models.User(email=invite.email, name=body.name,
                            hashed_password=hash_password(body.password))
        db.add(user)
        db.flush()

    # Receiving and clicking a real invite link IS proof of email ownership
    # - the same thing /auth/verify-email proves - so accepting an invite
    # satisfies the login's email-verification requirement automatically.
    # Never overwrites an earlier real verification timestamp.
    if not user.email_verified_at:
        user.email_verified_at = datetime.now(timezone.utc)

    if invite.role == models.InviteRole.client_user:
        exists = (
            db.query(models.ClientMembership)
            .filter(models.ClientMembership.user_id == user.id,
                    models.ClientMembership.client_id == invite.client_id)
            .first()
        )
        if not exists:
            db.add(models.ClientMembership(
                user_id=user.id, client_id=invite.client_id, agency_id=invite.agency_id,
                job_title=body.job_title, phone=body.phone,
            ))
        elif exists.status != models.MembershipStatus.active:
            # A prior membership for this exact client was deactivated -
            # a fresh invite re-provisions it rather than leaving a dead
            # row that silently blocks the new invite from doing anything.
            exists.status = models.MembershipStatus.active
    else:
        exists = (
            db.query(models.AgencyMembership)
            .filter(models.AgencyMembership.user_id == user.id,
                    models.AgencyMembership.agency_id == invite.agency_id)
            .first()
        )
        if not exists:
            db.add(models.AgencyMembership(
                user_id=user.id, agency_id=invite.agency_id,
                role=models.AgencyRole(invite.role.value),
                job_title=body.job_title, phone=body.phone,
            ))
        elif exists.status == models.MembershipStatus.removed:
            exists.status = models.MembershipStatus.active
            exists.role = models.AgencyRole(invite.role.value)

    invite.accepted_at = datetime.now(timezone.utc)
    notify_invite_accepted(db, agency_id=invite.agency_id, admin_user_id=invite.invited_by_user_id,
                            accepted_email=user.email, role=invite.role.value)
    if invite.role == models.InviteRole.client_user:
        client = db.query(models.Client).get(invite.client_id)
        notify_client_account_created(db, agency_id=invite.agency_id, admin_user_id=invite.invited_by_user_id,
                                       client_name=client.name, contact_email=user.email)
    db.commit()

    return {"login_token": create_login_token(user.id), "email": user.email}
