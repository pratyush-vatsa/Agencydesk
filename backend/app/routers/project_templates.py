from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import require_agency_staff, require_agency_admin, SessionContext
from ..notifications import notify_project_created

router = APIRouter(tags=["project-templates"])


class TemplateTaskIn(BaseModel):
    title: str
    description: str | None = None
    priority: str = "medium"
    visibility: str = "internal"
    relative_due_days: int | None = None
    sort_order: int = 0


class TemplateCreate(BaseModel):
    name: str
    description: str | None = None
    tasks: list[TemplateTaskIn] = []


class InstantiateRequest(BaseModel):
    client_id: str
    name: str


@router.get("/project-templates")
def list_templates(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    templates = db.query(models.ProjectTemplate).filter(models.ProjectTemplate.agency_id == session.agency_id).all()
    result = []
    for t in templates:
        task_count = (
            db.query(models.ProjectTemplateTask)
            .filter(models.ProjectTemplateTask.template_id == t.id).count()
        )
        result.append({"id": t.id, "name": t.name, "description": t.description, "task_count": task_count})
    return result


@router.post("/project-templates")
def create_template(body: TemplateCreate, session: SessionContext = Depends(require_agency_admin),
                     db: Session = Depends(get_db)):
    template = models.ProjectTemplate(agency_id=session.agency_id, name=body.name, description=body.description,
                                       created_by_user_id=session.user_id)
    db.add(template)
    db.flush()
    for i, t in enumerate(body.tasks):
        db.add(models.ProjectTemplateTask(
            agency_id=session.agency_id, template_id=template.id, title=t.title, description=t.description,
            priority=models.TaskPriority(t.priority), visibility=models.Visibility(t.visibility),
            relative_due_days=t.relative_due_days, sort_order=t.sort_order or i,
        ))
    db.commit()
    return {"id": template.id, "status": "created"}


@router.get("/project-templates/{template_id}")
def get_template(template_id: str, session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    template = (
        db.query(models.ProjectTemplate)
        .filter(models.ProjectTemplate.id == template_id, models.ProjectTemplate.agency_id == session.agency_id)
        .first()
    )
    if not template:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    tasks = (
        db.query(models.ProjectTemplateTask)
        .filter(models.ProjectTemplateTask.template_id == template_id)
        .order_by(models.ProjectTemplateTask.sort_order)
        .all()
    )
    return {
        "id": template.id, "name": template.name, "description": template.description,
        "tasks": [
            {"id": t.id, "title": t.title, "description": t.description, "priority": t.priority.value,
             "visibility": t.visibility.value, "relative_due_days": t.relative_due_days, "sort_order": t.sort_order}
            for t in tasks
        ],
    }


@router.delete("/project-templates/{template_id}")
def delete_template(template_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    template = (
        db.query(models.ProjectTemplate)
        .filter(models.ProjectTemplate.id == template_id, models.ProjectTemplate.agency_id == session.agency_id)
        .first()
    )
    if not template:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    db.query(models.ProjectTemplateTask).filter(models.ProjectTemplateTask.template_id == template_id).delete()
    db.delete(template)
    db.commit()
    return {"status": "deleted"}


@router.post("/project-templates/{template_id}/instantiate", response_model=schemas.ProjectOut)
def instantiate_template(template_id: str, body: InstantiateRequest,
                          session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    template = (
        db.query(models.ProjectTemplate)
        .filter(models.ProjectTemplate.id == template_id, models.ProjectTemplate.agency_id == session.agency_id)
        .first()
    )
    if not template:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    client = db.query(models.Client).filter(models.Client.id == body.client_id,
                                             models.Client.agency_id == session.agency_id).first()
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")

    project = models.Project(agency_id=session.agency_id, client_id=client.id, name=body.name)
    db.add(project)
    db.flush()

    template_tasks = (
        db.query(models.ProjectTemplateTask)
        .filter(models.ProjectTemplateTask.template_id == template_id)
        .order_by(models.ProjectTemplateTask.sort_order)
        .all()
    )
    today = date.today()
    for t in template_tasks:
        db.add(models.Task(
            agency_id=session.agency_id, project_id=project.id, title=t.title, description=t.description,
            priority=t.priority, visibility=t.visibility,
            due_date=(today + timedelta(days=t.relative_due_days)) if t.relative_due_days is not None else None,
        ))
    db.commit()
    db.refresh(project)
    notify_project_created(db, agency_id=session.agency_id, project=project, actor_user_id=session.user_id)
    db.commit()
    project.client_name = client.name
    return project
