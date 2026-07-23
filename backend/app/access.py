from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from . import models
from .deps import SessionContext, assignable_project_ids


def ensure_project_assignment(db: Session, *, agency_id: str, project_id: str, user_id: str) -> bool:
    """
    Guarantees an agency_member has a ProjectAssignment for a project they've
    just been made a task's assignee on. Without this, assigning someone to
    a task in a project they aren't otherwise assigned to leaves them able
    to be "the assignee" while still failing every access check tied to
    ProjectAssignment - they can't open the task, it can't appear on their
    dashboard, and it looks like a bug where reassigning someone "doesn't
    show up". A task assignee should always be able to see the project the
    task lives in.

    Only applies to agency_member (admins already see every project in
    their agency unconditionally; clients are never task assignees).
    Silently does nothing for a user who isn't an agency_member in this
    agency - the caller's own validation is responsible for rejecting a bad
    assignee_user_id outright.

    Returns True if a new assignment was created (so callers can decide
    whether to fire a "you were added to this project" notification).
    """
    membership = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == user_id, models.AgencyMembership.agency_id == agency_id,
                models.AgencyMembership.role == models.AgencyRole.agency_member,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .first()
    )
    if not membership:
        return False

    if membership.status == models.MembershipStatus.standby:
        membership.status = models.MembershipStatus.active

    exists = (
        db.query(models.ProjectAssignment)
        .filter(models.ProjectAssignment.project_id == project_id, models.ProjectAssignment.user_id == user_id)
        .first()
    )
    if exists:
        return False

    db.add(models.ProjectAssignment(agency_id=agency_id, project_id=project_id, user_id=user_id))
    return True


def get_task_or_404(db: Session, session: SessionContext, task_id: str) -> models.Task:
    """
    Single choke point for "can this session see this task at all".

    Every other content type (comments, files, time entries) hangs off a
    task, so gating access here is what keeps internal content from leaking
    through a side door like a comment list or file list endpoint - those
    endpoints all call this first, then apply their own extra visibility
    filter on top (e.g. hide internal comments from a client even on a task
    they can otherwise see).
    """
    task = (
        db.query(models.Task)
        .filter(models.Task.id == task_id, models.Task.agency_id == session.agency_id)
        .first()
    )
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    project = db.query(models.Project).get(task.project_id)

    if session.role == "client_user":
        if project.client_id != session.client_id or task.visibility != models.Visibility.client_visible:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    elif session.role == "agency_member":
        if task.project_id not in assignable_project_ids(db, session):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not assigned to this project")
    # agency_admin: unrestricted within their own agency

    return task


def visible_comment_query(db: Session, session: SessionContext, task_id: str):
    q = db.query(models.Comment).filter(models.Comment.task_id == task_id,
                                         models.Comment.agency_id == session.agency_id)
    if session.role == "client_user":
        q = q.filter(models.Comment.visibility == models.Visibility.client_visible)
    return q.order_by(models.Comment.created_at)


def visible_file_query(db: Session, session: SessionContext, task_id: str):
    q = db.query(models.FileAttachment).filter(models.FileAttachment.task_id == task_id,
                                                models.FileAttachment.agency_id == session.agency_id)
    if session.role == "client_user":
        q = q.filter(models.FileAttachment.visibility == models.Visibility.client_visible)
    return q.order_by(models.FileAttachment.created_at)
