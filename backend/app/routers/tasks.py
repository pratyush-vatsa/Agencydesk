from datetime import date as date_type
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, require_agency_staff, SessionContext, assignable_project_ids
from ..access import get_task_or_404, ensure_project_assignment
from ..notifications import (
    notify_task_assigned, notify_task_created, notify_task_status_changed, notify_task_priority_changed,
    notify_task_due_date_changed, notify_task_deleted, notify_task_start_date_changed,
    notify_task_visibility_changed, notify_dependency_added, notify_dependency_removed,
)
from .projects import _get_project_or_404

router = APIRouter(tags=["tasks"])


def _check_dependency_gate(db: Session, session: SessionContext, task: models.Task):
    """
    'A dependent task can't be started before the task it depends on
    reaches its due date' - checked at the moment a task is moved OUT of
    todo (i.e. actually started), not on every subsequent status change.
    A blocking task with no due date at all imposes no date constraint -
    there's nothing to wait for by date in that case.
    """
    blockers = (
        db.query(models.TaskDependency, models.Task)
        .join(models.Task, models.TaskDependency.depends_on_task_id == models.Task.id)
        .filter(models.TaskDependency.task_id == task.id, models.TaskDependency.agency_id == session.agency_id)
        .all()
    )
    today = date_type.today()
    for _dep, blocker in blockers:
        if blocker.due_date and today < blocker.due_date:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Can't start \"{task.title}\" yet - it depends on \"{blocker.title}\", "
                f"which isn't due until {blocker.due_date.isoformat()}.",
            )


@router.get("/projects/{project_id}/tasks", response_model=list[schemas.TaskOut])
def list_tasks(project_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    project = _get_project_or_404(db, session, project_id)

    if session.role == "client_user":
        if project.client_id != session.client_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    elif session.role == "agency_member":
        if project.id not in assignable_project_ids(db, session):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not assigned to this project")

    q = db.query(models.Task).filter(models.Task.project_id == project.id,
                                      models.Task.agency_id == session.agency_id)
    if session.role == "client_user":
        # This is the guard that matters most: this same filter must be
        # applied on every list/search/filter path, not just here. See
        # tests/test_visibility.py::test_search_does_not_leak_internal_tasks
        q = q.filter(models.Task.visibility == models.Visibility.client_visible)
    return q.all()


@router.post("/projects/{project_id}/tasks", response_model=schemas.TaskOut)
def create_task(project_id: str, body: schemas.TaskCreate,
                 session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    project = _get_project_or_404(db, session, project_id)
    if session.role == "agency_member" and project.id not in assignable_project_ids(db, session):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not assigned to this project")

    if body.parent_task_id:
        parent = get_task_or_404(db, session, body.parent_task_id)
        if parent.project_id != project.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Parent task must be in the same project")
        if parent.parent_task_id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                 "A subtask can't itself have subtasks - only one level of nesting is allowed.")

    task = models.Task(
        agency_id=session.agency_id, project_id=project.id, title=body.title,
        description=body.description, priority=models.TaskPriority(body.priority),
        start_date=body.start_date, due_date=body.due_date, visibility=models.Visibility(body.visibility),
        assignee_user_id=body.assignee_user_id, parent_task_id=body.parent_task_id,
    )
    db.add(task)
    if body.assignee_user_id:
        # Being made the assignee of a task in a project always grants
        # access to that project - otherwise the task would be invisible to
        # them on their own dashboard, and they couldn't even open the task
        # they were just assigned.
        ensure_project_assignment(db, agency_id=session.agency_id, project_id=project.id,
                                   user_id=body.assignee_user_id)
    db.commit()
    db.refresh(task)
    notify_task_created(db, agency_id=session.agency_id, task=task, project=project,
                         actor_user_id=session.user_id)
    db.commit()
    return task


@router.get("/tasks/{task_id}", response_model=schemas.TaskOut)
def get_task(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    return get_task_or_404(db, session, task_id)


@router.patch("/tasks/{task_id}", response_model=schemas.TaskOut)
def update_task(task_id: str, body: schemas.TaskUpdate,
                 session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    """
    Clients are blocked from this endpoint entirely via require_agency_staff:
    "clients ... cannot create tasks or change status" is enforced by role,
    not by hoping the UI never renders the button.
    """
    task = get_task_or_404(db, session, task_id)
    data = body.model_dump(exclude_unset=True)
    for field in ("status", "priority", "visibility"):
        if field in data and data[field] is not None:
            data[field] = getattr(models, {
                "status": "TaskStatus", "priority": "TaskPriority", "visibility": "Visibility"
            }[field])(data[field])

    previous_assignee = task.assignee_user_id
    previous_status = task.status
    previous_priority = task.priority
    previous_due_date = task.due_date
    previous_start_date = task.start_date
    previous_visibility = task.visibility

    if ("status" in data and data["status"] != models.TaskStatus.todo
            and previous_status == models.TaskStatus.todo):
        _check_dependency_gate(db, session, task)

    for k, v in data.items():
        setattr(task, k, v)

    if "assignee_user_id" in data and task.assignee_user_id and task.assignee_user_id != previous_assignee:
        # Same guarantee as task creation: reassigning a task always grants
        # the new assignee access to the project it lives in. This is
        # exactly what was missing before - reassigning someone (especially
        # after bringing them off standby) left them as "the assignee" of a
        # task they had no project access to see.
        ensure_project_assignment(db, agency_id=session.agency_id, project_id=task.project_id,
                                   user_id=task.assignee_user_id)

    db.commit()
    db.refresh(task)

    project = db.query(models.Project).get(task.project_id)

    if "assignee_user_id" in data and task.assignee_user_id != previous_assignee:
        notify_task_assigned(db, agency_id=session.agency_id, assignee_user_id=task.assignee_user_id,
                              task_title=task.title, project_id=task.project_id, task_id=task.id,
                              actor_user_id=session.user_id, previous_assignee_id=previous_assignee)
    if "status" in data and task.status != previous_status:
        notify_task_status_changed(db, agency_id=session.agency_id, task=task, project=project,
                                    actor_user_id=session.user_id,
                                    previous_status=previous_status.value)
    if "priority" in data and task.priority != previous_priority:
        notify_task_priority_changed(db, agency_id=session.agency_id, task=task, project=project,
                                      actor_user_id=session.user_id,
                                      previous_priority=previous_priority.value)
    if "due_date" in data and task.due_date != previous_due_date:
        notify_task_due_date_changed(db, agency_id=session.agency_id, task=task, project=project,
                                      actor_user_id=session.user_id, previous_due_date=previous_due_date)
    if "start_date" in data and task.start_date != previous_start_date:
        notify_task_start_date_changed(db, agency_id=session.agency_id, task=task, project=project,
                                        actor_user_id=session.user_id, previous_start_date=previous_start_date)
    if "visibility" in data and task.visibility != previous_visibility:
        notify_task_visibility_changed(db, agency_id=session.agency_id, task=task, project=project,
                                        actor_user_id=session.user_id, previous_visibility=previous_visibility.value)
    db.commit()
    return task


# ---- subtasks ----

@router.get("/tasks/{task_id}/subtasks", response_model=list[schemas.TaskOut])
def list_subtasks(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)  # 404s / visibility-gates before we look at children
    q = db.query(models.Task).filter(models.Task.parent_task_id == task_id,
                                      models.Task.agency_id == session.agency_id)
    if session.role == "client_user":
        q = q.filter(models.Task.visibility == models.Visibility.client_visible)
    return q.all()


# ---- dependencies ----

@router.get("/projects/{project_id}/dependency-graph")
def get_dependency_graph(project_id: str, session: SessionContext = Depends(require_agency_staff),
                          db: Session = Depends(get_db)):
    """
    Every task in the project plus every dependency edge between them, in
    one call - what the flowchart view renders. Staff-only (agency_admin
    or agency_member), same as the rest of the planning-level views.
    """
    project = _get_project_or_404(db, session, project_id)
    if session.role == "agency_member" and project.id not in assignable_project_ids(db, session):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not assigned to this project")
    tasks = db.query(models.Task).filter(models.Task.project_id == project.id,
                                          models.Task.agency_id == session.agency_id).all()
    task_ids = [t.id for t in tasks]
    edges = (
        db.query(models.TaskDependency)
        .filter(models.TaskDependency.task_id.in_(task_ids), models.TaskDependency.agency_id == session.agency_id)
        .all()
    ) if task_ids else []

    return {
        "tasks": [
            {"id": t.id, "title": t.title, "status": t.status.value, "parent_task_id": t.parent_task_id,
             "due_date": t.due_date.isoformat() if t.due_date else None}
            for t in tasks
        ],
        "edges": [{"task_id": e.task_id, "depends_on_task_id": e.depends_on_task_id} for e in edges],
    }


class DependencyCreate(BaseModel):
    depends_on_task_id: str


def _has_path(db: Session, agency_id: str, start: str, target: str, seen: set) -> bool:
    """DFS over the depends_on graph - used to reject a new dependency that
    would create a cycle (A depends on B, B depends on A, directly or
    through a longer chain)."""
    if start == target:
        return True
    if start in seen:
        return False
    seen.add(start)
    rows = (
        db.query(models.TaskDependency.depends_on_task_id)
        .filter(models.TaskDependency.task_id == start, models.TaskDependency.agency_id == agency_id)
        .all()
    )
    return any(_has_path(db, agency_id, r[0], target, seen) for r in rows)


@router.get("/tasks/{task_id}/dependencies")
def list_dependencies(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)
    blocked_by = (
        db.query(models.TaskDependency, models.Task)
        .join(models.Task, models.TaskDependency.depends_on_task_id == models.Task.id)
        .filter(models.TaskDependency.task_id == task_id, models.TaskDependency.agency_id == session.agency_id)
        .all()
    )
    blocking = (
        db.query(models.TaskDependency, models.Task)
        .join(models.Task, models.TaskDependency.task_id == models.Task.id)
        .filter(models.TaskDependency.depends_on_task_id == task_id, models.TaskDependency.agency_id == session.agency_id)
        .all()
    )
    return {
        "blocked_by": [{"dependency_id": d.id, "task_id": t.id, "title": t.title, "status": t.status.value} for d, t in blocked_by],
        "blocking": [{"dependency_id": d.id, "task_id": t.id, "title": t.title, "status": t.status.value} for d, t in blocking],
    }


@router.post("/tasks/{task_id}/dependencies")
def create_dependency(task_id: str, body: DependencyCreate,
                       session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    task = get_task_or_404(db, session, task_id)
    depends_on = get_task_or_404(db, session, body.depends_on_task_id)

    if task.parent_task_id or depends_on.parent_task_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             "Subtasks can't have dependencies - only top-level tasks can.")
    if task.id == depends_on.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A task can't depend on itself")
    if task.project_id != depends_on.project_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Dependencies must be within the same project")

    if _has_path(db, session.agency_id, depends_on.id, task.id, set()):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That would create a circular dependency")

    existing = (
        db.query(models.TaskDependency)
        .filter(models.TaskDependency.task_id == task_id,
                models.TaskDependency.depends_on_task_id == body.depends_on_task_id)
        .first()
    )
    if existing:
        return {"status": "already exists", "id": existing.id}

    dep = models.TaskDependency(agency_id=session.agency_id, task_id=task_id,
                                 depends_on_task_id=body.depends_on_task_id)
    db.add(dep)
    db.commit()
    db.refresh(dep)

    project = db.query(models.Project).get(task.project_id)
    notify_dependency_added(db, agency_id=session.agency_id, task=task, blocker_title=depends_on.title,
                             project=project, actor_user_id=session.user_id)
    db.commit()
    return {"status": "created", "id": dep.id}


@router.delete("/tasks/{task_id}/dependencies/{dependency_id}")
def delete_dependency(task_id: str, dependency_id: str,
                       session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    dep = (
        db.query(models.TaskDependency)
        .filter(models.TaskDependency.id == dependency_id, models.TaskDependency.task_id == task_id,
                models.TaskDependency.agency_id == session.agency_id)
        .first()
    )
    if not dep:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dependency not found")

    task = get_task_or_404(db, session, task_id)
    blocker = db.query(models.Task).get(dep.depends_on_task_id)
    project = db.query(models.Project).get(task.project_id)

    db.delete(dep)
    db.commit()

    if blocker:
        notify_dependency_removed(db, agency_id=session.agency_id, task=task, blocker_title=blocker.title,
                                   project=project, actor_user_id=session.user_id)
        db.commit()
    return {"status": "deleted"}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    """
    Deleting a task - the main use case is removing a subtask you added by
    mistake or no longer need, but this works for any task. Refuses to
    delete a task that still has subtasks of its own (delete/reassign those
    first, rather than silently orphaning them), and cleans up everything
    that pointed at this task - comments, files, time entries, timer
    sessions, and any dependency edges in either direction - so nothing is
    left dangling (a task with an old timer session on it previously hit a
    foreign-key violation here, since TimerSession wasn't being cleaned up
    at all - that's fixed below).
    """
    task = get_task_or_404(db, session, task_id)

    has_subtasks = db.query(models.Task).filter(models.Task.parent_task_id == task_id).first()
    if has_subtasks:
        raise HTTPException(status.HTTP_409_CONFLICT,
                             "This task still has subtasks - delete or move those first.")

    task_title = task.title
    assignee_user_id = task.assignee_user_id
    project = db.query(models.Project).get(task.project_id)

    # A task can be the CURRENT live instance of a recurring series
    # (RecurringTaskTemplate.current_task_id is a real foreign key to it) -
    # deleting it directly, rather than through the recurring-task deletion
    # endpoint, would otherwise hit an unhandled foreign-key violation.
    # Detach it, same non-destructive behavior as deleting the recurrence
    # itself.
    db.query(models.RecurringTaskTemplate).filter(
        models.RecurringTaskTemplate.current_task_id == task_id
    ).update({models.RecurringTaskTemplate.current_task_id: None}, synchronize_session=False)

    db.query(models.TaskDependency).filter(
        (models.TaskDependency.task_id == task_id) | (models.TaskDependency.depends_on_task_id == task_id)
    ).delete(synchronize_session=False)
    db.query(models.TimerSession).filter(models.TimerSession.task_id == task_id).delete(synchronize_session=False)
    db.query(models.Comment).filter(models.Comment.task_id == task_id).delete(synchronize_session=False)
    db.query(models.FileAttachment).filter(models.FileAttachment.task_id == task_id).delete(synchronize_session=False)
    db.query(models.TimeEntry).filter(models.TimeEntry.task_id == task_id).delete(synchronize_session=False)
    db.delete(task)
    db.commit()

    if assignee_user_id and assignee_user_id != session.user_id:
        notify_task_deleted(db, agency_id=session.agency_id, task_title=task_title,
                             assignee_user_id=assignee_user_id, project_id=project.id if project else None,
                             actor_user_id=session.user_id)
        db.commit()

    return {"status": "deleted"}
