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
