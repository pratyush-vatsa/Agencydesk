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
        })
    return result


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

    return {
        "id": agency.id, "name": agency.name, "plan": agency.plan, "seat_limit": agency.seat_limit,
        "stripe_customer_id": agency.stripe_customer_id, "subscription_status": agency.subscription_status,
        "suspended": agency.suspended, "suspended_reason": agency.suspended_reason,
        "created_at": agency.created_at.isoformat(),
        "members": [
            {"user_id": u.id, "name": u.name, "email": u.email, "role": m.role.value, "status": m.status.value}
            for m, u in members
        ],
        "clients": [{"id": c.id, "name": c.name} for c in clients],
        "projects": [{"id": p.id, "name": p.name, "client_name": client_name} for p, client_name in projects],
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
