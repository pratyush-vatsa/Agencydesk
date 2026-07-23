import os
import time
import uuid
from typing import Optional

from jose import jwt, JWTError
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SECRET_KEY = os.environ.get("JWT_SECRET", "dev-secret-change-me")
ALGORITHM = "HS256"

# Short-lived "login" token: proves *who you are* but is not scoped to any
# tenant yet. It cannot be used to read/write any agency data - only to list
# available contexts and select one.
LOGIN_TOKEN_TTL_SECONDS = 5 * 60

# Scoped "session" token: identity + exactly one (agency_id, role[, client_id])
# context. Every data endpoint requires this kind of token, and every query
# filters by the agency_id baked into it - the client can never pass its own
# agency_id and have it trusted.
SESSION_TOKEN_TTL_SECONDS = 8 * 60 * 60


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return pwd_context.verify(password, hashed)


def create_login_token(user_id: str) -> str:
    payload = {
        "type": "login",
        "sub": user_id,
        "exp": time.time() + LOGIN_TOKEN_TTL_SECONDS,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_session_token(*, user_id: str, agency_id: str, role: str, name: str,
                          client_id: Optional[str] = None) -> str:
    payload = {
        "type": "session",
        "sub": user_id,
        "agency_id": agency_id,
        "role": role,
        "name": name,
        "client_id": client_id,
        "exp": time.time() + SESSION_TOKEN_TTL_SECONDS,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None


def create_platform_token(user_id: str) -> str:
    payload = {
        "type": "platform",
        "sub": user_id,
        "exp": time.time() + SESSION_TOKEN_TTL_SECONDS,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def new_invite_token() -> str:
    return uuid.uuid4().hex


def new_secure_token() -> str:
    """Same shape as an invite token - a random, unguessable, single-use
    string - used for password reset and email verification links."""
    return uuid.uuid4().hex
