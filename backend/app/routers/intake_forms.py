import os
import uuid
import datetime as dt
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import get_session, require_agency_staff, require_agency_admin, SessionContext
from ..notifications import (
    notify_form_sent, notify_form_submitted, notify_project_request_reviewed, notify_client_message,
)

router = APIRouter(tags=["intake-forms"])

STORAGE_ROOT = os.environ.get("FILE_STORAGE_ROOT", os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))
MAX_UPLOAD_BYTES = 15 * 1024 * 1024

# The one built-in template every agency gets automatically - exactly the
# fields from the assignment's example "New Project Request" form. Admins
# can still build fully custom templates (kind="custom") for anything else.
DEFAULT_PROJECT_REQUEST_FIELDS = [
    {"id": "project_name", "label": "Project Name", "type": "text", "options": None},
    {"id": "business_name", "label": "Business Name", "type": "text", "options": None},
    {"id": "requirements", "label": "Describe your requirements", "type": "textarea", "options": None},
    {"id": "deadline", "label": "Deadline", "type": "text", "options": None},
    {"id": "budget", "label": "Budget", "type": "text", "options": None},
    {"id": "brand_assets", "label": "Upload Brand Assets", "type": "file", "options": None},
]


class IntakeFieldIn(BaseModel):
    id: str
    label: str
    type: str = "text"  # text | textarea | select | file
    options: list[str] | None = None


class IntakeFormCreate(BaseModel):
    title: str
    description: str | None = None
    fields: list[IntakeFieldIn]


class SendFormRequest(BaseModel):
    form_id: str


class SubmitFormRequest(BaseModel):
    answers: dict


class ClientLogMessageIn(BaseModel):
    body: str
    project_id: str | None = None


def _client_or_404(db: Session, session: SessionContext, client_id: str) -> models.Client:
    """Staff: any client in their own agency. Client contact: only their own
    client - never someone else's, and never across agencies."""
    client = (
        db.query(models.Client)
        .filter(models.Client.id == client_id, models.Client.agency_id == session.agency_id)
        .first()
    )
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")
    if session.role == "client_user" and client.id != session.client_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")
    if session.role == "agency_member":
        pass  # members can chat/view same as admins here; sending forms/reviewing requests stays admin-only
    return client


def _get_or_create_default_template(db: Session, session: SessionContext) -> models.IntakeForm:
    existing = (
        db.query(models.IntakeForm)
        .filter(models.IntakeForm.agency_id == session.agency_id, models.IntakeForm.kind == "project_request")
        .first()
    )
    if existing:
        return existing
    form = models.IntakeForm(
        agency_id=session.agency_id, title="New Project Request", kind="project_request",
        description="The default form sent to new clients to scope out their first project.",
        fields=DEFAULT_PROJECT_REQUEST_FIELDS, created_by_user_id=session.user_id,
    )
    db.add(form)
    db.commit()
    db.refresh(form)
    return form


def _serialize_form(f: models.IntakeForm) -> dict:
    return {"id": f.id, "title": f.title, "description": f.description, "kind": f.kind, "fields": f.fields}


# ---- templates ----

@router.get("/intake-forms")
def list_intake_forms(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    _get_or_create_default_template(db, session)  # lazily ensure the default exists
    forms = db.query(models.IntakeForm).filter(models.IntakeForm.agency_id == session.agency_id).all()
    return [_serialize_form(f) for f in forms]


@router.post("/intake-forms")
def create_intake_form(body: IntakeFormCreate, session: SessionContext = Depends(require_agency_admin),
                        db: Session = Depends(get_db)):
    form = models.IntakeForm(
        agency_id=session.agency_id, title=body.title, description=body.description, kind="custom",
        fields=[f.model_dump() for f in body.fields], created_by_user_id=session.user_id,
    )
    db.add(form)
    db.commit()
    db.refresh(form)
    return _serialize_form(form)


# ---- sending a form to a specific client ----

@router.post("/clients/{client_id}/form-requests")
def send_form_to_client(client_id: str, body: SendFormRequest,
                         session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    client = _client_or_404(db, session, client_id)
    form = (
        db.query(models.IntakeForm)
        .filter(models.IntakeForm.id == body.form_id, models.IntakeForm.agency_id == session.agency_id)
        .first()
    )
    if not form:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found")

    fr = models.FormRequest(agency_id=session.agency_id, client_id=client.id, form_id=form.id,
                             sent_by_user_id=session.user_id)
    db.add(fr)
    db.add(models.ClientLogEntry(agency_id=session.agency_id, client_id=client.id, type="form_sent",
                                  author_user_id=session.user_id, body=f"Sent form: {form.title}"))
    db.commit()
    db.refresh(fr)
    notify_form_sent(db, agency_id=session.agency_id, client_id=client.id, form_title=form.title)
    db.commit()
    return {"id": fr.id, "status": fr.status, "form": _serialize_form(form)}


@router.get("/clients/{client_id}/form-requests")
def list_client_form_requests(client_id: str, session: SessionContext = Depends(get_session),
                               db: Session = Depends(get_db)):
    client = _client_or_404(db, session, client_id)
    rows = (
        db.query(models.FormRequest, models.IntakeForm)
        .join(models.IntakeForm, models.FormRequest.form_id == models.IntakeForm.id)
        .filter(models.FormRequest.client_id == client.id, models.FormRequest.agency_id == session.agency_id)
        .order_by(models.FormRequest.created_at.desc())
        .all()
    )
    return [
        {"id": fr.id, "status": fr.status, "created_at": fr.created_at.isoformat(),
         "form": _serialize_form(form)}
        for fr, form in rows
    ]


@router.get("/my/form-requests")
def list_my_form_requests(session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    if session.role != "client_user":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Client access only")
    rows = (
        db.query(models.FormRequest, models.IntakeForm)
        .join(models.IntakeForm, models.FormRequest.form_id == models.IntakeForm.id)
        .filter(models.FormRequest.client_id == session.client_id, models.FormRequest.agency_id == session.agency_id,
                models.FormRequest.status == "pending")
        .order_by(models.FormRequest.created_at.desc())
        .all()
    )
    return [
        {"id": fr.id, "status": fr.status, "created_at": fr.created_at.isoformat(),
         "form": _serialize_form(form)}
        for fr, form in rows
    ]


# ---- submitting (client, authenticated - NOT a public link) ----

@router.post("/form-requests/{form_request_id}/submit")
def submit_form_request(form_request_id: str, body: SubmitFormRequest,
                         session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    if session.role != "client_user":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Client access only")
    fr = (
        db.query(models.FormRequest)
        .filter(models.FormRequest.id == form_request_id, models.FormRequest.agency_id == session.agency_id,
                models.FormRequest.client_id == session.client_id)
        .first()
    )
    if not fr:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form request not found")
    if fr.status == "submitted":
        raise HTTPException(status.HTTP_409_CONFLICT, "This form was already submitted")

    form = db.query(models.IntakeForm).get(fr.form_id)
    client = db.query(models.Client).get(fr.client_id)

    submission = models.IntakeFormSubmission(
        agency_id=session.agency_id, form_request_id=fr.id, submitted_by_user_id=session.user_id,
        answers=body.answers,
    )
    db.add(submission)
    fr.status = "submitted"
    fr.submitted_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    db.refresh(submission)

    db.add(models.ClientLogEntry(agency_id=session.agency_id, client_id=client.id, type="form_submitted",
                                  author_user_id=session.user_id, body=f"Submitted form: {form.title}"))

    created_project_request = None
    if form.kind == "project_request":
        pr = models.ProjectRequest(
            agency_id=session.agency_id, client_id=client.id, submission_id=submission.id,
            project_name=body.answers.get("project_name") or "Untitled project request",
            business_name=body.answers.get("business_name"),
            requirements=body.answers.get("requirements"),
            deadline=body.answers.get("deadline"),
            budget=body.answers.get("budget"),
        )
        db.add(pr)
        created_project_request = pr

    notify_form_submitted(db, agency_id=session.agency_id, form_title=form.title, client_name=client.name)
    db.commit()
    if created_project_request:
        db.refresh(created_project_request)
    return {"status": "submitted", "submission_id": submission.id,
            "project_request_id": created_project_request.id if created_project_request else None}


@router.post("/intake-form-submissions/{submission_id}/files")
def upload_submission_file(
    submission_id: str, file: UploadFile = File(...),
    session: SessionContext = Depends(get_session), db: Session = Depends(get_db),
):
    """Brand asset uploads for a project-request submission - only the
    client who submitted it can attach files to it."""
    submission = (
        db.query(models.IntakeFormSubmission)
        .filter(models.IntakeFormSubmission.id == submission_id,
                models.IntakeFormSubmission.agency_id == session.agency_id)
        .first()
    )
    if not submission or (session.role == "client_user" and submission.submitted_by_user_id != session.user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Submission not found")

    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File too large (max 15MB)")

    sub_dir = os.path.join(STORAGE_ROOT, session.agency_id, "intake-submissions", submission_id)
    os.makedirs(sub_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{file.filename}"
    with open(os.path.join(sub_dir, stored_name), "wb") as out:
        out.write(contents)

    f = models.IntakeSubmissionFile(
        agency_id=session.agency_id, submission_id=submission_id, filename=file.filename,
        storage_path=os.path.join(session.agency_id, "intake-submissions", submission_id, stored_name),
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    return {"id": f.id, "filename": f.filename}


@router.get("/intake-form-submissions/{submission_id}/files")
def list_submission_files(submission_id: str, session: SessionContext = Depends(require_agency_staff),
                           db: Session = Depends(get_db)):
    files = (
        db.query(models.IntakeSubmissionFile)
        .filter(models.IntakeSubmissionFile.submission_id == submission_id,
                models.IntakeSubmissionFile.agency_id == session.agency_id)
        .all()
    )
    return [{"id": f.id, "filename": f.filename} for f in files]


@router.get("/intake-form-submissions/files/{file_id}/download")
def download_submission_file(file_id: str, session: SessionContext = Depends(require_agency_staff),
                              db: Session = Depends(get_db)):
    f = (
        db.query(models.IntakeSubmissionFile)
        .filter(models.IntakeSubmissionFile.id == file_id, models.IntakeSubmissionFile.agency_id == session.agency_id)
        .first()
    )
    if not f:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    disk_path = os.path.join(STORAGE_ROOT, f.storage_path)
    if not os.path.exists(disk_path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File missing from storage")
    return FileResponse(disk_path, filename=f.filename)


# ---- project requests (admin-only review) ----

@router.get("/project-requests")
def list_project_requests(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(models.ProjectRequest, models.Client)
        .join(models.Client, models.ProjectRequest.client_id == models.Client.id)
        .filter(models.ProjectRequest.agency_id == session.agency_id)
        .order_by(models.ProjectRequest.created_at.desc())
        .all()
    )
    return [
        {
            "id": pr.id, "client_id": pr.client_id, "client_name": client.name,
            "project_name": pr.project_name, "business_name": pr.business_name,
            "requirements": pr.requirements, "deadline": pr.deadline, "budget": pr.budget,
            "status": pr.status, "created_project_id": pr.created_project_id,
            "submission_id": pr.submission_id, "created_at": pr.created_at.isoformat(),
        }
        for pr, client in rows
    ]


@router.post("/project-requests/{request_id}/accept")
def accept_project_request(request_id: str, session: SessionContext = Depends(require_agency_admin),
                            db: Session = Depends(get_db)):
    pr = (
        db.query(models.ProjectRequest)
        .filter(models.ProjectRequest.id == request_id, models.ProjectRequest.agency_id == session.agency_id)
        .first()
    )
    if not pr:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project request not found")
    if pr.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Already reviewed")

    project = models.Project(agency_id=session.agency_id, client_id=pr.client_id,
                              name=pr.project_name, description=pr.requirements)
    db.add(project)
    db.flush()

    pr.status = "accepted"
    pr.reviewed_by_user_id = session.user_id
    pr.reviewed_at = dt.datetime.now(dt.timezone.utc)
    pr.created_project_id = project.id

    submission = db.query(models.IntakeFormSubmission).get(pr.submission_id)
    db.add(models.ClientLogEntry(agency_id=session.agency_id, client_id=pr.client_id, type="project_request_accepted",
                                  author_user_id=session.user_id,
                                  body=f"Accepted project request \"{pr.project_name}\" - project created."))
    db.commit()
    notify_project_request_reviewed(db, agency_id=session.agency_id, submitter_user_id=submission.submitted_by_user_id,
                                     project_name=pr.project_name, accepted=True)
    db.commit()
    return {"status": "accepted", "project_id": project.id}


@router.post("/project-requests/{request_id}/reject")
def reject_project_request(request_id: str, session: SessionContext = Depends(require_agency_admin),
                            db: Session = Depends(get_db)):
    pr = (
        db.query(models.ProjectRequest)
        .filter(models.ProjectRequest.id == request_id, models.ProjectRequest.agency_id == session.agency_id)
        .first()
    )
    if not pr:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project request not found")
    if pr.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Already reviewed")

    pr.status = "rejected"
    pr.reviewed_by_user_id = session.user_id
    pr.reviewed_at = dt.datetime.now(dt.timezone.utc)

    submission = db.query(models.IntakeFormSubmission).get(pr.submission_id)
    db.add(models.ClientLogEntry(agency_id=session.agency_id, client_id=pr.client_id, type="project_request_rejected",
                                  author_user_id=session.user_id,
                                  body=f"Declined project request \"{pr.project_name}\"."))
    db.commit()
    notify_project_request_reviewed(db, agency_id=session.agency_id, submitter_user_id=submission.submitted_by_user_id,
                                     project_name=pr.project_name, accepted=False)
    db.commit()
    return {"status": "rejected"}


# ---- per-client activity log (structured "chat" + system events) ----

@router.get("/clients/{client_id}/log")
def get_client_log(client_id: str, project_id: str = None,
                    session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    client = _client_or_404(db, session, client_id)
    q = (
        db.query(models.ClientLogEntry, models.User)
        .outerjoin(models.User, models.ClientLogEntry.author_user_id == models.User.id)
        .filter(models.ClientLogEntry.client_id == client.id, models.ClientLogEntry.agency_id == session.agency_id)
    )
    # Strict separation, same as switching between contacts in a chat app:
    # each conversation option only ever shows what was said while THAT
    # option was selected. General and each project are fully independent
    # threads - nothing bleeds between them.
    if project_id:
        q = q.filter(models.ClientLogEntry.project_id == project_id)
    else:
        q = q.filter(models.ClientLogEntry.project_id.is_(None))
    rows = q.order_by(models.ClientLogEntry.created_at).all()
    client_contact_ids = {
        r[0] for r in db.query(models.ClientMembership.user_id)
        .filter(models.ClientMembership.client_id == client.id).all()
    }

    def _display_name(user, is_client_author):
        # A client viewer never sees which specific staff member wrote a
        # message - "Agency team" every time, same masking task comments
        # already apply. Staff viewers always see everyone's real name,
        # including the client's own.
        if session.role == "client_user" and user and not is_client_author:
            return "Agency team"
        return user.name if user else "System"

    return [
        {
            "id": entry.id, "type": entry.type, "body": entry.body, "project_id": entry.project_id,
            "author_name": _display_name(user, bool(user and user.id in client_contact_ids)),
            "author_is_client": bool(user and user.id in client_contact_ids),
            "created_at": entry.created_at.isoformat(),
        }
        for entry, user in rows
    ]


@router.post("/clients/{client_id}/log")
def post_client_log_message(client_id: str, body: ClientLogMessageIn,
                             session: SessionContext = Depends(get_session), db: Session = Depends(get_db)):
    client = _client_or_404(db, session, client_id)

    conversation_label = "General"
    if body.project_id:
        # Never trust a client-supplied project_id at face value - confirm
        # it's actually one of THIS client's projects in THIS agency before
        # tagging the message with it, otherwise a message could end up
        # scoped to a project it has no business being associated with.
        project = (
            db.query(models.Project)
            .filter(models.Project.id == body.project_id, models.Project.agency_id == session.agency_id,
                    models.Project.client_id == client.id)
            .first()
        )
        if not project:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found for this client")
        conversation_label = project.name

    entry = models.ClientLogEntry(agency_id=session.agency_id, client_id=client.id, type="message",
                                   author_user_id=session.user_id, body=body.body, project_id=body.project_id)
    db.add(entry)
    db.commit()

    user = db.query(models.User).get(session.user_id)
    notify_client_message(db, agency_id=session.agency_id, client_id=client.id,
                           sender_is_client=(session.role == "client_user"),
                           sender_name=user.name, actor_user_id=session.user_id, body_text=body.body,
                           conversation_label=conversation_label)
    db.commit()
    return {"status": "posted"}
