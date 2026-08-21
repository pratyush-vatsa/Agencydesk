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
    relative_start_days: int | None = None
    relative_due_days: int | None = None
    sort_order: int = 0
    depends_on_indices: list[int] = []


class TemplateCreate(BaseModel):
    name: str
    description: str | None = None
    tasks: list[TemplateTaskIn] = []


class InstantiateRequest(BaseModel):
    client_id: str
    name: str
    start_date: date | None = None
    due_date: date | None = None


@router.get("/project-templates")
def list_templates(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    templates = db.query(models.ProjectTemplate).filter(models.ProjectTemplate.agency_id == session.agency_id).all()
    result = []
    for t in templates:
        task_count = (
            db.query(models.ProjectTemplateTask)
            .filter(models.ProjectTemplateTask.template_id == t.id).count()
        )
        result.append({
            "id": t.id, "name": t.name, "description": t.description,
            "task_count": task_count, "is_default": t.is_default,
        })
    return result


@router.post("/project-templates")
def create_template(body: TemplateCreate, session: SessionContext = Depends(require_agency_admin),
                     db: Session = Depends(get_db)):
    template = models.ProjectTemplate(agency_id=session.agency_id, name=body.name, description=body.description,
                                       created_by_user_id=session.user_id)
    db.add(template)
    db.flush()

    created_rows = []
    for i, t in enumerate(body.tasks):
        row = models.ProjectTemplateTask(
            agency_id=session.agency_id, template_id=template.id, title=t.title, description=t.description,
            priority=models.TaskPriority(t.priority), visibility=models.Visibility(t.visibility),
            relative_start_days=t.relative_start_days, relative_due_days=t.relative_due_days,
            sort_order=t.sort_order or i,
        )
        db.add(row)
        created_rows.append(row)
    db.flush()

    for i, t in enumerate(body.tasks):
        for dep_index in t.depends_on_indices:
            if dep_index == i or not (0 <= dep_index < len(created_rows)):
                continue
            db.add(models.ProjectTemplateTaskDependency(
                agency_id=session.agency_id, template_task_id=created_rows[i].id,
                depends_on_template_task_id=created_rows[dep_index].id,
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
    task_ids = [t.id for t in tasks]
    deps = (
        db.query(models.ProjectTemplateTaskDependency)
        .filter(models.ProjectTemplateTaskDependency.template_task_id.in_(task_ids))
        .all()
    ) if task_ids else []
    deps_by_task = {}
    for d in deps:
        deps_by_task.setdefault(d.template_task_id, []).append(d.depends_on_template_task_id)

    return {
        "id": template.id, "name": template.name, "description": template.description,
        "tasks": [
            {"id": t.id, "title": t.title, "description": t.description, "priority": t.priority.value,
             "visibility": t.visibility.value, "relative_start_days": t.relative_start_days,
             "relative_due_days": t.relative_due_days, "sort_order": t.sort_order,
             "depends_on_template_task_ids": deps_by_task.get(t.id, [])}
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
    if template.is_default:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This is one of the built-in starter templates and can't be deleted - "
            "create your own template if you want something different.",
        )
    task_ids = [
        r[0] for r in db.query(models.ProjectTemplateTask.id)
        .filter(models.ProjectTemplateTask.template_id == template_id).all()
    ]
    if task_ids:
        db.query(models.ProjectTemplateTaskDependency).filter(
            (models.ProjectTemplateTaskDependency.template_task_id.in_(task_ids))
            | (models.ProjectTemplateTaskDependency.depends_on_template_task_id.in_(task_ids))
        ).delete(synchronize_session=False)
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

    project_start = body.start_date or date.today()
    project = models.Project(agency_id=session.agency_id, client_id=client.id, name=body.name,
                              start_date=project_start, due_date=body.due_date)
    db.add(project)
    db.flush()

    template_tasks = (
        db.query(models.ProjectTemplateTask)
        .filter(models.ProjectTemplateTask.template_id == template_id)
        .order_by(models.ProjectTemplateTask.sort_order)
        .all()
    )
    template_task_to_real_task = {}
    for t in template_tasks:
        real_task = models.Task(
            agency_id=session.agency_id, project_id=project.id, title=t.title, description=t.description,
            priority=t.priority, visibility=t.visibility,
            start_date=(project_start + timedelta(days=t.relative_start_days)) if t.relative_start_days is not None else None,
            due_date=(project_start + timedelta(days=t.relative_due_days)) if t.relative_due_days is not None else None,
        )
        db.add(real_task)
        db.flush()
        template_task_to_real_task[t.id] = real_task.id

    template_task_ids = list(template_task_to_real_task.keys())
    deps = (
        db.query(models.ProjectTemplateTaskDependency)
        .filter(models.ProjectTemplateTaskDependency.template_task_id.in_(template_task_ids))
        .all()
    ) if template_task_ids else []
    for d in deps:
        db.add(models.TaskDependency(
            agency_id=session.agency_id,
            task_id=template_task_to_real_task[d.template_task_id],
            depends_on_task_id=template_task_to_real_task[d.depends_on_template_task_id],
        ))

    db.commit()
    db.refresh(project)
    notify_project_created(db, agency_id=session.agency_id, project=project, actor_user_id=session.user_id)
    db.commit()
    project.client_name = client.name
    return project
