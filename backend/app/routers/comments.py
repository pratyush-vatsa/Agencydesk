from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, SessionContext
from ..access import get_task_or_404, visible_comment_query

router = APIRouter(tags=["comments"])


@router.get("/tasks/{task_id}/comments", response_model=list[schemas.CommentOut])
def list_comments(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)  # 404s before we ever look at comments
    return visible_comment_query(db, session, task_id).all()


@router.post("/tasks/{task_id}/comments", response_model=schemas.CommentOut)
def create_comment(task_id: str, body: schemas.CommentCreate,
                    session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)

    # Clients can comment ("they cannot create tasks or change status" says
    # nothing about comments - the spec explicitly allows it), but a client's
    # comment can never be filed as internal - that would be a client
    # writing into a bucket meant to hide things FROM them, which is
    # nonsensical, so we force it regardless of what they send.
    visibility = models.Visibility(body.visibility)
    if session.role == "client_user":
        visibility = models.Visibility.client_visible

    comment = models.Comment(
        agency_id=session.agency_id, task_id=task_id, author_user_id=session.user_id,
        body=body.body, visibility=visibility,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment
