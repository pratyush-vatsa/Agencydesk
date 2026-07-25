import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, SessionContext, assignable_project_ids
from ..notifications import notify_team_message_posted

router = APIRouter(tags=["team-chat"])

STORAGE_ROOT = os.environ.get("FILE_STORAGE_ROOT", os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class TeamMessageIn(BaseModel):
    body: str


class PollCreate(BaseModel):
    question: str
    options: list[str]


class VoteRequest(BaseModel):
    option_id: str


class ReactionRequest(BaseModel):
    emoji: str


def _check_project_access(db: Session, session: SessionContext, project_id: str) -> models.Project:
    project = db.query(models.Project).filter(models.Project.id == project_id,
                                                models.Project.agency_id == session.agency_id).first()
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if session.role == "agency_member" and project_id not in assignable_project_ids(db, session):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not assigned to this project")
    return project


def _agency_member_ids(db: Session, agency_id: str) -> set:
    return {
        r[0] for r in db.query(models.AgencyMembership.user_id)
        .filter(models.AgencyMembership.agency_id == agency_id,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .all()
    }


def _project_member_ids(db: Session, project_id: str) -> set:
    return {
        r[0] for r in db.query(models.ProjectAssignment.user_id)
        .filter(models.ProjectAssignment.project_id == project_id).all()
    }


def _enrich_messages(db: Session, session: SessionContext, rows) -> list[dict]:
    message_ids = [m.id for m, _u in rows]
    if not message_ids:
        return []

    reactions = (
        db.query(models.TeamMessageReaction)
        .filter(models.TeamMessageReaction.message_id.in_(message_ids))
        .all()
    )
    reactions_by_message = {}
    for r in reactions:
        bucket = reactions_by_message.setdefault(r.message_id, {})
        entry = bucket.setdefault(r.emoji, {"count": 0, "reacted_by_me": False})
        entry["count"] += 1
        if r.user_id == session.user_id:
            entry["reacted_by_me"] = True

    polls = (
        db.query(models.TeamMessagePoll)
        .filter(models.TeamMessagePoll.message_id.in_(message_ids))
        .all()
    )
    polls_by_message = {p.message_id: p for p in polls}
    poll_ids = [p.id for p in polls]

    options_by_poll = {}
    if poll_ids:
        options = (
            db.query(models.TeamMessagePollOption)
            .filter(models.TeamMessagePollOption.poll_id.in_(poll_ids))
            .order_by(models.TeamMessagePollOption.sort_order)
            .all()
        )
        for o in options:
            options_by_poll.setdefault(o.poll_id, []).append(o)

        votes = db.query(models.TeamMessagePollVote).filter(models.TeamMessagePollVote.poll_id.in_(poll_ids)).all()
    else:
        votes = []
    vote_counts = {}
    my_votes = {}
    for v in votes:
        vote_counts[v.option_id] = vote_counts.get(v.option_id, 0) + 1
        if v.user_id == session.user_id:
            my_votes[v.poll_id] = v.option_id

    out = []
    for m, u in rows:
        entry = {
            "id": m.id, "body": m.body, "author_name": u.name, "author_id": u.id,
            "created_at": m.created_at.isoformat(),
            "attachment_url": m.attachment_url, "attachment_filename": m.attachment_filename,
            "attachment_content_type": m.attachment_content_type,
            "reactions": [
                {"emoji": emoji, "count": data["count"], "reacted_by_me": data["reacted_by_me"]}
                for emoji, data in reactions_by_message.get(m.id, {}).items()
            ],
            "poll": None,
        }
        poll = polls_by_message.get(m.id)
        if poll:
            entry["poll"] = {
                "id": poll.id, "question": poll.question,
                "options": [
                    {"id": o.id, "text": o.text, "votes": vote_counts.get(o.id, 0)}
                    for o in options_by_poll.get(poll.id, [])
                ],
                "my_vote_option_id": my_votes.get(poll.id),
            }
        out.append(entry)
    return out


@router.get("/team/chat")
def list_agency_messages(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    """
    The agency-wide channel - every active staff member sees this
    automatically the moment they're active in the agency, no separate
    'join' step and no per-message project check needed (project_id IS
    NULL is exactly what marks a message as belonging to this channel
    rather than a specific project's).
    """
    rows = (
        db.query(models.TeamMessage, models.User)
        .join(models.User, models.TeamMessage.author_user_id == models.User.id)
        .filter(models.TeamMessage.agency_id == session.agency_id, models.TeamMessage.project_id.is_(None))
        .order_by(models.TeamMessage.created_at)
        .limit(200)
        .all()
    )
    return _enrich_messages(db, session, rows)


@router.post("/team/chat")
def post_agency_message(body: TeamMessageIn, session: SessionContext = Depends(require_agency_staff),
                         db: Session = Depends(get_db)):
    msg = models.TeamMessage(agency_id=session.agency_id, project_id=None,
                              author_user_id=session.user_id, body=body.body)
    db.add(msg)
    db.commit()

    author = db.query(models.User).get(session.user_id)
    notify_team_message_posted(db, agency_id=session.agency_id, project_id=None,
                                member_ids=_agency_member_ids(db, session.agency_id),
                                author_name=author.name, actor_user_id=session.user_id, preview=body.body)
    db.commit()
    return {"status": "posted", "id": msg.id}


@router.post("/team/chat/upload")
def post_agency_message_with_attachment(
    file: UploadFile = File(...), caption: str = Form(""),
    session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db),
):
    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File too large (max 25MB)")

    chat_dir = os.path.join(STORAGE_ROOT, session.agency_id, "team-chat", "agency")
    os.makedirs(chat_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{file.filename}"
    with open(os.path.join(chat_dir, stored_name), "wb") as out:
        out.write(contents)

    msg = models.TeamMessage(
        agency_id=session.agency_id, project_id=None, author_user_id=session.user_id, body=caption or None,
        attachment_url=f"/team/chat/attachments/{stored_name}",
        attachment_filename=file.filename, attachment_content_type=file.content_type,
    )
    db.add(msg)
    db.commit()

    author = db.query(models.User).get(session.user_id)
    notify_team_message_posted(db, agency_id=session.agency_id, project_id=None,
                                member_ids=_agency_member_ids(db, session.agency_id),
                                author_name=author.name, actor_user_id=session.user_id,
                                preview=caption or f"sent {file.filename}")
    db.commit()
    return {"status": "posted", "id": msg.id}


@router.get("/team/chat/attachments/{filename}")
def get_agency_chat_attachment(filename: str, session: SessionContext = Depends(require_agency_staff)):
    path = os.path.join(STORAGE_ROOT, session.agency_id, "team-chat", "agency", filename)
    if not os.path.isfile(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return FileResponse(path)


@router.post("/team/chat/poll")
def create_agency_poll_message(body: PollCreate, session: SessionContext = Depends(require_agency_staff),
                                db: Session = Depends(get_db)):
    if len(body.options) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A poll needs at least 2 options")

    msg = models.TeamMessage(agency_id=session.agency_id, project_id=None,
                              author_user_id=session.user_id, body=None)
    db.add(msg)
    db.flush()

    poll = models.TeamMessagePoll(agency_id=session.agency_id, message_id=msg.id, question=body.question)
    db.add(poll)
    db.flush()
    for i, text in enumerate(body.options):
        db.add(models.TeamMessagePollOption(agency_id=session.agency_id, poll_id=poll.id, text=text, sort_order=i))
    db.commit()

    author = db.query(models.User).get(session.user_id)
    notify_team_message_posted(db, agency_id=session.agency_id, project_id=None,
                                member_ids=_agency_member_ids(db, session.agency_id),
                                author_name=author.name, actor_user_id=session.user_id,
                                preview=f"started a poll: {body.question}")
    db.commit()
    return {"status": "posted", "id": msg.id, "poll_id": poll.id}


@router.get("/projects/{project_id}/chat")
def list_team_messages(project_id: str, session: SessionContext = Depends(require_agency_staff),
                        db: Session = Depends(get_db)):
    _check_project_access(db, session, project_id)
    rows = (
        db.query(models.TeamMessage, models.User)
        .join(models.User, models.TeamMessage.author_user_id == models.User.id)
        .filter(models.TeamMessage.project_id == project_id)
        .order_by(models.TeamMessage.created_at)
        .limit(200)
        .all()
    )
    return _enrich_messages(db, session, rows)


@router.post("/projects/{project_id}/chat")
def post_team_message(project_id: str, body: TeamMessageIn, session: SessionContext = Depends(require_agency_staff),
                       db: Session = Depends(get_db)):
    _check_project_access(db, session, project_id)
    msg = models.TeamMessage(agency_id=session.agency_id, project_id=project_id,
                              author_user_id=session.user_id, body=body.body)
    db.add(msg)
    db.commit()

    author = db.query(models.User).get(session.user_id)
    notify_team_message_posted(db, agency_id=session.agency_id, project_id=project_id,
                                member_ids=_project_member_ids(db, project_id),
                                author_name=author.name, actor_user_id=session.user_id, preview=body.body)
    db.commit()
    return {"status": "posted", "id": msg.id}


@router.post("/projects/{project_id}/chat/upload")
def post_team_message_with_attachment(
    project_id: str, file: UploadFile = File(...), caption: str = Form(""),
    session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db),
):
    _check_project_access(db, session, project_id)
    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File too large (max 25MB)")

    chat_dir = os.path.join(STORAGE_ROOT, session.agency_id, "team-chat", project_id)
    os.makedirs(chat_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{file.filename}"
    with open(os.path.join(chat_dir, stored_name), "wb") as out:
        out.write(contents)

    msg = models.TeamMessage(
        agency_id=session.agency_id, project_id=project_id, author_user_id=session.user_id, body=caption or None,
        attachment_url=f"/projects/{project_id}/chat/attachments/{stored_name}",
        attachment_filename=file.filename, attachment_content_type=file.content_type,
    )
    db.add(msg)
    db.commit()

    author = db.query(models.User).get(session.user_id)
    notify_team_message_posted(db, agency_id=session.agency_id, project_id=project_id,
                                member_ids=_project_member_ids(db, project_id),
                                author_name=author.name, actor_user_id=session.user_id,
                                preview=caption or f"sent {file.filename}")
    db.commit()
    return {"status": "posted", "id": msg.id}


@router.get("/projects/{project_id}/chat/attachments/{filename}")
def get_team_chat_attachment(project_id: str, filename: str,
                              session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    _check_project_access(db, session, project_id)
    path = os.path.join(STORAGE_ROOT, session.agency_id, "team-chat", project_id, filename)
    if not os.path.isfile(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return FileResponse(path)


@router.post("/projects/{project_id}/chat/poll")
def create_poll_message(project_id: str, body: PollCreate, session: SessionContext = Depends(require_agency_staff),
                         db: Session = Depends(get_db)):
    _check_project_access(db, session, project_id)
    if len(body.options) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A poll needs at least 2 options")

    msg = models.TeamMessage(agency_id=session.agency_id, project_id=project_id,
                              author_user_id=session.user_id, body=None)
    db.add(msg)
    db.flush()

    poll = models.TeamMessagePoll(agency_id=session.agency_id, message_id=msg.id, question=body.question)
    db.add(poll)
    db.flush()

    for i, text in enumerate(body.options):
        db.add(models.TeamMessagePollOption(agency_id=session.agency_id, poll_id=poll.id, text=text, sort_order=i))
    db.commit()

    author = db.query(models.User).get(session.user_id)
    notify_team_message_posted(db, agency_id=session.agency_id, project_id=project_id,
                                member_ids=_project_member_ids(db, project_id),
                                author_name=author.name, actor_user_id=session.user_id,
                                preview=f"started a poll: {body.question}")
    db.commit()
    return {"status": "posted", "id": msg.id, "poll_id": poll.id}


@router.post("/team-chat/polls/{poll_id}/vote")
def vote_on_poll(poll_id: str, body: VoteRequest, session: SessionContext = Depends(require_agency_staff),
                  db: Session = Depends(get_db)):
    poll = db.query(models.TeamMessagePoll).filter(models.TeamMessagePoll.id == poll_id,
                                                     models.TeamMessagePoll.agency_id == session.agency_id).first()
    if not poll:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Poll not found")
    message = db.query(models.TeamMessage).get(poll.message_id)
    if message.project_id:
        _check_project_access(db, session, message.project_id)

    option = db.query(models.TeamMessagePollOption).filter(
        models.TeamMessagePollOption.id == body.option_id, models.TeamMessagePollOption.poll_id == poll_id
    ).first()
    if not option:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid option for this poll")

    existing = (
        db.query(models.TeamMessagePollVote)
        .filter(models.TeamMessagePollVote.poll_id == poll_id, models.TeamMessagePollVote.user_id == session.user_id)
        .first()
    )
    if existing:
        existing.option_id = body.option_id
    else:
        db.add(models.TeamMessagePollVote(agency_id=session.agency_id, poll_id=poll_id,
                                           option_id=body.option_id, user_id=session.user_id))
    db.commit()
    return {"status": "voted"}


@router.post("/team-chat/{message_id}/reactions")
def toggle_reaction(message_id: str, body: ReactionRequest, session: SessionContext = Depends(require_agency_staff),
                     db: Session = Depends(get_db)):
    message = db.query(models.TeamMessage).filter(models.TeamMessage.id == message_id,
                                                    models.TeamMessage.agency_id == session.agency_id).first()
    if not message:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message not found")
    if message.project_id:
        _check_project_access(db, session, message.project_id)

    existing = (
        db.query(models.TeamMessageReaction)
        .filter(models.TeamMessageReaction.message_id == message_id,
                models.TeamMessageReaction.user_id == session.user_id,
                models.TeamMessageReaction.emoji == body.emoji)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        return {"status": "removed"}
    db.add(models.TeamMessageReaction(agency_id=session.agency_id, message_id=message_id,
                                       user_id=session.user_id, emoji=body.emoji))
    db.commit()
    return {"status": "added"}
