"""
Notification triggers ("automations").

Each function here is called directly from the router code at the moment
the triggering write happens. None of these ever raise - a notification
failing to be created should never break the request that triggered it.

Visibility rule that runs through ALL of these: a client only ever gets
notified about something on a task/project that is actually client_visible
to them - never about internal work. Agency staff (admins in particular)
get notified about everything happening in their own agency, regardless of
internal/client-visible, since staff can see internal content anyway.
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


def _admin_user_ids(db: Session, agency_id: str, exclude_user_id: str = None) -> list[str]:
    q = (
        db.query(models.AgencyMembership.user_id)
        .filter(models.AgencyMembership.agency_id == agency_id,
                models.AgencyMembership.role == models.AgencyRole.agency_admin,
                models.AgencyMembership.status == models.MembershipStatus.active)
    )
    return [r[0] for r in q.all() if r[0] != exclude_user_id]


def _client_contact_user_ids(db: Session, client_id: str) -> list[str]:
    q = (
        db.query(models.ClientMembership.user_id)
        .filter(models.ClientMembership.client_id == client_id,
                models.ClientMembership.status == models.MembershipStatus.active)
    )
    return [r[0] for r in q.all()]


def notify_admins(db: Session, *, agency_id: str, title: str, body: str = None,
                   project_id: str = None, task_id: str = None, exclude_user_id: str = None):
    """'Admin gets notified about everything' - the generic fan-out every
    other trigger below also calls, so an admin never has to go looking for
    activity across every project/client individually."""
    for uid in _admin_user_ids(db, agency_id, exclude_user_id):
        _create(db, agency_id=agency_id, user_id=uid, type="admin_activity", title=title,
                body=body, project_id=project_id, task_id=task_id)


def notify_task_assigned(db: Session, *, agency_id: str, assignee_user_id: str,
                          task_title: str, project_id: str, task_id: str, actor_user_id: str = None):
    if assignee_user_id:
        _create(db, agency_id=agency_id, user_id=assignee_user_id, type="task_assigned",
                title="You were assigned a task", body=task_title,
                project_id=project_id, task_id=task_id)
    notify_admins(db, agency_id=agency_id, title=f"Task assigned: \"{task_title}\"",
                  project_id=project_id, task_id=task_id, exclude_user_id=actor_user_id)


def notify_task_status_changed(db: Session, *, agency_id: str, task, project, actor_user_id: str):
    """Client-visible task marked done -> tell the client. Always tell admins."""
    notify_admins(db, agency_id=agency_id,
                  title=f"\"{task.title}\" moved to {task.status.value.replace('_', ' ')}",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id)
    if task.visibility == models.Visibility.client_visible and task.status == models.TaskStatus.done:
        for uid in _client_contact_user_ids(db, project.client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="task_completed",
                    title=f"\"{task.title}\" is complete", project_id=project.id, task_id=task.id)


def notify_task_priority_changed(db: Session, *, agency_id: str, task, project, actor_user_id: str):
    """Client-visible task's priority changed -> tell the client (they only
    ever learn about priority on work they can already see). Always tell admins."""
    notify_admins(db, agency_id=agency_id,
                  title=f"\"{task.title}\" priority changed to {task.priority.value}",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id)
    if task.visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="task_priority_changed",
                    title=f"\"{task.title}\" priority is now {task.priority.value}",
                    project_id=project.id, task_id=task.id)


def notify_task_created(db: Session, *, agency_id: str, task, project, actor_user_id: str):
    notify_admins(db, agency_id=agency_id, title=f"New task: \"{task.title}\"",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id)


def notify_project_created(db: Session, *, agency_id: str, project, actor_user_id: str):
    notify_admins(db, agency_id=agency_id, title=f"New project: \"{project.name}\"",
                  project_id=project.id, exclude_user_id=actor_user_id)


def notify_comment_posted(db: Session, *, agency_id: str, task, project, author, body_text: str,
                           visibility, actor_user_id: str):
    """Client commented -> notify the assigned agency_member AND all admins.
    Staff commented on a client-visible task -> notify the client contacts."""
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="comment_posted",
                title=f"{author.name} commented on \"{task.title}\"",
                project_id=project.id, task_id=task.id)

    if visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            if uid == actor_user_id:
                continue
            _create(db, agency_id=agency_id, user_id=uid, type="comment_posted",
                    title=f"New comment on \"{task.title}\"", project_id=project.id, task_id=task.id)

    notify_admins(db, agency_id=agency_id, title=f"{author.name} commented on \"{task.title}\"",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id)


def notify_file_approval_changed(db: Session, *, agency_id: str, uploader_user_id: str,
                                  filename: str, approval_status: str, project_id: str, task_id: str):
    label = "approved" if approval_status == "approved" else "flagged as needing changes"
    _create(db, agency_id=agency_id, user_id=uploader_user_id, type="file_approval_changed",
            title=f"\"{filename}\" was {label}", project_id=project_id, task_id=task_id)
    notify_admins(db, agency_id=agency_id, title=f"\"{filename}\" was {label}",
                  project_id=project_id, task_id=task_id)


def notify_invite_accepted(db: Session, *, agency_id: str, admin_user_id: str,
                            accepted_email: str, role: str):
    _create(db, agency_id=agency_id, user_id=admin_user_id, type="invite_accepted",
            title=f"{accepted_email} accepted their invite", body=role.replace("_", " "))


def notify_client_account_created(db: Session, *, agency_id: str, admin_user_id: str,
                                   client_name: str, contact_email: str):
    """Distinct from the generic invite-accepted notice - this is specifically
    'a client just got portal access', which is the moment an admin would
    want to go send them an intake/project-request form."""
    _create(db, agency_id=agency_id, user_id=admin_user_id, type="client_account_created",
            title=f"{contact_email} created their account", body=f"Client contact for {client_name}")


def notify_form_sent(db: Session, *, agency_id: str, client_id: str, form_title: str):
    for uid in _client_contact_user_ids(db, client_id):
        _create(db, agency_id=agency_id, user_id=uid, type="form_sent",
                title=f"New form to fill out: \"{form_title}\"")


def notify_form_submitted(db: Session, *, agency_id: str, form_title: str, client_name: str):
    notify_admins(db, agency_id=agency_id, title=f"{client_name} submitted \"{form_title}\"")


def notify_project_request_reviewed(db: Session, *, agency_id: str, submitter_user_id: str,
                                     project_name: str, accepted: bool):
    verb = "accepted" if accepted else "declined"
    _create(db, agency_id=agency_id, user_id=submitter_user_id, type="project_request_reviewed",
            title=f"Your project request \"{project_name}\" was {verb}")


def notify_client_message(db: Session, *, agency_id: str, client_id: str, sender_is_client: bool,
                           sender_name: str, actor_user_id: str):
    """A chat message in the client log - notify whichever side didn't send it."""
    if sender_is_client:
        notify_admins(db, agency_id=agency_id, title=f"New message from {sender_name}",
                      exclude_user_id=actor_user_id)
    else:
        for uid in _client_contact_user_ids(db, client_id):
            if uid == actor_user_id:
                continue
            _create(db, agency_id=agency_id, user_id=uid, type="client_message",
                    title=f"New message from {sender_name}")


def notify_task_due_tomorrow(db: Session, *, agency_id: str, task, project):
    """Called by the background reminder loop (main.py), never from a
    request handler - reminders fire on a schedule, not on a user action."""
    if task.assignee_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_due_soon",
                title=f"\"{task.title}\" is due tomorrow", project_id=project.id, task_id=task.id)
    notify_admins(db, agency_id=agency_id, title=f"\"{task.title}\" is due tomorrow",
                  project_id=project.id, task_id=task.id)
