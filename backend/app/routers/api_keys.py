import hashlib
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_admin, SessionContext, API_KEY_PREFIX

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class ApiKeyCreate(BaseModel):
    name: str


@router.get("")
def list_api_keys(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(models.ApiKey)
        .filter(models.ApiKey.agency_id == session.agency_id, models.ApiKey.revoked_at.is_(None))
        .all()
    )
    return [
        {"id": k.id, "name": k.name, "key_prefix": k.key_prefix, "created_at": k.created_at.isoformat(),
         "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None}
        for k in rows
    ]


@router.post("")
def create_api_key(body: ApiKeyCreate, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    raw_key = f"{API_KEY_PREFIX}{secrets.token_hex(24)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()

    key = models.ApiKey(agency_id=session.agency_id, name=body.name, key_hash=key_hash,
                         key_prefix=raw_key[:len(API_KEY_PREFIX) + 6], created_by_user_id=session.user_id)
    db.add(key)
    db.commit()
    db.refresh(key)
    return {"id": key.id, "name": key.name, "api_key": raw_key}


@router.delete("/{key_id}")
def revoke_api_key(key_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    key = (
        db.query(models.ApiKey)
        .filter(models.ApiKey.id == key_id, models.ApiKey.agency_id == session.agency_id)
        .first()
    )
    if not key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")
    key.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "revoked"}
