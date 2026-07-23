import os
import uuid
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, require_agency_staff, require_client, SessionContext
from ..access import get_task_or_404, visible_file_query
from ..notifications import notify_file_approval_changed, notify_file_uploaded

router = APIRouter(tags=["files"])

# Real files land on disk here, namespaced by agency then task so one
# tenant's uploads are never physically mixed with another's, and the
# filesystem layout mirrors the same isolation boundary the schema enforces.
STORAGE_ROOT = os.environ.get("FILE_STORAGE_ROOT", os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB - generous for design files/docs, not unlimited


@router.get("/tasks/{task_id}/files", response_model=list[schemas.FileOut])
def list_files(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)
    return visible_file_query(db, session, task_id).all()


@router.post("/tasks/{task_id}/files", response_model=schemas.FileOut)
def upload_file(
    task_id: str,
    file: UploadFile = File(...),
    visibility: str = Form("internal"),
    session: SessionContext = Depends(require_agency_staff),
    db: Session = Depends(get_db),
):
    """
    A REAL file upload (multipart/form-data), not a filename typed into a
    textbox - the browser hands us actual bytes here.
    """
    get_task_or_404(db, session, task_id)
    if visibility not in ("internal", "client_visible"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid visibility")

    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File too large (max 15MB)")

    task_dir = os.path.join(STORAGE_ROOT, session.agency_id, task_id)
    os.makedirs(task_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{file.filename}"
    disk_path = os.path.join(task_dir, stored_name)
    with open(disk_path, "wb") as out:
        out.write(contents)

    f = models.FileAttachment(
        agency_id=session.agency_id, task_id=task_id, uploaded_by_user_id=session.user_id,
        filename=file.filename, storage_path=os.path.join(session.agency_id, task_id, stored_name),
        visibility=models.Visibility(visibility),
        approval_status=models.FileApproval.pending if visibility == "client_visible" else None,
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    uploader = db.query(models.User).get(session.user_id)
    task = db.query(models.Task).get(task_id)
    project = db.query(models.Project).get(task.project_id)
    notify_file_uploaded(db, agency_id=session.agency_id, uploader=uploader, task=task, project=project,
                         filename=f.filename, visibility=f.visibility)
    db.commit()
    return f


@router.get("/files/{file_id}/download")
def download_file(file_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    """
    Streams the actual bytes back - gated behind the exact same
    get_task_or_404 + visibility check every other file/comment endpoint
    uses, so a client can't download an internal file just by knowing its id.
    """
    f = (
        db.query(models.FileAttachment)
        .filter(models.FileAttachment.id == file_id, models.FileAttachment.agency_id == session.agency_id)
        .first()
    )
    if not f:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    get_task_or_404(db, session, f.task_id)  # applies role + client-visibility gate
    if session.role == "client_user" and f.visibility != models.Visibility.client_visible:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    disk_path = os.path.join(STORAGE_ROOT, f.storage_path)
    if not os.path.exists(disk_path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File missing from storage")
    return FileResponse(disk_path, filename=f.filename)


@router.patch("/files/{file_id}/approval", response_model=schemas.FileOut)
def set_file_approval(file_id: str, body: schemas.FileApprovalUpdate,
                       session: SessionContext = Depends(require_client), db: Session = Depends(get_db)):
    """Only clients approve/request-changes on files - that's their whole role here."""
    f = (
        db.query(models.FileAttachment)
        .filter(models.FileAttachment.id == file_id, models.FileAttachment.agency_id == session.agency_id)
        .first()
    )
    if not f or f.visibility != models.Visibility.client_visible:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    task = get_task_or_404(db, session, f.task_id)  # re-validates client owns this task's project

    if body.approval_status not in ("approved", "needs_changes"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "approval_status must be approved or needs_changes")

    f.approval_status = models.FileApproval(body.approval_status)
    f.approved_by_user_id = session.user_id
    db.commit()
    db.refresh(f)
    reviewer = db.query(models.User).get(session.user_id)
    notify_file_approval_changed(
        db, agency_id=session.agency_id, uploader_user_id=f.uploaded_by_user_id,
        filename=f.filename, approval_status=f.approval_status.value,
        project_id=task.project_id, task_id=f.task_id,
        assignee_user_id=task.assignee_user_id, reviewer_name=reviewer.name,
    )
    db.commit()
    return f
