import os
os.environ["DATABASE_URL"] = "postgresql://postgres:postgres@localhost/agencydesk_test"

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import get_db
from app import models
from app.auth import hash_password

TEST_DB_URL = os.environ["DATABASE_URL"]
engine = create_engine(TEST_DB_URL)
TestingSessionLocal = sessionmaker(bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)

PASSWORD = "password123"


@pytest.fixture(autouse=True)
def clean_db():
    """Wipe and rebuild the schema before every test for full isolation between tests."""
    models.Base.metadata.drop_all(engine)
    models.Base.metadata.create_all(engine)
    yield


def db():
    return TestingSessionLocal()


def make_agency(name):
    d = db()
    a = models.Agency(name=name)
    d.add(a)
    d.commit()
    d.refresh(a)
    d.close()
    return a.id


def make_user(email, name="Test User"):
    d = db()
    u = models.User(email=email, name=name, hashed_password=hash_password(PASSWORD),
                     email_verified_at=datetime.now(timezone.utc))
    d.add(u)
    d.commit()
    d.refresh(u)
    d.close()
    return u.id


def make_agency_membership(user_id, agency_id, role="agency_admin", status="active"):
    d = db()
    m = models.AgencyMembership(user_id=user_id, agency_id=agency_id,
                                 role=models.AgencyRole(role), status=models.MembershipStatus(status))
    d.add(m)
    d.commit()
    d.close()


def make_client_company(agency_id, name="Client Co"):
    d = db()
    c = models.Client(agency_id=agency_id, name=name)
    d.add(c)
    d.commit()
    d.refresh(c)
    d.close()
    return c.id


def make_client_membership(user_id, client_id, agency_id):
    d = db()
    m = models.ClientMembership(user_id=user_id, client_id=client_id, agency_id=agency_id)
    d.add(m)
    d.commit()
    d.close()


def make_project(agency_id, client_id, name="Project"):
    d = db()
    p = models.Project(agency_id=agency_id, client_id=client_id, name=name)
    d.add(p)
    d.commit()
    d.refresh(p)
    d.close()
    return p.id


def make_task(agency_id, project_id, title="Task", visibility="internal", assignee_user_id=None):
    d = db()
    t = models.Task(agency_id=agency_id, project_id=project_id, title=title,
                     visibility=models.Visibility(visibility), assignee_user_id=assignee_user_id)
    d.add(t)
    d.commit()
    d.refresh(t)
    d.close()
    return t.id


def login_and_select(email, agency_id, kind="agency", client_id=None):
    r = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    login_token = r.json()["login_token"]
    body = {"kind": kind, "agency_id": agency_id}
    if client_id:
        body["client_id"] = client_id
    r = client.post("/auth/select-context", json=body,
                     headers={"Authorization": f"Bearer {login_token}"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}
