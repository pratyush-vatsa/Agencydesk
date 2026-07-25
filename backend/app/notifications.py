"""
Notification triggers ("automations").

Each function here is called directly from the router code at the moment
the triggering write happens. None of these ever raise - a notification
failing to be created should never break the request that triggered it.

Every notification carries a `detail` dict with the actual context (who did
it, what changed from/to, who held the task before) so the UI can show that
on hover instead of a bare one-line title like "You were assigned a task"
that gives no sense of who assigned it or why.

Visibility rule that runs through ALL of these: a client only ever gets
notified about something on a task that is actually client_visible to them
- never about internal work. Agency staff (admins in particular) get
notified about everything happening in their own agency, regardless of
internal/client-visible, since staff can see internal content anyway.
"""
from sqlalchemy.orm import Session

from . import models
from .webhook_service import dispatch_event
from .slack_service import post_to_slack


def _create(db: Session, *, agency_id: str, user_id: str, type: str, title: str,
            body: str = None, project_id: str = None, task_id: str = None, detail: dict = None):
    try:
        db.add(models.Notification(
            agency_id=agency_id, user_id=user_id, type=type, title=title, body=body,
            project_id=project_id, task_id=task_id, detail=detail,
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


def _name(db: Session, user_id: str) -> str:
    if not user_id:
        return "Someone"
    u = db.query(models.User).get(user_id)
    return u.name if u else "Someone"


def notify_admins(db: Session, *, agency_id: str, title: str, body: str = None,
                   project_id: str = None, task_id: str = None, exclude_user_id: str = None,
                   detail: dict = None):
    """'Admin gets notified about everything' - the generic fan-out every
    other trigger below also calls."""
    for uid in _admin_user_ids(db, agency_id, exclude_user_id):
        _create(db, agency_id=agency_id, user_id=uid, type="admin_activity", title=title,
                body=body, project_id=project_id, task_id=task_id, detail=detail)


# ---- tasks ----

def notify_task_created(db: Session, *, agency_id: str, task, project, actor_user_id: str):
    actor = _name(db, actor_user_id)
    notify_admins(db, agency_id=agency_id, title=f"New task: \"{task.title}\"",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id,
                  detail={"actor": actor, "project": project.name})
    if task.assignee_user_id:
        notify_task_assigned(db, agency_id=agency_id, assignee_user_id=task.assignee_user_id,
                              task_title=task.title, project_id=project.id, task_id=task.id,
                              actor_user_id=actor_user_id, previous_assignee_id=None)
    post_to_slack(db, agency_id=agency_id, text=f"\U0001F4CB New task in *{project.name}*: {task.title}")
    dispatch_event(db, agency_id=agency_id, event_type="task.created",
                   data={"task_id": task.id, "title": task.title, "project_id": project.id})


def notify_task_assigned(db: Session, *, agency_id: str, assignee_user_id: str, task_title: str,
                          project_id: str, task_id: str, actor_user_id: str = None,
                          previous_assignee_id: str = None):
    actor = _name(db, actor_user_id)
    detail = {"actor": actor, "task": task_title}
    if previous_assignee_id:
        detail["previous_assignee"] = _name(db, previous_assignee_id)

    if assignee_user_id:
        _create(db, agency_id=agency_id, user_id=assignee_user_id, type="task_assigned",
                title=f"{actor} assigned you \"{task_title}\"", body=task_title,
                project_id=project_id, task_id=task_id, detail=detail)
    if previous_assignee_id and previous_assignee_id != assignee_user_id:
        _create(db, agency_id=agency_id, user_id=previous_assignee_id, type="task_unassigned",
                title=f"{actor} moved \"{task_title}\" to someone else", body=task_title,
                project_id=project_id, task_id=task_id,
                detail={"actor": actor, "task": task_title, "new_assignee": _name(db, assignee_user_id)})
    notify_admins(db, agency_id=agency_id, title=f"Task assigned: \"{task_title}\"",
                  project_id=project_id, task_id=task_id, exclude_user_id=actor_user_id, detail=detail)


def notify_task_status_changed(db: Session, *, agency_id: str, task, project, actor_user_id: str,
                                previous_status: str):
    actor = _name(db, actor_user_id)
    detail = {"actor": actor, "task": task.title, "from": previous_status, "to": task.status.value}
    notify_admins(db, agency_id=agency_id,
                  title=f"\"{task.title}\" moved to {task.status.value.replace('_', ' ')}",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_status_changed",
                title=f"\"{task.title}\" is now {task.status.value.replace('_', ' ')}",
                project_id=project.id, task_id=task.id, detail=detail)
    if task.visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="task_status_changed",
                    title=f"\"{task.title}\" is now {task.status.value.replace('_', ' ')}",
                    project_id=project.id, task_id=task.id, detail=detail)
    dispatch_event(db, agency_id=agency_id, event_type="task.status_changed",
                   data={"task_id": task.id, "title": task.title, "from": previous_status, "to": task.status.value})
    post_to_slack(db, agency_id=agency_id,
                  text=f"\U0001F504 *{task.title}* moved to *{task.status.value.replace('_', ' ')}*")


def notify_task_priority_changed(db: Session, *, agency_id: str, task, project, actor_user_id: str,
                                  previous_priority: str):
    actor = _name(db, actor_user_id)
    detail = {"actor": actor, "task": task.title, "from": previous_priority, "to": task.priority.value}
    notify_admins(db, agency_id=agency_id, title=f"\"{task.title}\" priority changed to {task.priority.value}",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_priority_changed",
                title=f"\"{task.title}\" priority is now {task.priority.value}",
                project_id=project.id, task_id=task.id, detail=detail)
    if task.visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="task_priority_changed",
                    title=f"\"{task.title}\" priority is now {task.priority.value}",
                    project_id=project.id, task_id=task.id, detail=detail)


def notify_task_deleted(db: Session, *, agency_id: str, task_title: str, assignee_user_id: str,
                         project_id: str | None, actor_user_id: str):
    """The assignee gets told BEFORE the task itself is gone (called after
    the delete commits, but with the title/project captured beforehand) -
    same principle as every other deletion notification in this app."""
    actor = _name(db, actor_user_id)
    _create(db, agency_id=agency_id, user_id=assignee_user_id, type="task_deleted",
            title=f"{actor} deleted \"{task_title}\", which was assigned to you",
            project_id=project_id, detail={"actor": actor, "task": task_title})


def notify_task_due_date_changed(db: Session, *, agency_id: str, task, project, actor_user_id: str,
                                  previous_due_date):
    actor = _name(db, actor_user_id)
    new_due = task.due_date.isoformat() if task.due_date else None
    detail = {"actor": actor, "task": task.title,
              "from": previous_due_date.isoformat() if previous_due_date else None, "to": new_due}
    title = f"\"{task.title}\" due date is now {new_due}" if new_due else f"\"{task.title}\" due date was cleared"
    notify_admins(db, agency_id=agency_id, title=title, project_id=project.id, task_id=task.id,
                  exclude_user_id=actor_user_id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_due_date_changed",
                title=title, project_id=project.id, task_id=task.id, detail=detail)
    if task.visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="task_due_date_changed",
                    title=title, project_id=project.id, task_id=task.id, detail=detail)


def notify_task_start_date_changed(db: Session, *, agency_id: str, task, project, actor_user_id: str,
                                    previous_start_date):
    """Mirrors notify_task_due_date_changed exactly, for the start date -
    used by the project-date cascade below (shifting a project's start
    date shifts every task's start AND due date, and both deserve the same
    'client sees this if the task is client-visible' treatment)."""
    actor = _name(db, actor_user_id)
    new_start = task.start_date.isoformat() if task.start_date else None
    detail = {"actor": actor, "task": task.title,
              "from": previous_start_date.isoformat() if previous_start_date else None, "to": new_start}
    title = f"\"{task.title}\" start date is now {new_start}" if new_start else f"\"{task.title}\" start date was cleared"
    notify_admins(db, agency_id=agency_id, title=title, project_id=project.id, task_id=task.id,
                  exclude_user_id=actor_user_id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_start_date_changed",
                title=title, project_id=project.id, task_id=task.id, detail=detail)
    if task.visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="task_start_date_changed",
                    title=title, project_id=project.id, task_id=task.id, detail=detail)


def notify_task_visibility_changed(db: Session, *, agency_id: str, task, project, actor_user_id: str,
                                    previous_visibility: str):
    """
    Switching internal<->client_visible is one of the highest-stakes edits
    a task can get - it changes who can even see the thing exists. The
    assignee and admins hear about it regardless of direction; the client
    only gets pulled in if the task is NOW client-visible (there's nothing
    to tell them if it just became internal - they simply stop seeing it,
    same as any other client-visibility gate in this app).
    """
    actor = _name(db, actor_user_id)
    new_visibility = task.visibility.value
    title = f"\"{task.title}\" is now {new_visibility.replace('_', ' ')}"
    detail = {"actor": actor, "task": task.title, "from": previous_visibility, "to": new_visibility}

    notify_admins(db, agency_id=agency_id, title=title, project_id=project.id, task_id=task.id,
                  exclude_user_id=actor_user_id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_visibility_changed",
                title=title, project_id=project.id, task_id=task.id, detail=detail)
    if task.visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="task_visibility_changed",
                    title=f"\"{task.title}\" is now visible to you", project_id=project.id, task_id=task.id,
                    detail=detail)


def notify_dependency_added(db: Session, *, agency_id: str, task, blocker_title: str, project, actor_user_id: str):
    actor = _name(db, actor_user_id)
    title = f"\"{task.title}\" now depends on \"{blocker_title}\""
    detail = {"actor": actor, "task": task.title, "depends_on": blocker_title}
    notify_admins(db, agency_id=agency_id, title=title, project_id=project.id, task_id=task.id,
                  exclude_user_id=actor_user_id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="dependency_added",
                title=title, project_id=project.id, task_id=task.id, detail=detail)


def notify_dependency_removed(db: Session, *, agency_id: str, task, blocker_title: str, project, actor_user_id: str):
    actor = _name(db, actor_user_id)
    title = f"\"{task.title}\" no longer depends on \"{blocker_title}\""
    detail = {"actor": actor, "task": task.title, "removed_dependency": blocker_title}
    notify_admins(db, agency_id=agency_id, title=title, project_id=project.id, task_id=task.id,
                  exclude_user_id=actor_user_id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="dependency_removed",
                title=title, project_id=project.id, task_id=task.id, detail=detail)


def notify_timer_started(db: Session, *, agency_id: str, task, project, actor_user_id: str, actor_role: str):
    """
    Two different, both real, directions:
    - Someone OTHER than the assignee starts a timer on a task (e.g. an
      admin double-checking effort, or a colleague pitching in) - the
      assignee should know time is actively being logged against their
      task by someone else.
    - A regular agency_member starts logging time (the far more common
      case - someone starting a timer on their OWN assigned task) - the
      admin should be told, so they can see effort as it happens rather
      than only once it's submitted for approval.
    """
    actor = _name(db, actor_user_id)
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="timer_started",
                title=f"{actor} started a timer on \"{task.title}\"",
                project_id=project.id, task_id=task.id, detail={"actor": actor, "task": task.title})
    if actor_role != "agency_admin":
        notify_admins(db, agency_id=agency_id, title=f"{actor} started logging time on \"{task.title}\"",
                      project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id,
                      detail={"actor": actor, "task": task.title})


def notify_project_deleted(db: Session, *, agency_id: str, project_name: str, member_ids: set,
                            client_id: str, actor_user_id: str):
    actor = _name(db, actor_user_id)
    for uid in member_ids:
        if uid == actor_user_id:
            continue
        _create(db, agency_id=agency_id, user_id=uid, type="project_deleted",
                title=f"{actor} deleted the project \"{project_name}\" - you've been unassigned from it",
                detail={"actor": actor, "project": project_name})

    for uid in _client_contact_user_ids(db, client_id):
        _create(db, agency_id=agency_id, user_id=uid, type="project_deleted",
                title=f"The project \"{project_name}\" has been removed",
                detail={"project": project_name})


def notify_unassigned_from_project(db: Session, *, agency_id: str, project_name: str, member_user_id: str,
                                    actor_user_id: str, tasks_reopened: int):
    actor = _name(db, actor_user_id)
    detail = {"actor": actor, "project": project_name, "tasks_reopened": tasks_reopened}
    _create(db, agency_id=agency_id, user_id=member_user_id, type="unassigned_from_project",
            title=f"{actor} removed you from \"{project_name}\"", detail=detail)


def notify_task_due_tomorrow(db: Session, *, agency_id: str, task, project):
    detail = {"task": task.title}
    if task.assignee_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_due_soon",
                title=f"\"{task.title}\" is due tomorrow", project_id=project.id, task_id=task.id, detail=detail)
    notify_admins(db, agency_id=agency_id, title=f"\"{task.title}\" is due tomorrow",
                  project_id=project.id, task_id=task.id, detail=detail)


# ---- projects ----

def notify_project_created(db: Session, *, agency_id: str, project, actor_user_id: str):
    actor = _name(db, actor_user_id)
    notify_admins(db, agency_id=agency_id, title=f"New project: \"{project.name}\"",
                  project_id=project.id, exclude_user_id=actor_user_id, detail={"actor": actor})
    for uid in _client_contact_user_ids(db, project.client_id):
        _create(db, agency_id=agency_id, user_id=uid, type="project_created",
                title=f"A new project has been started: \"{project.name}\"",
                project_id=project.id, detail={"project": project.name})
    post_to_slack(db, agency_id=agency_id, text=f"\U0001F680 New project created: *{project.name}*")
    dispatch_event(db, agency_id=agency_id, event_type="project.created",
                   data={"project_id": project.id, "name": project.name})


def notify_project_due_date_changed(db: Session, *, agency_id: str, project, actor_user_id: str, previous_due_date):
    """
    A project's expected due date has no internal/client-visible split -
    the client sees it the same as staff do - so this notifies EVERYONE
    with access to the project: admins, every assigned staff member, and
    every client contact, not just admins the way a purely-internal change
    would.
    """
    actor = _name(db, actor_user_id)
    new_due = project.due_date.isoformat() if project.due_date else None
    old_due = previous_due_date.isoformat() if previous_due_date else None
    title = (f"\"{project.name}\"'s expected due date is now {new_due}" if new_due
             else f"\"{project.name}\"'s expected due date was cleared")
    detail = {"actor": actor, "project": project.name, "from": old_due, "to": new_due}

    notify_admins(db, agency_id=agency_id, title=title, project_id=project.id,
                  exclude_user_id=actor_user_id, detail=detail)

    assigned_user_ids = {
        r[0] for r in db.query(models.ProjectAssignment.user_id)
        .filter(models.ProjectAssignment.project_id == project.id).all()
    }
    for uid in assigned_user_ids:
        if uid == actor_user_id:
            continue
        _create(db, agency_id=agency_id, user_id=uid, type="project_due_date_changed",
                title=title, project_id=project.id, detail=detail)

    for uid in _client_contact_user_ids(db, project.client_id):
        _create(db, agency_id=agency_id, user_id=uid, type="project_due_date_changed",
                title=title, project_id=project.id, detail=detail)


def notify_project_member_assigned(db: Session, *, agency_id: str, project, member_user_id: str,
                                    actor_user_id: str):
    actor = _name(db, actor_user_id)
    detail = {"actor": actor, "project": project.name}
    _create(db, agency_id=agency_id, user_id=member_user_id, type="project_assigned",
            title=f"{actor} added you to \"{project.name}\"", project_id=project.id, detail=detail)
    notify_admins(db, agency_id=agency_id, title=f"{_name(db, member_user_id)} was added to \"{project.name}\"",
                  project_id=project.id, exclude_user_id=actor_user_id, detail=detail)


# ---- comments ----

def notify_comment_posted(db: Session, *, agency_id: str, task, project, author, body_text: str,
                           visibility, actor_user_id: str):
    detail = {"actor": author.name, "task": task.title, "comment": body_text[:140]}
    if task.assignee_user_id and task.assignee_user_id != actor_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="comment_posted",
                title=f"{author.name} commented on \"{task.title}\"",
                project_id=project.id, task_id=task.id, detail=detail)

    if task.visibility == models.Visibility.client_visible and visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            if uid == actor_user_id:
                continue
            _create(db, agency_id=agency_id, user_id=uid, type="comment_posted",
                    title=f"New comment on \"{task.title}\"", project_id=project.id, task_id=task.id, detail=detail)

    notify_admins(db, agency_id=agency_id, title=f"{author.name} commented on \"{task.title}\"",
                  project_id=project.id, task_id=task.id, exclude_user_id=actor_user_id, detail=detail)
    dispatch_event(db, agency_id=agency_id, event_type="comment.posted",
                   data={"task_id": task.id, "author": author.name, "comment": body_text[:280]})
    post_to_slack(db, agency_id=agency_id,
                  text=f"\U0001F4AC {author.name} commented on *{task.title}*: {body_text[:200]}")


# ---- files ----

def notify_file_uploaded(db: Session, *, agency_id: str, uploader, task, project, filename: str,
                          visibility):
    detail = {"actor": uploader.name, "task": task.title, "file": filename}
    notify_admins(db, agency_id=agency_id, title=f"{uploader.name} uploaded \"{filename}\"",
                  project_id=project.id, task_id=task.id, exclude_user_id=uploader.id, detail=detail)
    if task.assignee_user_id and task.assignee_user_id != uploader.id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="file_uploaded",
                title=f"{uploader.name} uploaded \"{filename}\" on \"{task.title}\"",
                project_id=project.id, task_id=task.id, detail=detail)
    if visibility == models.Visibility.client_visible and task.visibility == models.Visibility.client_visible:
        for uid in _client_contact_user_ids(db, project.client_id):
            if uid == uploader.id:
                continue
            _create(db, agency_id=agency_id, user_id=uid, type="file_uploaded",
                    title=f"New file on \"{task.title}\": {filename}",
                    project_id=project.id, task_id=task.id, detail=detail)


def notify_file_approval_changed(db: Session, *, agency_id: str, uploader_user_id: str,
                                  filename: str, approval_status: str, project_id: str, task_id: str,
                                  assignee_user_id: str = None, reviewer_name: str = None):
    label = "approved" if approval_status == "approved" else "flagged as needing changes"
    detail = {"file": filename, "status": approval_status, "actor": reviewer_name}
    _create(db, agency_id=agency_id, user_id=uploader_user_id, type="file_approval_changed",
            title=f"\"{filename}\" was {label}", project_id=project_id, task_id=task_id, detail=detail)
    if assignee_user_id and assignee_user_id != uploader_user_id:
        _create(db, agency_id=agency_id, user_id=assignee_user_id, type="file_approval_changed",
                title=f"\"{filename}\" was {label}", project_id=project_id, task_id=task_id, detail=detail)
    notify_admins(db, agency_id=agency_id, title=f"\"{filename}\" was {label}",
                  project_id=project_id, task_id=task_id, detail=detail)


# ---- time entries ----

def notify_time_logged(db: Session, *, agency_id: str, logger_name: str, task, project,
                        duration_minutes: int, logger_user_id: str, assignee_user_id: str = None):
    hours = round(duration_minutes / 60, 1)
    detail = {"actor": logger_name, "task": task.title, "hours": hours}
    notify_admins(db, agency_id=agency_id, title=f"{logger_name} logged {hours}h on \"{task.title}\"",
                  project_id=project.id, task_id=task.id, exclude_user_id=logger_user_id, detail=detail)
    if assignee_user_id and assignee_user_id != logger_user_id:
        _create(db, agency_id=agency_id, user_id=assignee_user_id, type="time_logged",
                title=f"{logger_name} logged {hours}h on \"{task.title}\"",
                project_id=project.id, task_id=task.id, detail=detail)


def notify_time_entry_reviewed(db: Session, *, agency_id: str, logger_user_id: str, task_title: str,
                                approval_status: str, reviewer_name: str, task_id: str, project_id: str):
    label = "approved" if approval_status == "approved" else "rejected"
    _create(db, agency_id=agency_id, user_id=logger_user_id, type="time_entry_reviewed",
            title=f"{reviewer_name} {label} your logged time on \"{task_title}\"",
            task_id=task_id, project_id=project_id,
            detail={"actor": reviewer_name, "task": task_title, "status": approval_status})


# ---- invites / accounts ----

def notify_invite_accepted(db: Session, *, agency_id: str, admin_user_id: str,
                            accepted_email: str, role: str):
    _create(db, agency_id=agency_id, user_id=admin_user_id, type="invite_accepted",
            title=f"{accepted_email} accepted their invite", body=role.replace("_", " "),
            detail={"email": accepted_email, "role": role})


def notify_client_account_created(db: Session, *, agency_id: str, admin_user_id: str,
                                   client_name: str, contact_email: str):
    _create(db, agency_id=agency_id, user_id=admin_user_id, type="client_account_created",
            title=f"{contact_email} created their account", body=f"Client contact for {client_name}",
            detail={"email": contact_email, "client": client_name})


# ---- intake forms / project requests ----

def notify_form_sent(db: Session, *, agency_id: str, client_id: str, form_title: str):
    for uid in _client_contact_user_ids(db, client_id):
        _create(db, agency_id=agency_id, user_id=uid, type="form_sent",
                title=f"New form to fill out: \"{form_title}\"", detail={"form": form_title})


def notify_form_submitted(db: Session, *, agency_id: str, form_title: str, client_name: str):
    notify_admins(db, agency_id=agency_id, title=f"{client_name} submitted \"{form_title}\"",
                  detail={"form": form_title, "client": client_name})


def notify_project_request_reviewed(db: Session, *, agency_id: str, submitter_user_id: str,
                                     project_name: str, accepted: bool):
    verb = "accepted" if accepted else "declined"
    _create(db, agency_id=agency_id, user_id=submitter_user_id, type="project_request_reviewed",
            title=f"Your project request \"{project_name}\" was {verb}",
            detail={"project": project_name, "status": verb})


def notify_member_put_on_standby(db: Session, *, agency_id: str, member_user_id: str, actor_user_id: str):
    actor = _name(db, actor_user_id)
    _create(db, agency_id=agency_id, user_id=member_user_id, type="put_on_standby",
            title=f"{actor} put you on standby",
            body="You've been unassigned from everything - you'll see projects again once reassigned.",
            detail={"actor": actor})


def notify_standup_reminder(db: Session, *, agency_id: str, project, member_user_id: str, meeting_link: str,
                             calendar_event_created: bool):
    detail = {"project": project.name}
    body = "Calendar invite sent" if calendar_event_created else (meeting_link or "No meeting link set")
    _create(db, agency_id=agency_id, user_id=member_user_id, type="standup_reminder",
            title=f"Standup starting soon: \"{project.name}\"", body=body, project_id=project.id, detail=detail)


def notify_recurring_task_created(db: Session, *, agency_id: str, assignee_user_id: str, title: str,
                                   frequency: str, actor_user_id: str):
    actor = _name(db, actor_user_id)
    cadence = "weekly" if frequency == "weekly" else "monthly"
    _create(db, agency_id=agency_id, user_id=assignee_user_id, type="recurring_task_created",
            title=f"{actor} set up a {cadence} recurring task for you: \"{title}\"",
            detail={"actor": actor, "title": title, "frequency": frequency})


def notify_recurring_task_deleted(db: Session, *, agency_id: str, assignee_user_id: str, title: str,
                                   actor_user_id: str):
    if not assignee_user_id:
        return
    actor = _name(db, actor_user_id)
    _create(db, agency_id=agency_id, user_id=assignee_user_id, type="recurring_task_deleted",
            title=f"{actor} removed the recurring task \"{title}\" that was assigned to you",
            detail={"actor": actor, "title": title})


def notify_standup_created(db: Session, *, agency_id: str, project, member_ids: set, meeting_link: str,
                            actor_user_id: str):
    actor = _name(db, actor_user_id)
    for uid in member_ids:
        if uid == actor_user_id:
            continue
        _create(db, agency_id=agency_id, user_id=uid, type="standup_created",
                title=f"{actor} scheduled a standup for \"{project.name}\"",
                body=meeting_link, project_id=project.id, detail={"actor": actor, "project": project.name})


def notify_standup_deleted(db: Session, *, agency_id: str, project, member_ids: set, actor_user_id: str):
    actor = _name(db, actor_user_id)
    for uid in member_ids:
        if uid == actor_user_id:
            continue
        _create(db, agency_id=agency_id, user_id=uid, type="standup_deleted",
                title=f"{actor} cancelled the standup for \"{project.name}\"",
                project_id=project.id, detail={"actor": actor, "project": project.name})


def notify_task_deadline_approaching(db: Session, *, agency_id: str, task, project, days_left: int):
    """Daily reminder for the last 3 days leading up to a task's due date -
    separate from the existing one-time 'due tomorrow' reminder, which
    only ever fires once."""
    if task.assignee_user_id:
        _create(db, agency_id=agency_id, user_id=task.assignee_user_id, type="task_deadline_approaching",
                title=f"\"{task.title}\" is due in {days_left} day{'s' if days_left != 1 else ''}",
                project_id=project.id, task_id=task.id, detail={"task": task.title, "days_left": days_left})


def notify_project_deadline_approaching(db: Session, *, agency_id: str, project, days_left: int):
    """Same idea as the task version, but for a project's own due date -
    reaches every assigned staff member, once a day for the last 3 days."""
    member_ids = {
        r[0] for r in db.query(models.ProjectAssignment.user_id)
        .filter(models.ProjectAssignment.project_id == project.id).all()
    }
    for uid in member_ids:
        _create(db, agency_id=agency_id, user_id=uid, type="project_deadline_approaching",
                title=f"\"{project.name}\" is due in {days_left} day{'s' if days_left != 1 else ''}",
                project_id=project.id, detail={"project": project.name, "days_left": days_left})


def notify_client_account_deleted(db: Session, *, agency_id: str, client_name: str, contact_name: str):
    """
    Unlike most client-related notifications, this reaches EVERY active
    staff member in the agency, not just admins - a client contact
    disappearing is relevant to whoever was actually working with them,
    not just something for an admin to triage.
    """
    staff_user_ids = {
        r[0] for r in db.query(models.AgencyMembership.user_id)
        .filter(models.AgencyMembership.agency_id == agency_id,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .all()
    }
    for uid in staff_user_ids:
        _create(db, agency_id=agency_id, user_id=uid, type="client_account_deleted",
                title=f"{contact_name} ({client_name}) deleted their account",
                detail={"client": client_name, "contact": contact_name})


def notify_member_deleted_own_account(db: Session, *, agency_id: str, member_name: str):
    """Reaches every remaining admin - the agency-side equivalent of an
    admin removing someone, just initiated by the person themselves."""
    admin_ids = {
        r[0] for r in db.query(models.AgencyMembership.user_id)
        .filter(models.AgencyMembership.agency_id == agency_id,
                models.AgencyMembership.role == models.AgencyRole.agency_admin,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .all()
    }
    for uid in admin_ids:
        _create(db, agency_id=agency_id, user_id=uid, type="member_deleted_own_account",
                title=f"{member_name} deleted their own account and has been removed from the agency",
                detail={"member": member_name})


def notify_agency_closed_last_admin_left(db: Session, *, agency_id: str, client_ids: list):
    """The last agency_admin deleted their account - every project is gone
    (clients themselves are kept, per the design: preserve the business
    relationship record, just not the pre-closure project chatter), and
    every client contact needs to actually be told, since their access to
    this agency's projects just disappeared."""
    for client_id in client_ids:
        contact_ids = {
            r[0] for r in db.query(models.ClientMembership.user_id)
            .filter(models.ClientMembership.client_id == client_id,
                    models.ClientMembership.agency_id == agency_id,
                    models.ClientMembership.status == models.MembershipStatus.active)
            .all()
        }
        for uid in contact_ids:
            _create(db, agency_id=agency_id, user_id=uid, type="agency_closed",
                    title="This agency is no longer active - its projects have been removed",
                    detail={"reason": "last admin account deleted"})


def notify_branding_changed(db: Session, *, agency_id: str, actor_user_id: str, change_description: str):
    """
    Reaches every active agency staff member and every client contact of
    this agency - branding is one of the few things genuinely visible to
    everyone signed into the agency at once, so everyone hears about it
    changing, not just admins.
    """
    actor = _name(db, actor_user_id)
    title = f"{actor} updated the agency's {change_description}"
    detail = {"actor": actor, "change": change_description}

    staff_ids = {
        r[0] for r in db.query(models.AgencyMembership.user_id)
        .filter(models.AgencyMembership.agency_id == agency_id,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .all()
    }
    for uid in staff_ids:
        if uid == actor_user_id:
            continue
        _create(db, agency_id=agency_id, user_id=uid, type="branding_changed", title=title, detail=detail)

    client_ids = [r[0] for r in db.query(models.Client.id).filter(models.Client.agency_id == agency_id).all()]
    for client_id in client_ids:
        for uid in _client_contact_user_ids(db, client_id):
            _create(db, agency_id=agency_id, user_id=uid, type="branding_changed", title=title, detail=detail)


# ---- client / team messaging ----

def notify_team_message_posted(db: Session, *, agency_id: str, project_id: str | None, member_ids: set,
                                author_name: str, actor_user_id: str, preview: str):
    """Every OTHER member of the project's team gets a real-time
    notification - a group chat where messages silently sit unless you
    happen to have the tab open isn't actually real-time collaboration."""
    for uid in member_ids:
        if uid == actor_user_id:
            continue
        _create(db, agency_id=agency_id, user_id=uid, type="team_message_posted",
                title=f"{author_name} posted in the team chat",
                project_id=project_id, detail={"actor": author_name, "preview": preview[:140]})


def notify_direct_message_sent(db: Session, *, agency_id: str, recipient_user_id: str, sender_name: str,
                                preview: str, task_id: str = None, project_id: str = None):
    _create(db, agency_id=agency_id, user_id=recipient_user_id, type="direct_message_sent",
            title=f"{sender_name} sent you a message", project_id=project_id, task_id=task_id,
            detail={"actor": sender_name, "preview": preview[:140]})


def notify_client_message(db: Session, *, agency_id: str, client_id: str, sender_is_client: bool,
                           sender_name: str, actor_user_id: str, body_text: str = "",
                           conversation_label: str = "General"):
    """
    The notification title itself has to follow the same masking rule as
    the message content does - a client never learns which specific staff
    member sent something, even via the notification headline. "Agency
    Team sent you a message" is the generic form used whenever the sender
    is staff; the real name is only ever used in the admin-facing
    direction (a client messaging in), since staff always see real names.
    """
    if sender_is_client:
        title = f"New message from {sender_name} ({conversation_label})"
        detail = {"actor": sender_name, "message": body_text[:140], "conversation": conversation_label}
        notify_admins(db, agency_id=agency_id, title=title, exclude_user_id=actor_user_id, detail=detail)
    else:
        title = f"Agency Team sent you a message ({conversation_label})"
        # The detail payload is returned raw to whoever fetches their own
        # notifications - masking only the title and leaving the real name
        # sitting in "detail.actor" would defeat the whole point.
        client_facing_detail = {"actor": "Agency Team", "message": body_text[:140], "conversation": conversation_label}
        for uid in _client_contact_user_ids(db, client_id):
            if uid == actor_user_id:
                continue
            _create(db, agency_id=agency_id, user_id=uid, type="client_message", title=title,
                    detail=client_facing_detail)
