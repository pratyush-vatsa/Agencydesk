from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, SessionContext
from ..access import get_task_or_404, visible_comment_query
from ..notifications import notify_comment_posted

router = APIRouter(tags=["comments"])


def _enrich(db: Session, session: SessionContext, project: models.Project,
            comments: list[models.Comment]) -> list[dict]:
    """
    Resolves each comment's author name/side server-side rather than
    trusting the client to hide anything: a client viewer NEVER receives
    the real name of an agency staff author (they only ever see "Agency
    team"), regardless of what the frontend would or wouldn't render. Staff
    viewers always see everyone's real name - clients and colleagues alike.
    """
    client_contact_ids = {
        r[0] for r in db.query(models.ClientMembership.user_id)
        .filter(models.ClientMembership.client_id == project.client_id).all()
    }
    out = []
    for c in comments:
        author_is_client = c.author_user_id in client_contact_ids
        if session.role == "client_user" and not author_is_client and not c.is_system:
            author_name = "Agency team"
        elif c.is_system:
            author_name = "System"
        else:
            author = db.query(models.User).get(c.author_user_id)
            author_name = author.name if author else "Unknown"
        out.append({
            "id": c.id, "task_id": c.task_id, "author_user_id": c.author_user_id,
            "author_name": author_name, "author_is_client": author_is_client,
            "body": c.body, "visibility": c.visibility.value, "is_system": c.is_system,
            "created_at": c.created_at,
        })
    return out


@router.get("/tasks/{task_id}/comments", response_model=list[schemas.CommentOut])
def list_comments(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    task = get_task_or_404(db, session, task_id)  # 404s before we ever look at comments
    project = db.query(models.Project).get(task.project_id)
    comments = visible_comment_query(db, session, task_id).all()
    return _enrich(db, session, project, comments)


@router.post("/tasks/{task_id}/comments", response_model=schemas.CommentOut)
def create_comment(task_id: str, body: schemas.CommentCreate,
                    session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    task = get_task_or_404(db, session, task_id)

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

    author = db.query(models.User).get(session.user_id)
    project = db.query(models.Project).get(task.project_id)
    notify_comment_posted(
        db, agency_id=session.agency_id, task=task, project=project, author=author,
        body_text=body.body, visibility=visibility, actor_user_id=session.user_id,
    )
    db.commit()
    return _enrich(db, session, project, [comment])[0]
