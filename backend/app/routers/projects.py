from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, require_agency_admin, SessionContext, assignable_project_ids
from ..access import ensure_project_assignment
from ..notifications import (
    notify_project_created, notify_project_member_assigned, notify_member_put_on_standby,
    notify_project_due_date_changed, notify_task_due_date_changed, notify_project_deleted,
    notify_unassigned_from_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])


def _get_project_or_404(db: Session, session: SessionContext, project_id: str) -> models.Project:
    """
    The single canonical "fetch a tenant-owned row" pattern used everywhere:
    filter by BOTH id and agency_id in the same query. If the row belongs to
    another tenant, this returns None -> 404, indistinguishable from "does
    not exist" - Tenant A guessing Tenant B's project id learns nothing.
    """
    project = (
        db.query(models.Project)
        .filter(models.Project.id == project_id, models.Project.agency_id == session.agency_id)
        .first()
    )
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project


def _with_client_name(db: Session, project: models.Project) -> models.Project:
    """Attaches client_name as a plain Python attribute (not a mapped column)
    so ProjectOut's from_attributes picks it up - lets the projects list
    show which client each project belongs to without a separate lookup."""
    client = db.query(models.Client).get(project.client_id)
    project.client_name = client.name if client else None
    return project


@router.get("", response_model=list[schemas.ProjectOut])
def list_projects(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    q = db.query(models.Project).filter(models.Project.agency_id == session.agency_id)

    if session.role == "client_user":
        q = q.filter(models.Project.client_id == session.client_id)
    elif session.role == "agency_member":
        ids = assignable_project_ids(db, session)
        q = q.filter(models.Project.id.in_(ids)) if ids else q.filter(False)
    # agency_admin: no extra filter, sees every project in their agency

    return [_with_client_name(db, p) for p in q.all()]


@router.post("", response_model=schemas.ProjectOut)
def create_project(body: schemas.ProjectCreate, session: SessionContext = Depends(require_agency_admin),
                    db: Session = Depends(get_db)):
    client = (
        db.query(models.Client)
        .filter(models.Client.id == body.client_id, models.Client.agency_id == session.agency_id)
        .first()
    )
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found in this agency")
    project = models.Project(agency_id=session.agency_id, client_id=body.client_id,
                              name=body.name, description=body.description,
                              start_date=body.start_date, due_date=body.due_date)
    db.add(project)
    db.commit()
    db.refresh(project)
    notify_project_created(db, agency_id=session.agency_id, project=project, actor_user_id=session.user_id)
    db.commit()
    return project


@router.get("/{project_id}", response_model=schemas.ProjectOut)
def get_project(project_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    project = _get_project_or_404(db, session, project_id)
    if session.role == "client_user" and project.client_id != session.client_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if session.role == "agency_member" and project.id not in assignable_project_ids(db, session):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not assigned to this project")
    return _with_client_name(db, project)


@router.patch("/{project_id}", response_model=schemas.ProjectOut)
def update_project(project_id: str, body: schemas.ProjectUpdate,
                    session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    """
    Start date and expected due date are visible to the client the same as
    everything else about a project (no internal/client-visible split at
    the project level) - so when the expected due date changes, the client
    needs to actually be told, not just see a silently-updated number next
    time they happen to look.

    Moving the project's OWN start date also shifts every task's start/due
    date by the same number of days - a project that slips a week should
    slip its whole schedule with it, not leave every task's dates pointing
    at the old timeline. Any resulting change to a client-visible task's
    due date reuses the same per-task notification a manual edit would
    trigger, so the client hears about it exactly once, through the
    existing channel, not a separate bulk announcement.
    """
    project = _get_project_or_404(db, session, project_id)
    previous_due_date = project.due_date
    previous_start_date = project.start_date

    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(project, k, v)
    db.commit()
    db.refresh(project)

    if "due_date" in data and project.due_date != previous_due_date:
        notify_project_due_date_changed(db, agency_id=session.agency_id, project=project,
                                         actor_user_id=session.user_id, previous_due_date=previous_due_date)
        db.commit()

    if "start_date" in data and project.start_date != previous_start_date and previous_start_date and project.start_date:
        delta = project.start_date - previous_start_date
        tasks = db.query(models.Task).filter(models.Task.project_id == project.id,
                                              models.Task.agency_id == session.agency_id).all()
        for task in tasks:
            previous_task_due = task.due_date
            if task.start_date:
                task.start_date = task.start_date + delta
            if task.due_date:
                task.due_date = task.due_date + delta
            if task.due_date != previous_task_due:
                notify_task_due_date_changed(db, agency_id=session.agency_id, task=task, project=project,
                                              actor_user_id=session.user_id, previous_due_date=previous_task_due)
        db.commit()

    return _with_client_name(db, project)


@router.post("/{project_id}/assignments")
def assign_member(project_id: str, body: schemas.ProjectAssignmentCreate,
                   session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    project = _get_project_or_404(db, session, project_id)
    member = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == body.user_id,
                models.AgencyMembership.agency_id == session.agency_id,
                models.AgencyMembership.status.in_(
                    [models.MembershipStatus.active, models.MembershipStatus.standby]))
        .first()
    )
    if not member:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "User is not an active member of this agency")

    created = ensure_project_assignment(db, agency_id=session.agency_id, project_id=project.id,
                                         user_id=body.user_id)
    if not created:
        db.commit()  # still commit in case ensure_project_assignment flipped standby -> active
        return {"status": "already assigned"}

    db.commit()
    notify_project_member_assigned(db, agency_id=session.agency_id, project=project,
                                    member_user_id=body.user_id, actor_user_id=session.user_id)
    db.commit()
    return {"status": "assigned"}


@router.delete("/{project_id}/assignments/{user_id}")
def unassign_member(project_id: str, user_id: str, session: SessionContext = Depends(require_agency_admin),
                     db: Session = Depends(get_db)):
    """
    Edge case: removing a team member mid-task.

    Policy: when someone is unassigned from a project, any tasks in THAT
    project still assigned to them are auto-unassigned (assignee cleared) so
    work doesn't sit invisible on a board the person can no longer see, and a
    system comment is left on each affected task so the change is auditable
    and the team knows to pick it back up. The time entries and comment
    history the person already logged are left untouched - removing someone
    from a project shouldn't rewrite what actually happened.
    """
    project = _get_project_or_404(db, session, project_id)

    assignment = (
        db.query(models.ProjectAssignment)
        .filter(models.ProjectAssignment.project_id == project.id,
                models.ProjectAssignment.user_id == user_id)
        .first()
    )
    if not assignment:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found")

    db.delete(assignment)

    affected_tasks = (
        db.query(models.Task)
        .filter(models.Task.project_id == project.id, models.Task.assignee_user_id == user_id)
        .all()
    )
    removed_user = db.query(models.User).get(user_id)
    for task in affected_tasks:
        task.assignee_user_id = None
        db.add(models.Comment(
            agency_id=session.agency_id,
            task_id=task.id,
            author_user_id=session.user_id,
            body=f"Unassigned automatically: {removed_user.name} was removed from this project.",
            visibility=models.Visibility.internal,
            is_system=True,
        ))

    db.commit()
    notify_unassigned_from_project(db, agency_id=session.agency_id, project_name=project.name,
                                    member_user_id=user_id, actor_user_id=session.user_id,
                                    tasks_reopened=len(affected_tasks))
    db.commit()
    return {"status": "unassigned", "tasks_reopened": len(affected_tasks)}


@router.delete("/agency-members/{user_id}")
def remove_agency_member(user_id: str, mode: str = "remove",
                          session: SessionContext = Depends(require_agency_admin),
                          db: Session = Depends(get_db)):
    """
    Two distinct outcomes, both starting from the same unassign-everything
    logic:

    mode="standby" - they keep their login and agency membership, but are
    unassigned from every project and cleared as assignee everywhere. They
    can still sign in and see the agency shell, but since project visibility
    for agency_members is entirely driven by assignments, they'll see an
    empty workspace until an admin assigns them to something again (which
    automatically flips them back to "active").

    mode="remove" (default) - fully removed: membership is marked removed,
    which blocks login into this agency entirely. We never hard-delete the
    User row itself (comments/time entries/audit trail need to keep
    referring to a real person), but in every practical sense - no login,
    no access, nothing selectable - the account's access to this agency is
    gone for good.
    """
    if mode not in ("standby", "remove"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "mode must be 'standby' or 'remove'")

    membership = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == user_id,
                models.AgencyMembership.agency_id == session.agency_id)
        .first()
    )
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membership not found")

    membership.status = models.MembershipStatus.standby if mode == "standby" else models.MembershipStatus.removed

    db.query(models.ProjectAssignment).filter(
        models.ProjectAssignment.agency_id == session.agency_id,
        models.ProjectAssignment.user_id == user_id,
    ).delete()

    # A recurring task requires a real, current assignee (no sensible
    # default to reassign to automatically) - so if the person it's
    # assigned to is being removed/put on standby, the recurring series
    # itself is removed too. Its CURRENT live task instance survives,
    # just detached - same non-destructive behavior deleting a recurring
    # template directly already has.
    orphaned_templates = (
        db.query(models.RecurringTaskTemplate)
        .filter(models.RecurringTaskTemplate.agency_id == session.agency_id,
                models.RecurringTaskTemplate.assignee_user_id == user_id)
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
        .filter(models.Task.agency_id == session.agency_id, models.Task.assignee_user_id == user_id)
        .all()
    )
    removed_user = db.query(models.User).get(user_id)
    verb = "put on standby" if mode == "standby" else "removed from the agency"
    for task in affected_tasks:
        task.assignee_user_id = None
        db.add(models.Comment(
            agency_id=session.agency_id,
            task_id=task.id,
            author_user_id=session.user_id,
            body=f"Unassigned automatically: {removed_user.name} was {verb}.",
            visibility=models.Visibility.internal,
            is_system=True,
        ))

    db.commit()
    if mode == "standby":
        notify_member_put_on_standby(db, agency_id=session.agency_id, member_user_id=user_id,
                                      actor_user_id=session.user_id)
        db.commit()
    return {"status": mode, "tasks_reopened": len(affected_tasks)}


@router.delete("/{project_id}")
def delete_project(project_id: str, session: SessionContext = Depends(require_agency_admin),
                    db: Session = Depends(get_db)):
    """
    Deletes a project and everything that belongs to it - every task and
    everything hanging off a task (comments, files, time entries, timer
    sessions, dependencies), every assignment, every recurring task/standup
    scoped to it. Everyone who was assigned gets unassigned automatically
    and notified - this is the project-level equivalent of removing a
    single team member from a project, just for everyone at once.
    """
    project = _get_project_or_404(db, session, project_id)
    project_name = project.name
    client_id = project.client_id

    member_ids = {
        r[0] for r in db.query(models.ProjectAssignment.user_id)
        .filter(models.ProjectAssignment.project_id == project_id).all()
    }

    task_ids = [
        r[0] for r in db.query(models.Task.id).filter(models.Task.project_id == project_id).all()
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

    db.query(models.Task).filter(models.Task.project_id == project_id).delete(synchronize_session=False)
    db.query(models.ProjectAssignment).filter(models.ProjectAssignment.project_id == project_id).delete(synchronize_session=False)
    db.query(models.ClientLogEntry).filter(models.ClientLogEntry.project_id == project_id).delete(synchronize_session=False)
    db.query(models.DirectMessage).filter(models.DirectMessage.project_id == project_id).delete(synchronize_session=False)
    db.query(models.RecurringTaskTemplate).filter(models.RecurringTaskTemplate.project_id == project_id).delete(synchronize_session=False)
    db.query(models.ProjectStandup).filter(models.ProjectStandup.project_id == project_id).delete(synchronize_session=False)
    db.query(models.Notification).filter(models.Notification.project_id == project_id).update(
        {models.Notification.project_id: None, models.Notification.task_id: None}, synchronize_session=False
    )  # keep the notification (historical record) but drop the now-dangling references

    db.delete(project)
    db.commit()

    notify_project_deleted(db, agency_id=session.agency_id, project_name=project_name,
                            member_ids=member_ids, client_id=client_id, actor_user_id=session.user_id)
    db.commit()
    return {"status": "deleted", "unassigned_count": len(member_ids)}
