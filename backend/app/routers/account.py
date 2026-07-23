from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..auth import verify_password
from ..deps import get_session, SessionContext

router = APIRouter(prefix="/account", tags=["account"])


class DeleteAccountRequest(BaseModel):
    password: str


@router.get("/export")
def export_my_data(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    user = db.query(models.User).get(session.user_id)

    agency_memberships = [
        {"agency_id": m.agency_id, "role": m.role.value, "status": m.status.value}
        for m in user.agency_memberships
    ]
    client_memberships = [
        {"client_id": m.client_id, "agency_id": m.agency_id, "status": m.status.value}
        for m in user.client_memberships
    ]
    comments = [
        {"id": c.id, "task_id": c.task_id, "body": c.body, "visibility": c.visibility.value,
         "created_at": c.created_at.isoformat()}
        for c in db.query(models.Comment).filter(models.Comment.author_user_id == user.id).all()
    ]
    time_entries = [
        {"id": t.id, "task_id": t.task_id, "duration_minutes": t.duration_minutes, "note": t.note,
         "date": t.date.isoformat()}
        for t in db.query(models.TimeEntry).filter(models.TimeEntry.user_id == user.id).all()
    ]
    files = [
        {"id": f.id, "task_id": f.task_id, "filename": f.filename, "created_at": f.created_at.isoformat()}
        for f in db.query(models.FileAttachment).filter(models.FileAttachment.uploaded_by_user_id == user.id).all()
    ]

    return {
        "profile": {
            "id": user.id, "email": user.email, "name": user.name,
            "created_at": user.created_at.isoformat(),
            "email_verified": user.email_verified_at is not None,
            "tos_accepted_at": user.tos_accepted_at.isoformat() if user.tos_accepted_at else None,
        },
        "agency_memberships": agency_memberships,
        "client_memberships": client_memberships,
        "authored_comments": comments,
        "logged_time_entries": time_entries,
        "uploaded_files": files,
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/delete")
def delete_my_account(body: DeleteAccountRequest, session: SessionContext = Depends(get_session),
                       db: Session = Depends(get_db)):
    user = db.query(models.User).get(session.user_id)
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect password")

    anonymous_email = f"deleted-{uuid.uuid4().hex[:12]}@deleted.agencydesk.local"
    user.name = "Deleted User"
    user.email = anonymous_email
    user.hashed_password = uuid.uuid4().hex
    user.totp_enabled = False
    user.totp_secret = None
    user.deleted_at = datetime.now(timezone.utc)

    for m in db.query(models.AgencyMembership).filter(models.AgencyMembership.user_id == user.id).all():
        m.status = models.MembershipStatus.removed
    for m in db.query(models.ClientMembership).filter(models.ClientMembership.user_id == user.id).all():
        m.status = models.MembershipStatus.removed

    db.commit()
    return {"status": "account deleted"}
