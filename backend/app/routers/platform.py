from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..auth import create_platform_token
from ..deps import get_login_user_id, get_platform_user_id

router = APIRouter(prefix="/platform", tags=["platform"])


class SuspendRequest(BaseModel):
    reason: str | None = None


class PlanOverrideRequest(BaseModel):
    plan: str | None = None
    seat_limit: int | None = None


@router.post("/session")
def create_platform_session(user_id: str = Depends(get_login_user_id), db: Session = Depends(get_db)):
    user = db.query(models.User).get(user_id)
    if not user or not user.is_superadmin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not a platform operator")
    return {"platform_token": create_platform_token(user.id)}


@router.get("/agencies")
def list_agencies(platform_user_id: str = Depends(get_platform_user_id), db: Session = Depends(get_db)):
    agencies = db.query(models.Agency).order_by(models.Agency.created_at.desc()).all()
    your_agency_ids = {
        m.agency_id for m in
        db.query(models.AgencyMembership).filter(models.AgencyMembership.user_id == platform_user_id).all()
    }
    result = []
    for a in agencies:
        seat_count = (
            db.query(func.count(models.AgencyMembership.id))
            .filter(models.AgencyMembership.agency_id == a.id,
                    models.AgencyMembership.status != models.MembershipStatus.removed)
            .scalar()
        )
        client_count = db.query(func.count(models.Client.id)).filter(models.Client.agency_id == a.id).scalar()
        project_count = db.query(func.count(models.Project.id)).filter(models.Project.agency_id == a.id).scalar()
        result.append({
            "id": a.id, "name": a.name, "plan": a.plan, "seat_limit": a.seat_limit,
            "seats_used": seat_count, "client_count": client_count, "project_count": project_count,
            "subscription_status": a.subscription_status, "suspended": a.suspended,
            "suspended_reason": a.suspended_reason, "created_at": a.created_at.isoformat(),
            "is_your_agency": a.id in your_agency_ids,
        })
    return result


@router.delete("/agencies/{agency_id}")
def delete_agency_permanently(agency_id: str, platform_user_id: str = Depends(get_platform_user_id),
                               db: Session = Depends(get_db)):
    """
    Permanently and irreversibly deletes an agency and everything that
    belongs to it. Unlike suspend/unsuspend (reversible, no data touched),
    this actually removes every row across every agency-scoped table.
    Deletion order matters - child rows that reference another agency-
    scoped table's own primary key have to go first, or the delete would
    hit a foreign-key violation. There is deliberately no "are you sure"
    prompt at this layer - that belongs in the UI, since this endpoint's
    whole reason to exist is to actually delete on request.
    """
    agency = db.query(models.Agency).get(agency_id)
    if not agency:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agency not found")

    is_own_agency = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.agency_id == agency_id, models.AgencyMembership.user_id == platform_user_id)
        .first()
        is not None
    )
    if is_own_agency:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "You can't delete your own agency from here - it would leave you with no way back into a normal "
            "account. Step down from superadmin first, then close the agency from its own settings instead.",
        )

    affected_user_ids = set()
    affected_user_ids.update(
        r[0] for r in db.query(models.AgencyMembership.user_id)
        .filter(models.AgencyMembership.agency_id == agency_id).all()
    )
    affected_user_ids.update(
        r[0] for r in db.query(models.ClientMembership.user_id)
        .filter(models.ClientMembership.agency_id == agency_id).all()
    )

    # Deepest/most-dependent tables first, Agency itself last.
    ordered_models = [
        models.TeamMessagePollVote, models.TeamMessagePollOption, models.TeamMessagePoll,
        models.TeamMessageReaction, models.TeamMessage,
        models.DirectMessageReaction, models.DirectMessage,
        models.IntakeSubmissionFile, models.IntakeFormSubmission, models.ProjectRequest,
        models.FormRequest, models.IntakeForm,
        models.ClientLogEntry, models.Notification,
        models.TaskDependency, models.TimerSession, models.TimeEntry, models.FileAttachment, models.Comment,
        models.RecurringTaskTemplate,
        models.ProjectTemplateTaskDependency, models.ProjectTemplateTask, models.ProjectTemplate,
        models.ProjectStandup, models.ProjectAssignment, models.Task, models.Project,
        models.ClientMembership, models.Client,
        models.Invite, models.SlackIntegration, models.WebhookSubscription, models.ApiKey, models.BillingReceipt,
        models.AgencyMembership,
    ]
    for model in ordered_models:
        db.query(model).filter(model.agency_id == agency_id).delete(synchronize_session=False)

        db.delete(agency)
    db.flush()

    orphaned_count = 0
    for user_id in affected_user_ids:
        has_other_agency = db.query(models.AgencyMembership).filter(
            models.AgencyMembership.user_id == user_id,
            models.AgencyMembership.status != models.MembershipStatus.removed,
        ).first()
        has_other_client = db.query(models.ClientMembership).filter(
            models.ClientMembership.user_id == user_id,
            models.ClientMembership.status != models.MembershipStatus.removed,
        ).first()
        if has_other_agency or has_other_client:
            continue

        user = db.query(models.User).get(user_id)
        if not user or user.deleted_at or user.is_superadmin:
            continue
        user.name = "Deleted User"
        user.email = f"deleted-{uuid.uuid4().hex[:12]}@deleted.agencydesk.local"
        user.hashed_password = uuid.uuid4().hex
        user.totp_enabled = False
        user.totp_secret = None
        user.deleted_at = datetime.now(timezone.utc)
        orphaned_count += 1

    db.commit()
    return {"status": "permanently deleted", "orphaned_accounts_freed": orphaned_count}


@router.post("/agencies/{agency_id}/suspend")
def suspend_agency(agency_id: str, body: SuspendRequest,
                    platform_user_id: str = Depends(get_platform_user_id), db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(agency_id)
    if not agency:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agency not found")
    agency.suspended = True
    agency.suspended_reason = body.reason
    db.commit()
    return {"status": "suspended"}


@router.post("/agencies/{agency_id}/unsuspend")
def unsuspend_agency(agency_id: str, platform_user_id: str = Depends(get_platform_user_id),
                      db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(agency_id)
    if not agency:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agency not found")
    agency.suspended = False
    agency.suspended_reason = None
    db.commit()
    return {"status": "unsuspended"}


@router.get("/agencies/{agency_id}")
def get_agency_detail(agency_id: str, platform_user_id: str = Depends(get_platform_user_id),
                       db: Session = Depends(get_db)):
    """
    Everything an operator would need to actually support/investigate one
    agency: its staff (with roles/status), its clients, and its projects -
    not just the summary counts the list view shows.
    """
    agency = db.query(models.Agency).get(agency_id)
    if not agency:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agency not found")

    members = (
        db.query(models.AgencyMembership, models.User)
        .join(models.User, models.AgencyMembership.user_id == models.User.id)
        .filter(models.AgencyMembership.agency_id == agency_id)
        .all()
    )
    clients = db.query(models.Client).filter(models.Client.agency_id == agency_id).all()
    projects = (
        db.query(models.Project, models.Client.name)
        .join(models.Client, models.Project.client_id == models.Client.id)
        .filter(models.Project.agency_id == agency_id)
        .all()
    )
    receipts = (
        db.query(models.BillingReceipt)
        .filter(models.BillingReceipt.agency_id == agency_id)
        .order_by(models.BillingReceipt.created_at.desc())
        .all()
    )

    return {
        "id": agency.id, "name": agency.name, "plan": agency.plan, "seat_limit": agency.seat_limit,
        "brand_name": agency.brand_name or agency.name, "logo_url": agency.logo_url,
        "stripe_connected": agency.stripe_customer_id is not None, "subscription_status": agency.subscription_status,
        "suspended": agency.suspended, "suspended_reason": agency.suspended_reason,
        "created_at": agency.created_at.isoformat(),
        # Every detail collected at signup, fully visible to the operator -
        # this was a real gap, none of it was exposed here before.
        "email_domain": agency.email_domain, "industry": agency.industry,
        "company_size": agency.company_size, "website": agency.website, "phone": agency.phone,
        "members": [
            {"user_id": u.id, "name": u.name, "email": u.email, "role": m.role.value, "status": m.status.value}
            for m, u in members
        ],
        "clients": [{"id": c.id, "name": c.name} for c in clients],
        "projects": [{"id": p.id, "name": p.name, "client_name": client_name} for p, client_name in projects],
        # Industry-standard billing summary - enough for an operator to
        # answer "did this agency pay, when, for what plan" without
        # exposing anything more invasive (no raw Stripe IDs, no card
        # details, which AgencyDesk never stores anyway).
        "billing_history": [
            {"payment_id": r.receipt_number, "plan": r.plan, "amount_cents": r.amount_cents,
             "currency": r.currency, "paid_at": r.created_at.isoformat(), "source": r.source}
            for r in receipts
        ],
    }


@router.patch("/agencies/{agency_id}/plan")
def override_agency_plan(agency_id: str, body: PlanOverrideRequest,
                          platform_user_id: str = Depends(get_platform_user_id), db: Session = Depends(get_db)):
    """
    Manual override for when there's no Stripe account configured yet, or
    for a handshake deal/support gesture that doesn't go through checkout
    at all - an operator can just set the plan and seat limit directly.
    """
    agency = db.query(models.Agency).get(agency_id)
    if not agency:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agency not found")
    if body.plan is not None:
        if body.plan not in ("free", "pro", "enterprise"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "plan must be free, pro, or enterprise")
        agency.plan = body.plan
    if body.seat_limit is not None:
        if body.seat_limit < 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "seat_limit must be at least 1")
        agency.seat_limit = body.seat_limit
    if body.plan is not None:
        from .billing import _create_receipt
        _create_receipt(db, agency_id=agency.id, description="Manual plan override by platform operator",
                         plan=agency.plan, amount_cents=0, source="manual_override",
                         created_by_user_id=platform_user_id)
    db.commit()
    return {"status": "updated", "plan": agency.plan, "seat_limit": agency.seat_limit}


@router.get("/stats")
def platform_stats(platform_user_id: str = Depends(get_platform_user_id), db: Session = Depends(get_db)):
    return {
        "total_agencies": db.query(func.count(models.Agency.id)).scalar(),
        "suspended_agencies": db.query(func.count(models.Agency.id)).filter(models.Agency.suspended == True).scalar(),  # noqa: E712
        "total_users": db.query(func.count(models.User.id)).filter(models.User.deleted_at.is_(None)).scalar(),
        "total_clients": db.query(func.count(models.Client.id)).scalar(),
        "total_projects": db.query(func.count(models.Project.id)).scalar(),
        "total_tasks": db.query(func.count(models.Task.id)).scalar(),
        "plans": {
            plan: db.query(func.count(models.Agency.id)).filter(models.Agency.plan == plan).scalar()
            for plan in ("free", "pro", "enterprise")
        },
    }



@router.get("/superadmins")
def list_superadmins(platform_user_id: str = Depends(get_platform_user_id), db: Session = Depends(get_db)):
    """
    Superadmin's sole purpose is seeing and managing OTHER agencies -
    not running one of their own. If someone wants to step away from
    that and go back to being a normal customer, this is how: any
    current superadmin can revoke any superadmin's privileges (their
    own included), demoting them straight back to whatever ordinary
    agency membership they already had, with zero residual platform
    access afterward.
    """
    admins = db.query(models.User).filter(models.User.is_superadmin.is_(True)).order_by(models.User.created_at).all()
    return [{"id": u.id, "name": u.name, "email": u.email, "is_you": u.id == platform_user_id} for u in admins]


@router.post("/superadmins/{user_id}/revoke")
def revoke_superadmin(user_id: str, platform_user_id: str = Depends(get_platform_user_id), db: Session = Depends(get_db)):
    total = db.query(func.count(models.User.id)).filter(models.User.is_superadmin.is_(True)).scalar()
    if total <= 1:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "You're the only superadmin left - revoking would leave the platform with no operator at all. "
            "Grant someone else superadmin first (via the make_superadmin script) before stepping away.",
        )
    target = db.query(models.User).get(user_id)
    if not target or not target.is_superadmin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That user isn't a superadmin")
    target.is_superadmin = False
    db.commit()
    return {"status": "revoked", "user_id": target.id, "revoked_self": target.id == platform_user_id}
