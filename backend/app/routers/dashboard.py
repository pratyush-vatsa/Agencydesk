from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, SessionContext
from .projects import _get_project_or_404

router = APIRouter(tags=["dashboard"])


@router.get("/projects/{project_id}/dashboard", response_model=schemas.ProjectDashboard)
def project_dashboard(project_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    project = _get_project_or_404(db, session, project_id)
    if session.role == "client_user" and project.client_id != session.client_id:
        from fastapi import HTTPException, status
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")

    task_q = db.query(models.Task).filter(models.Task.project_id == project.id,
                                           models.Task.agency_id == session.agency_id)
    time_q = db.query(models.TimeEntry).join(
        models.Task, models.TimeEntry.task_id == models.Task.id
    ).filter(models.Task.project_id == project.id, models.TimeEntry.agency_id == session.agency_id)

    if session.role == "client_user":
        # Dashboard must never count internal tasks/hours toward what a
        # client sees - same visibility filter as the task list itself.
        task_q = task_q.filter(models.Task.visibility == models.Visibility.client_visible)
        time_q = time_q.filter(models.Task.visibility == models.Visibility.client_visible)

    counts = {}
    for status_val, count in task_q.with_entities(models.Task.status, func.count()).group_by(models.Task.status):
        counts[status_val.value] = count

    total_minutes = time_q.with_entities(func.coalesce(func.sum(models.TimeEntry.duration_minutes), 0)).scalar()

    return schemas.ProjectDashboard(
        project_id=project.id,
        task_counts_by_status=counts,
        total_hours=round((total_minutes or 0) / 60, 2),
    )
