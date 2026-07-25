import os
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import or_, and_
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, SessionContext
from ..notifications import notify_direct_message_sent

router = APIRouter(prefix="/direct-messages", tags=["direct-messages"])

STORAGE_ROOT = os.environ.get("FILE_STORAGE_ROOT", os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class DirectMessageIn(BaseModel):
    recipient_user_id: str
    body: str
    task_id: str | None = None
    project_id: str | None = None


def _thread_filter(session: SessionContext, other_user_id: str, task_id: str | None, project_id: str | None):
    return and_(
        or_(
            and_(models.DirectMessage.sender_user_id == session.user_id,
                 models.DirectMessage.recipient_user_id == other_user_id),
            and_(models.DirectMessage.sender_user_id == other_user_id,
                 models.DirectMessage.recipient_user_id == session.user_id),
        ),
        models.DirectMessage.task_id == task_id,
        models.DirectMessage.project_id == project_id,
        models.DirectMessage.agency_id == session.agency_id,
    )


def _enrich(db: Session, session: SessionContext, rows: list[models.DirectMessage]) -> list[dict]:
    message_ids = [m.id for m in rows]
    reactions = (
        db.query(models.DirectMessageReaction)
        .filter(models.DirectMessageReaction.message_id.in_(message_ids))
        .all()
    ) if message_ids else []
    reactions_by_message = {}
    for r in reactions:
        bucket = reactions_by_message.setdefault(r.message_id, {})
        entry = bucket.setdefault(r.emoji, {"count": 0, "reacted_by_me": False})
        entry["count"] += 1
        if r.user_id == session.user_id:
            entry["reacted_by_me"] = True

    return [
        {
            "id": m.id, "sender_user_id": m.sender_user_id, "recipient_user_id": m.recipient_user_id,
            "body": m.body, "task_id": m.task_id, "project_id": m.project_id,
            "attachment_url": m.attachment_url, "attachment_filename": m.attachment_filename,
            "attachment_content_type": m.attachment_content_type,
            "read_at": m.read_at.isoformat() if m.read_at else None,
            "created_at": m.created_at.isoformat(),
            "reactions": [
                {"emoji": emoji, "count": data["count"], "reacted_by_me": data["reacted_by_me"]}
                for emoji, data in reactions_by_message.get(m.id, {}).items()
            ],
        }
        for m in rows
    ]


@router.get("/conversations")
def list_conversations(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    rows = (
        db.query(models.DirectMessage)
        .filter(
            or_(models.DirectMessage.sender_user_id == session.user_id,
                models.DirectMessage.recipient_user_id == session.user_id),
            models.DirectMessage.agency_id == session.agency_id,
        )
        .order_by(models.DirectMessage.created_at.desc())
        .all()
    )
    seen = {}
    for m in rows:
        other = m.recipient_user_id if m.sender_user_id == session.user_id else m.sender_user_id
        key = (other, m.task_id, m.project_id)
        if key not in seen:
            seen[key] = m

    conversations = []
    for (other_user_id, task_id, project_id), last_message in seen.items():
        other = db.query(models.User).get(other_user_id)
        unread = (
            db.query(models.DirectMessage)
            .filter(models.DirectMessage.recipient_user_id == session.user_id,
                    models.DirectMessage.sender_user_id == other_user_id,
                    models.DirectMessage.task_id == task_id, models.DirectMessage.project_id == project_id,
                    models.DirectMessage.read_at.is_(None))
            .count()
        )
        conversations.append({
            "other_user_id": other_user_id, "other_user_name": other.name if other else "Unknown",
            "task_id": task_id, "project_id": project_id,
            "last_message_body": last_message.body, "last_message_at": last_message.created_at.isoformat(),
            "unread_count": unread,
        })
    conversations.sort(key=lambda c: c["last_message_at"], reverse=True)
    return conversations


@router.get("/thread/{other_user_id}")
def get_thread(other_user_id: str, task_id: str | None = None, project_id: str | None = None,
               session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    rows = (
        db.query(models.DirectMessage)
        .filter(_thread_filter(session, other_user_id, task_id, project_id))
        .order_by(models.DirectMessage.created_at)
        .all()
    )
    unread_to_me = [m for m in rows if m.recipient_user_id == session.user_id and m.read_at is None]
    if unread_to_me:
        now = datetime.now(timezone.utc)
        for m in unread_to_me:
            m.read_at = now
        db.commit()

    return _enrich(db, session, rows)


@router.post("")
def send_direct_message(body: DirectMessageIn, session: SessionContext = Depends(require_agency_staff),
                         db: Session = Depends(get_db)):
    recipient = db.query(models.User).get(body.recipient_user_id)
    if not recipient:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recipient not found")
    is_colleague = (
        db.query(models.AgencyMembership)
        .filter(models.AgencyMembership.user_id == body.recipient_user_id,
                models.AgencyMembership.agency_id == session.agency_id)
        .first()
    )
    if not is_colleague:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Recipient must be a staff member of your agency")

    msg = models.DirectMessage(
        agency_id=session.agency_id, sender_user_id=session.user_id, recipient_user_id=body.recipient_user_id,
        task_id=body.task_id, project_id=body.project_id, body=body.body,
    )
    db.add(msg)
    db.commit()

    sender = db.query(models.User).get(session.user_id)
    notify_direct_message_sent(db, agency_id=session.agency_id, recipient_user_id=body.recipient_user_id,
                                sender_name=sender.name, preview=body.body,
                                task_id=body.task_id, project_id=body.project_id)
    db.commit()
    return {"status": "sent", "id": msg.id}


@router.post("/upload")
def send_direct_message_with_attachment(
    recipient_user_id: str = Form(...), caption: str = Form(""),
    task_id: str = Form(None), project_id: str = Form(None),
    file: UploadFile = File(...),
    session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db),
):
    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File too large (max 25MB)")

    dm_dir = os.path.join(STORAGE_ROOT, session.agency_id, "direct-messages")
    os.makedirs(dm_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{file.filename}"
    with open(os.path.join(dm_dir, stored_name), "wb") as out:
        out.write(contents)

    msg = models.DirectMessage(
        agency_id=session.agency_id, sender_user_id=session.user_id, recipient_user_id=recipient_user_id,
        task_id=task_id or None, project_id=project_id or None, body=caption or None,
        attachment_url=f"/direct-messages/attachments/{session.agency_id}/{stored_name}",
        attachment_filename=file.filename, attachment_content_type=file.content_type,
    )
    db.add(msg)
    db.commit()

    sender = db.query(models.User).get(session.user_id)
    notify_direct_message_sent(db, agency_id=session.agency_id, recipient_user_id=recipient_user_id,
                                sender_name=sender.name, preview=caption or f"sent {file.filename}",
                                task_id=task_id or None, project_id=project_id or None)
    db.commit()
    return {"status": "sent", "id": msg.id}


@router.get("/attachments/{agency_id}/{filename}")
def get_dm_attachment(agency_id: str, filename: str, session: SessionContext = Depends(require_agency_staff)):
    if agency_id != session.agency_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    path = os.path.join(STORAGE_ROOT, agency_id, "direct-messages", filename)
    if not os.path.isfile(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return FileResponse(path)


@router.post("/{message_id}/reactions")
def toggle_dm_reaction(message_id: str, emoji: str, session: SessionContext = Depends(require_agency_staff),
                        db: Session = Depends(get_db)):
    message = db.query(models.DirectMessage).filter(
        models.DirectMessage.id == message_id, models.DirectMessage.agency_id == session.agency_id,
        or_(models.DirectMessage.sender_user_id == session.user_id,
            models.DirectMessage.recipient_user_id == session.user_id),
    ).first()
    if not message:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message not found")

    existing = (
        db.query(models.DirectMessageReaction)
        .filter(models.DirectMessageReaction.message_id == message_id,
                models.DirectMessageReaction.user_id == session.user_id,
                models.DirectMessageReaction.emoji == emoji)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        return {"status": "removed"}
    db.add(models.DirectMessageReaction(agency_id=session.agency_id, message_id=message_id,
                                         user_id=session.user_id, emoji=emoji))
    db.commit()
    return {"status": "added"}
