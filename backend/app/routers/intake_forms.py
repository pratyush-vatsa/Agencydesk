import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_staff, require_agency_admin, SessionContext

router = APIRouter(tags=["intake-forms"])


class IntakeFieldIn(BaseModel):
    id: str
    label: str
    type: str = "text"  # text | textarea | select
    options: list[str] | None = None


class IntakeFormCreate(BaseModel):
    title: str
    description: str | None = None
    client_id: str | None = None
    fields: list[IntakeFieldIn]


class IntakeSubmitRequest(BaseModel):
    submitter_name: str
    submitter_email: EmailStr
    answers: dict


def _serialize_form(f: models.IntakeForm, submission_count: int = None) -> dict:
    out = {
        "id": f.id, "title": f.title, "description": f.description,
        "client_id": f.client_id, "fields": f.fields, "is_active": f.is_active,
        "public_token": f.public_token,
    }
    if submission_count is not None:
        out["submission_count"] = submission_count
    return out


# ---- agency-side (authenticated) ----

@router.post("/intake-forms")
def create_intake_form(body: IntakeFormCreate, session: SessionContext = Depends(require_agency_admin),
                        db: Session = Depends(get_db)):
    if body.client_id:
        client = (
            db.query(models.Client)
            .filter(models.Client.id == body.client_id, models.Client.agency_id == session.agency_id)
            .first()
        )
        if not client:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found in this agency")

    form = models.IntakeForm(
        agency_id=session.agency_id, client_id=body.client_id, title=body.title,
        description=body.description, fields=[f.model_dump() for f in body.fields],
        public_token=uuid.uuid4().hex, created_by_user_id=session.user_id,
    )
    db.add(form)
    db.commit()
    db.refresh(form)
    return _serialize_form(form, 0)


@router.get("/intake-forms")
def list_intake_forms(session: SessionContext = Depends(require_agency_staff), db: Session = Depends(get_db)):
    forms = db.query(models.IntakeForm).filter(models.IntakeForm.agency_id == session.agency_id).all()
    result = []
    for f in forms:
        count = (
            db.query(models.IntakeFormSubmission)
            .filter(models.IntakeFormSubmission.form_id == f.id)
            .count()
        )
        result.append(_serialize_form(f, count))
    return result


@router.get("/intake-forms/{form_id}/submissions")
def list_submissions(form_id: str, session: SessionContext = Depends(require_agency_staff),
                      db: Session = Depends(get_db)):
    form = (
        db.query(models.IntakeForm)
        .filter(models.IntakeForm.id == form_id, models.IntakeForm.agency_id == session.agency_id)
        .first()
    )
    if not form:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found")
    subs = (
        db.query(models.IntakeFormSubmission)
        .filter(models.IntakeFormSubmission.form_id == form_id)
        .order_by(models.IntakeFormSubmission.created_at.desc())
        .all()
    )
    return [
        {
            "id": s.id, "submitter_name": s.submitter_name, "submitter_email": s.submitter_email,
            "answers": s.answers, "created_at": s.created_at.isoformat(),
        }
        for s in subs
    ]


@router.patch("/intake-forms/{form_id}/deactivate")
def deactivate_form(form_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    form = (
        db.query(models.IntakeForm)
        .filter(models.IntakeForm.id == form_id, models.IntakeForm.agency_id == session.agency_id)
        .first()
    )
    if not form:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found")
    form.is_active = not form.is_active
    db.commit()
    return {"is_active": form.is_active}


# ---- public (NO auth - anyone with the link) ----

@router.get("/public/intake-forms/{public_token}")
def get_public_form(public_token: str, db: Session = Depends(get_db)):
    """
    Deliberately unauthenticated: a prospective client filling this out has
    no AgencyDesk account. Gated only by the unguessable token - the same
    'possession of a random token = access to this one thing' pattern
    invites already use. Only exposes what's needed to render the form,
    nothing about the agency's other data.
    """
    form = (
        db.query(models.IntakeForm)
        .filter(models.IntakeForm.public_token == public_token, models.IntakeForm.is_active == True)  # noqa: E712
        .first()
    )
    if not form:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found or no longer accepting responses")
    agency = db.query(models.Agency).get(form.agency_id)
    return {
        "title": form.title, "description": form.description, "fields": form.fields,
        "agency_name": agency.name,
    }


@router.post("/public/intake-forms/{public_token}/submit")
def submit_public_form(public_token: str, body: IntakeSubmitRequest, db: Session = Depends(get_db)):
    form = (
        db.query(models.IntakeForm)
        .filter(models.IntakeForm.public_token == public_token, models.IntakeForm.is_active == True)  # noqa: E712
        .first()
    )
    if not form:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Form not found or no longer accepting responses")

    submission = models.IntakeFormSubmission(
        agency_id=form.agency_id, form_id=form.id,
        submitter_name=body.submitter_name, submitter_email=body.submitter_email,
        answers=body.answers,
    )
    db.add(submission)
    db.commit()
    return {"status": "submitted"}
