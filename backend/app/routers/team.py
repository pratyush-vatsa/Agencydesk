import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, require_agency_admin, SessionContext

router = APIRouter(tags=["team"])


class RoleChangeRequest(BaseModel):
    role: str  # agency_admin | agency_member


@router.get("/team/members")
def list_agency_members(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    """Every active agency_admin/agency_member in this agency, with names - used to populate
    assignee dropdowns and the team management page."""
    rows = (
        db.query(models.AgencyMembership, models.User)
        .join(models.User, models.AgencyMembership.user_id == models.User.id)
        .filter(models.AgencyMembership.agency_id == session.agency_id)
        .all()
    )
    return [
        {
            "user_id": u.id,
            "name": u.name,
            "email": u.email,
            "role": m.role.value,
            "status": m.status.value,
            "employee_id": m.employee_id,
            "department": m.department,
            "job_title": m.job_title,
            "phone": m.phone,
        }
        for m, u in rows
    ]


@router.get("/team/me")
def my_membership_profile(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    """A person's own record in the current agency, including the employee-
    record details they gave when accepting their invite - shown back to
    them in their own account, same data an admin sees for everyone."""
    membership = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == session.user_id,
                models.AgencyMembership.agency_id == session.agency_id)
        .first()
    )
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No membership found")
    return {
        "employee_id": membership.employee_id, "department": membership.department,
        "job_title": membership.job_title, "phone": membership.phone,
        "role": membership.role.value, "member_since": membership.created_at.isoformat(),
    }


@router.get("/projects/{project_id}/team")
def list_project_team(project_id: str, session: SessionContext = Depends(require_agency_staff),
                       db: Session = Depends(get_db)):
    """Who is currently assigned to this project (agency_admins can see/act on every
    project regardless of this list; this is specifically the agency_member assignment set)."""
    rows = (
        db.query(models.ProjectAssignment, models.User)
        .join(models.User, models.ProjectAssignment.user_id == models.User.id)
        .filter(models.ProjectAssignment.project_id == project_id,
                models.ProjectAssignment.agency_id == session.agency_id)
        .all()
    )
    return [{"user_id": u.id, "name": u.name, "email": u.email} for _, u in rows]


@router.patch("/team/members/{user_id}/role")
def change_member_role(user_id: str, body: RoleChangeRequest,
                        session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    if body.role not in ("agency_admin", "agency_member"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "role must be agency_admin or agency_member")
    membership = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == user_id, models.AgencyMembership.agency_id == session.agency_id)
        .first()
    )
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membership not found")
    if membership.user_id == session.user_id and body.role != "agency_admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't demote yourself")
    membership.role = models.AgencyRole(body.role)
    db.commit()
    return {"status": "updated", "role": membership.role.value}


EMPLOYEE_ID_PATTERN = re.compile(r"^EMP-\d{3,6}$")


class EmployeeRecordUpdate(BaseModel):
    employee_id: str | None = None
    department: str | None = None


@router.patch("/team/members/{user_id}/employee-record")
def set_employee_record(user_id: str, body: EmployeeRecordUpdate,
                         session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    """
    Employee ID and department are deliberately NOT collected at invite
    acceptance - they're assigned by the admin afterward, following a
    fixed format (EMP-### through EMP-######) rather than whatever an
    invitee might type in free-form at signup.
    """
    if body.employee_id is not None and not EMPLOYEE_ID_PATTERN.match(body.employee_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             "Employee ID must match the format EMP-### (3 to 6 digits), e.g. EMP-042")

    membership = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == user_id, models.AgencyMembership.agency_id == session.agency_id)
        .first()
    )
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")

    if body.employee_id is not None:
        membership.employee_id = body.employee_id
    if body.department is not None:
        membership.department = body.department
    db.commit()
    return {"status": "updated", "employee_id": membership.employee_id, "department": membership.department}


@router.get("/invites")
def list_invites(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    """All invites for this agency (any status) so admins can see what's pending and resend."""
    rows = (
        db.query(models.Invite)
        .filter(models.Invite.agency_id == session.agency_id)
        .order_by(models.Invite.created_at.desc())
        .all()
    )
    return [
        {
            "id": i.id, "email": i.email, "role": i.role.value, "status": i.status.value,
            "client_id": i.client_id, "token": i.token, "created_at": i.created_at.isoformat(),
        }
        for i in rows
    ]
