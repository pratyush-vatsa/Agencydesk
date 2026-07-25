from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..auth import verify_password
from ..deps import get_session, SessionContext
from ..notifications import (
    notify_client_account_deleted, notify_member_deleted_own_account, notify_agency_closed_last_admin_left,
)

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

    # Capture what's needed for notifications BEFORE scrubbing the name -
    # the whole point of scrubbing is that it happens after anyone who
    # needs to know has already been told, using the real name.
    client_memberships = (
        db.query(models.ClientMembership)
        .filter(models.ClientMembership.user_id == user.id,
                models.ClientMembership.status == models.MembershipStatus.active)
        .all()
    )
    affected_agencies = []
    for m in client_memberships:
        client_row = db.query(models.Client).get(m.client_id)
        affected_agencies.append((m.agency_id, client_row.name if client_row else "a client"))
    contact_name = user.name

    # Agency staff memberships get handled BEFORE the name is scrubbed too,
    # and each one gets a genuinely different outcome depending on role:
    #
    # agency_member: unassigned from every task/project (same as an admin
    # removing them), a system comment left on each affected task, admins
    # notified - the self-initiated equivalent of remove_agency_member.
    #
    # agency_admin, other admins still active: just removed, same as a
    # regular member - no cascade, since the agency still has leadership.
    #
    # agency_admin, the LAST active admin: the agency effectively closes -
    # every project (and everything hanging off its tasks) is deleted,
    # every other remaining staff membership in that agency is marked
    # removed too (their next session-refresh tick will 401 them out
    # within ~6 seconds - the same mechanism that already handles "access
    # was revoked," reused rather than needing a separate token-blacklist
    # to achieve "log everyone out"), and every client of that agency is
    # notified. Clients themselves are deliberately KEPT, not deleted -
    # preserves the business relationship record even though the agency's
    # operational side is gone.
    staff_memberships = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == user.id,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .all()
    )
    member_name = user.name

    for membership in staff_memberships:
        agency_id = membership.agency_id

        if membership.role == models.AgencyRole.agency_member:
            db.query(models.ProjectAssignment).filter(
                models.ProjectAssignment.agency_id == agency_id,
                models.ProjectAssignment.user_id == user.id,
            ).delete()

            orphaned_templates = (
                db.query(models.RecurringTaskTemplate)
                .filter(models.RecurringTaskTemplate.agency_id == agency_id,
                        models.RecurringTaskTemplate.assignee_user_id == user.id)
                .all()
            )
            for template in orphaned_templates:
                if template.current_task_id:
                    current_task = db.query(models.Task).get(template.current_task_id)
                    if current_task:
                        current_task.recurring_template_id = None
                db.delete(template)

            affected_tasks = (
                db.query(models.Task)
                .filter(models.Task.agency_id == agency_id, models.Task.assignee_user_id == user.id)
                .all()
            )
            for task in affected_tasks:
                task.assignee_user_id = None
                db.add(models.Comment(
                    agency_id=agency_id, task_id=task.id, author_user_id=user.id,
                    body=f"Unassigned automatically: {member_name} deleted their own account.",
                    visibility=models.Visibility.internal, is_system=True,
                ))
            db.flush()
            notify_member_deleted_own_account(db, agency_id=agency_id, member_name=member_name)

        elif membership.role == models.AgencyRole.agency_admin:
            other_active_admins = (
                db.query(models.AgencyMembership)
                .filter(models.AgencyMembership.agency_id == agency_id,
                        models.AgencyMembership.role == models.AgencyRole.agency_admin,
                        models.AgencyMembership.user_id != user.id,
                        models.AgencyMembership.status != models.MembershipStatus.removed)
                .first()
            )
            if not other_active_admins:
                # Last admin standing - the agency's projects don't survive this.
                project_ids = [
                    r[0] for r in db.query(models.Project.id).filter(models.Project.agency_id == agency_id).all()
                ]
                task_ids = [
                    r[0] for r in db.query(models.Task.id).filter(models.Task.agency_id == agency_id).all()
                ]
                if task_ids:
                    db.query(models.TaskDependency).filter(
                        (models.TaskDependency.task_id.in_(task_ids))
                        | (models.TaskDependency.depends_on_task_id.in_(task_ids))
                    ).delete(synchronize_session=False)
                    db.query(models.TimerSession).filter(models.TimerSession.task_id.in_(task_ids)).delete(synchronize_session=False)
                    db.query(models.TimeEntry).filter(models.TimeEntry.task_id.in_(task_ids)).delete(synchronize_session=False)
                    db.query(models.FileAttachment).filter(models.FileAttachment.task_id.in_(task_ids)).delete(synchronize_session=False)
                    db.query(models.Comment).filter(models.Comment.task_id.in_(task_ids)).delete(synchronize_session=False)
                # Chat history doesn't survive the closure either - both
                # explicitly requested, and has to happen BEFORE the
                # Project rows are deleted below, since TeamMessage.project_id
                # is a real foreign key to projects.id.
                team_message_ids = [
                    r[0] for r in db.query(models.TeamMessage.id)
                    .filter(models.TeamMessage.agency_id == agency_id).all()
                ]
                if team_message_ids:
                    db.query(models.TeamMessagePollVote).filter(
                        models.TeamMessagePollVote.poll_id.in_(
                            db.query(models.TeamMessagePoll.id)
                            .filter(models.TeamMessagePoll.message_id.in_(team_message_ids))
                        )
                    ).delete(synchronize_session=False)
                    db.query(models.TeamMessagePollOption).filter(
                        models.TeamMessagePollOption.poll_id.in_(
                            db.query(models.TeamMessagePoll.id)
                            .filter(models.TeamMessagePoll.message_id.in_(team_message_ids))
                        )
                    ).delete(synchronize_session=False)
                    db.query(models.TeamMessagePoll).filter(
                        models.TeamMessagePoll.message_id.in_(team_message_ids)
                    ).delete(synchronize_session=False)
                    db.query(models.TeamMessageReaction).filter(
                        models.TeamMessageReaction.message_id.in_(team_message_ids)
                    ).delete(synchronize_session=False)
                db.query(models.TeamMessage).filter(models.TeamMessage.agency_id == agency_id).delete(synchronize_session=False)

                direct_message_ids = [
                    r[0] for r in db.query(models.DirectMessage.id)
                    .filter(models.DirectMessage.agency_id == agency_id).all()
                ]
                if direct_message_ids:
                    db.query(models.DirectMessageReaction).filter(
                        models.DirectMessageReaction.message_id.in_(direct_message_ids)
                    ).delete(synchronize_session=False)
                db.query(models.DirectMessage).filter(models.DirectMessage.agency_id == agency_id).delete(synchronize_session=False)

                db.query(models.Task).filter(models.Task.agency_id == agency_id).delete(synchronize_session=False)
                db.query(models.ProjectAssignment).filter(models.ProjectAssignment.agency_id == agency_id).delete(synchronize_session=False)
                db.query(models.ClientLogEntry).filter(models.ClientLogEntry.agency_id == agency_id).delete(synchronize_session=False)
                db.query(models.RecurringTaskTemplate).filter(models.RecurringTaskTemplate.agency_id == agency_id).delete(synchronize_session=False)
                db.query(models.ProjectStandup).filter(models.ProjectStandup.agency_id == agency_id).delete(synchronize_session=False)
                db.query(models.Project).filter(models.Project.agency_id == agency_id).delete(synchronize_session=False)

                # Every OTHER remaining staff membership loses access too -
                # the "log everyone out" ask, achieved via the same
                # revoked-access path refresh-session already enforces.
                db.query(models.AgencyMembership).filter(
                    models.AgencyMembership.agency_id == agency_id,
                    models.AgencyMembership.user_id != user.id,
                    models.AgencyMembership.status != models.MembershipStatus.removed,
                ).update({models.AgencyMembership.status: models.MembershipStatus.removed}, synchronize_session=False)

                # Notifications don't survive the closure either - the
                # only ones left standing after this will be the fresh
                # "agency closed" ones created further below.
                db.query(models.Notification).filter(models.Notification.agency_id == agency_id).delete(synchronize_session=False)

                client_ids = [
                    r[0] for r in db.query(models.Client.id).filter(models.Client.agency_id == agency_id).all()
                ]
                db.flush()
                notify_agency_closed_last_admin_left(db, agency_id=agency_id, client_ids=client_ids)
            # else: other admins remain - this admin is just removed below, no cascade.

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

    for agency_id, client_name in affected_agencies:
        notify_client_account_deleted(db, agency_id=agency_id, client_name=client_name, contact_name=contact_name)
    db.commit()

    return {"status": "account deleted"}


@router.get("/details")
def get_account_details(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    """
    A single, industry-standard 'Account Details' view - everything the
    person submitted at signup/invite acceptance, shown back to them,
    matching what basically every real application does. Genuinely
    different content depending on role:
    - agency_admin also sees the agency's own signup details (industry,
      company size, website, phone, domain) - nobody had a way to see
      these except the platform superadmin before this.
    - agency_member sees their employee record (same data /team/me
      already exposes, folded into one consolidated view here).
    - client_user sees their own contact details plus the client
      company's info they're associated with.
    """
    user = db.query(models.User).get(session.user_id)
    details = {"name": user.name, "email": user.email, "role": session.role}

    if session.role == "agency_admin":
        agency = db.query(models.Agency).get(session.agency_id)
        details["agency"] = {
            "name": agency.name, "email_domain": agency.email_domain, "industry": agency.industry,
            "company_size": agency.company_size, "website": agency.website, "phone": agency.phone,
        }
    elif session.role == "agency_member":
        membership = (
            db.query(models.AgencyMembership)
            .filter(models.AgencyMembership.user_id == session.user_id,
                    models.AgencyMembership.agency_id == session.agency_id)
            .first()
        )
        if membership:
            details["employee_record"] = {
                "employee_id": membership.employee_id, "department": membership.department,
                "job_title": membership.job_title, "phone": membership.phone,
                "member_since": membership.created_at.isoformat(),
            }
    elif session.role == "client_user":
        membership = (
            db.query(models.ClientMembership)
            .filter(models.ClientMembership.user_id == session.user_id,
                    models.ClientMembership.client_id == session.client_id)
            .first()
        )
        client_row = db.query(models.Client).get(session.client_id)
        details["client_contact"] = {
            "job_title": membership.job_title if membership else None,
            "phone": membership.phone if membership else None,
            "member_since": membership.created_at.isoformat() if membership else None,
        }
        details["company"] = {
            "name": client_row.name if client_row else None,
            "website": client_row.website if client_row else None,
        }

    return details
