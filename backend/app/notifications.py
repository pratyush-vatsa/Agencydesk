"""
Notification triggers ("automations").

Each function here is called directly from the router code at the moment
the triggering write happens - e.g. notify_task_assigned() is called from
tasks.py right after an assignee_user_id changes. This keeps the trigger
logic co-located with the exact event it responds to and fully visible in
one small module, rather than a generic rule engine, which would be a lot
of machinery for what four concrete triggers need.

None of these ever raise - a notification failing to be created should
never break the request that triggered it.
"""
from sqlalchemy.orm import Session

from . import models


def _create(db: Session, *, agency_id: str, user_id: str, type: str, title: str,
            body: str = None, project_id: str = None, task_id: str = None):
    try:
        db.add(models.Notification(
            agency_id=agency_id, user_id=user_id, type=type, title=title, body=body,
            project_id=project_id, task_id=task_id,
        ))
        db.flush()
    except Exception:
        pass


def notify_task_assigned(db: Session, *, agency_id: str, assignee_user_id: str,
                          task_title: str, project_id: str, task_id: str):
    if not assignee_user_id:
        return
    _create(db, agency_id=agency_id, user_id=assignee_user_id, type="task_assigned",
            title="You were assigned a task", body=task_title,
            project_id=project_id, task_id=task_id)


def notify_comment_posted(db: Session, *, agency_id: str, recipient_user_ids: list[str],
                           author_name: str, task_title: str, project_id: str, task_id: str,
                           exclude_user_id: str = None):
    for uid in set(recipient_user_ids):
        if uid == exclude_user_id:
            continue
        _create(db, agency_id=agency_id, user_id=uid, type="comment_posted",
                title=f"{author_name} commented on \"{task_title}\"",
                project_id=project_id, task_id=task_id)


def notify_file_approval_changed(db: Session, *, agency_id: str, uploader_user_id: str,
                                  filename: str, approval_status: str, project_id: str, task_id: str):
    label = "approved" if approval_status == "approved" else "flagged as needing changes"
    _create(db, agency_id=agency_id, user_id=uploader_user_id, type="file_approval_changed",
            title=f"\"{filename}\" was {label}", project_id=project_id, task_id=task_id)


def notify_invite_accepted(db: Session, *, agency_id: str, admin_user_id: str,
                            accepted_email: str, role: str):
    _create(db, agency_id=agency_id, user_id=admin_user_id, type="invite_accepted",
            title=f"{accepted_email} accepted their invite", body=role.replace("_", " "))
