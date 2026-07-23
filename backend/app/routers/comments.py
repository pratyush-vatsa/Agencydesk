from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import get_session, SessionContext
from ..access import get_task_or_404, visible_comment_query
from ..notifications import notify_comment_posted

router = APIRouter(tags=["comments"])


@router.get("/tasks/{task_id}/comments", response_model=list[schemas.CommentOut])
def list_comments(task_id: str, session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    get_task_or_404(db, session, task_id)  # 404s before we ever look at comments
    return visible_comment_query(db, session, task_id).all()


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

    # Notify: the task's assignee (if someone else posted), and - only for
    # client-visible comments - the client contacts who can actually see this
    # thread. A client's own comment additionally pings the agency's admins,
    # since nobody on the agency side is otherwise "assigned" to notice it.
    author = db.query(models.User).get(session.user_id)
    recipients = []
    if task.assignee_user_id:
        recipients.append(task.assignee_user_id)
    if visibility == models.Visibility.client_visible:
        project = db.query(models.Project).get(task.project_id)
        client_contacts = (
            db.query(models.ClientMembership.user_id)
            .filter(models.ClientMembership.client_id == project.client_id,
                    models.ClientMembership.status == models.MembershipStatus.active)
            .all()
        )
        recipients += [r[0] for r in client_contacts]
    if session.role == "client_user":
        admins = (
            db.query(models.AgencyMembership.user_id)
            .filter(models.AgencyMembership.agency_id == session.agency_id,
                    models.AgencyMembership.role == models.AgencyRole.agency_admin,
                    models.AgencyMembership.status == models.MembershipStatus.active)
            .all()
        )
        recipients += [r[0] for r in admins]

    notify_comment_posted(
        db, agency_id=session.agency_id, recipient_user_ids=recipients,
        author_name=author.name, task_title=task.title, project_id=task.project_id,
        task_id=task.id, exclude_user_id=session.user_id,
    )
    db.commit()
    return comment
