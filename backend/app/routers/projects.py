from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, require_agency_staff, require_agency_admin, SessionContext, assignable_project_ids
from ..notifications import notify_project_created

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


@router.get("", response_model=list[schemas.ProjectOut])
def list_projects(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    q = db.query(models.Project).filter(models.Project.agency_id == session.agency_id)

    if session.role == "client_user":
        q = q.filter(models.Project.client_id == session.client_id)
    elif session.role == "agency_member":
        ids = assignable_project_ids(db, session)
        q = q.filter(models.Project.id.in_(ids)) if ids else q.filter(False)
    # agency_admin: no extra filter, sees every project in their agency

    return q.all()


@router.post("", response_model=schemas.ProjectOut)
def create_project(body: schemas.ProjectCreate, session: SessionContext = Depends(require_agency_staff),
                    db: Session = Depends(get_db)):
    client = (
        db.query(models.Client)
        .filter(models.Client.id == body.client_id, models.Client.agency_id == session.agency_id)
        .first()
    )
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found in this agency")
    project = models.Project(agency_id=session.agency_id, client_id=body.client_id,
                              name=body.name, description=body.description)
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
    return project


@router.post("/{project_id}/assignments")
def assign_member(project_id: str, body: schemas.ProjectAssignmentCreate,
                   session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    project = _get_project_or_404(db, session, project_id)
    member = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == body.user_id,
                models.AgencyMembership.agency_id == session.agency_id,
                models.AgencyMembership.status == models.MembershipStatus.active)
        .first()
    )
    if not member:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "User is not an active member of this agency")

    exists = (
        db.query(models.ProjectAssignment)
        .filter(models.ProjectAssignment.project_id == project.id,
                models.ProjectAssignment.user_id == body.user_id)
        .first()
    )
    if exists:
        return {"status": "already assigned"}

    db.add(models.ProjectAssignment(agency_id=session.agency_id, project_id=project.id, user_id=body.user_id))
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
    return {"status": "unassigned", "tasks_reopened": len(affected_tasks)}


@router.delete("/agency-members/{user_id}")
def remove_agency_member(user_id: str, session: SessionContext = Depends(require_agency_admin),
                          db: Session = Depends(get_db)):
    """
    Removing someone from the agency entirely: deactivate their membership
    (never hard-delete - history like authored comments/time entries must
    keep referring to a real user), drop every project assignment, and clear
    them as assignee on every task in this agency, each with an auditable
    system comment. Same core policy as unassigning from a single project,
    applied agency-wide.
    """
    membership = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == user_id,
                models.AgencyMembership.agency_id == session.agency_id)
        .first()
    )
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Membership not found")

    membership.status = models.MembershipStatus.removed

    db.query(models.ProjectAssignment).filter(
        models.ProjectAssignment.agency_id == session.agency_id,
        models.ProjectAssignment.user_id == user_id,
    ).delete()

    affected_tasks = (
        db.query(models.Task)
        .filter(models.Task.agency_id == session.agency_id, models.Task.assignee_user_id == user_id)
        .all()
    )
    removed_user = db.query(models.User).get(user_id)
    for task in affected_tasks:
        task.assignee_user_id = None
        db.add(models.Comment(
            agency_id=session.agency_id,
            task_id=task.id,
            author_user_id=session.user_id,
            body=f"Unassigned automatically: {removed_user.name} was removed from the agency.",
            visibility=models.Visibility.internal,
            is_system=True,
        ))

    db.commit()
    return {"status": "removed", "tasks_reopened": len(affected_tasks)}
