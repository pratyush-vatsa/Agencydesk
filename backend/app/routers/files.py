from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, require_agency_staff, require_client, SessionContext
from ..access import get_task_or_404, visible_file_query

router = APIRouter(tags=["files"])


@router.get("/tasks/{task_id}/files", response_model=list[schemas.FileOut])
def list_files(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)
    return visible_file_query(db, session, task_id).all()


@router.post("/tasks/{task_id}/files", response_model=schemas.FileOut)
def upload_file(task_id: str, body: schemas.FileCreate,
                 session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)
    f = models.FileAttachment(
        agency_id=session.agency_id, task_id=task_id, uploaded_by_user_id=session.user_id,
        filename=body.filename, storage_path=body.storage_path,
        visibility=models.Visibility(body.visibility),
        approval_status=models.FileApproval.pending if body.visibility == "client_visible" else None,
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    return f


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
    return f
