"""
Seed data for AgencyDesk.

Creates:
  - Two agencies: "Pixel & Co" and "Northwind Digital"
  - Agency staff in each (admin + member)
  - A client company in each agency, with a client_user contact
  - ONE PERSON who is a client contact for BOTH agencies under the SAME
    email, with different roles - this is the "one person, two agencies"
    edge case made concrete.
  - Projects, a mix of internal/client-visible tasks, comments, a file
    pending approval, and time entries.

Run with: python seed.py   (after `alembic upgrade head`)
All seeded users share one password, printed at the end of this script's
output. Set SEED_PASSWORD in your own environment if you want a fixed,
memorable one for repeated local testing - otherwise a fresh random one
is generated every time you run this, specifically so no real credential
ever sits in this file or in git history.
"""
from datetime import date, timedelta, datetime, timezone
import os
import secrets
import uuid

from app.database import SessionLocal, engine
from app import models
from app.auth import hash_password
from app.default_templates import seed_default_templates

PASSWORD = os.environ.get("SEED_PASSWORD") or secrets.token_urlsafe(12)

STORAGE_ROOT = os.path.join(os.path.dirname(__file__), "uploads")


def seed_file(agency_id, task_id, filename, content: bytes) -> str:
    """Writes a real placeholder file to disk so /files/{id}/download actually
    works for seeded data too, and returns the storage_path to save on the row."""
    task_dir = os.path.join(STORAGE_ROOT, agency_id, task_id)
    os.makedirs(task_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{filename}"
    with open(os.path.join(task_dir, stored_name), "wb") as f:
        f.write(content)
    return os.path.join(agency_id, task_id, stored_name)


import shutil
shutil.rmtree(STORAGE_ROOT, ignore_errors=True)

db = SessionLocal()

# Wipe existing data for a clean, idempotent seed (dev convenience only).
for table in reversed(models.Base.metadata.sorted_tables):
    db.execute(table.delete())
db.commit()


def make_user(email, name):
    u = models.User(email=email, name=name, hashed_password=hash_password(PASSWORD),
                     email_verified_at=datetime.now(timezone.utc))
    db.add(u)
    db.flush()
    return u


# --- Agency 1: Pixel & Co ---------------------------------------------------
pixel = models.Agency(name="Pixel & Co", email_domain="pixelco.dev")
db.add(pixel)
db.flush()

pixel_admin = make_user("admin@pixelco.dev", "Priya (Pixel Admin)")
pixel_member = make_user("dev@pixelco.dev", "Dev (Pixel Member)")

db.add(models.AgencyMembership(user_id=pixel_admin.id, agency_id=pixel.id, role=models.AgencyRole.agency_admin))
db.add(models.AgencyMembership(user_id=pixel_member.id, agency_id=pixel.id, role=models.AgencyRole.agency_member))
seed_default_templates(db, agency_id=pixel.id, created_by_user_id=pixel_admin.id)

pixel_client = models.Client(agency_id=pixel.id, name="Acme Retail")
db.add(pixel_client)
db.flush()

# This is the shared-email person: client contact at Pixel & Co...
shared_user = make_user("jordan@sharedcontact.dev", "Jordan (Shared Contact)")
db.add(models.ClientMembership(user_id=shared_user.id, client_id=pixel_client.id, agency_id=pixel.id))

pixel_project = models.Project(agency_id=pixel.id, client_id=pixel_client.id, name="Acme Website Redesign",
                                description="Full redesign of the marketing site")
db.add(pixel_project)
db.flush()

db.add(models.ProjectAssignment(agency_id=pixel.id, project_id=pixel_project.id, user_id=pixel_member.id))

t1 = models.Task(agency_id=pixel.id, project_id=pixel_project.id, title="Homepage hero design",
                  status=models.TaskStatus.in_progress, priority=models.TaskPriority.high,
                  visibility=models.Visibility.client_visible, assignee_user_id=pixel_member.id,
                  due_date=date.today() + timedelta(days=5))
t2 = models.Task(agency_id=pixel.id, project_id=pixel_project.id, title="Fix client's broken DNS (internal note)",
                  status=models.TaskStatus.todo, priority=models.TaskPriority.medium,
                  visibility=models.Visibility.internal, assignee_user_id=pixel_member.id)
t3 = models.Task(agency_id=pixel.id, project_id=pixel_project.id, title="Pricing page copy",
                  status=models.TaskStatus.done, priority=models.TaskPriority.low,
                  visibility=models.Visibility.client_visible)
db.add_all([t1, t2, t3])
db.flush()

db.add(models.Comment(agency_id=pixel.id, task_id=t1.id, author_user_id=pixel_member.id,
                       body="First draft attached below, let us know what you think!",
                       visibility=models.Visibility.client_visible))
db.add(models.Comment(agency_id=pixel.id, task_id=t1.id, author_user_id=pixel_admin.id,
                       body="Internal: client's brand guidelines PDF is outdated, ping them before final review.",
                       visibility=models.Visibility.internal))

db.add(models.FileAttachment(agency_id=pixel.id, task_id=t1.id, uploaded_by_user_id=pixel_member.id,
                              filename="hero-draft-v1.png",
                              storage_path=seed_file(pixel.id, t1.id, "hero-draft-v1.png",
                                                      b"(placeholder image bytes for demo purposes)"),
                              visibility=models.Visibility.client_visible,
                              approval_status=models.FileApproval.pending))
db.add(models.FileAttachment(agency_id=pixel.id, task_id=t2.id, uploaded_by_user_id=pixel_admin.id,
                              filename="dns-notes-internal.txt",
                              storage_path=seed_file(pixel.id, t2.id, "dns-notes-internal.txt",
                                                      b"Internal notes: DNS records to fix before launch."),
                              visibility=models.Visibility.internal))

db.add(models.TimeEntry(agency_id=pixel.id, task_id=t1.id, user_id=pixel_member.id,
                         duration_minutes=180, note="Hero concepting", date=date.today() - timedelta(days=1)))
db.add(models.TimeEntry(agency_id=pixel.id, task_id=t3.id, user_id=pixel_member.id,
                         duration_minutes=90, note="Copy pass", date=date.today() - timedelta(days=2)))

# --- Agency 2: Northwind Digital --------------------------------------------
northwind = models.Agency(name="Northwind Digital", email_domain="northwind.dev")
db.add(northwind)
db.flush()

nw_admin = make_user("admin@northwind.dev", "Nina (Northwind Admin)")
nw_member = make_user("dev@northwind.dev", "Sam (Northwind Member)")

db.add(models.AgencyMembership(user_id=nw_admin.id, agency_id=northwind.id, role=models.AgencyRole.agency_admin))
db.add(models.AgencyMembership(user_id=nw_member.id, agency_id=northwind.id, role=models.AgencyRole.agency_member))
seed_default_templates(db, agency_id=northwind.id, created_by_user_id=nw_admin.id)

nw_client = models.Client(agency_id=northwind.id, name="Globex Corp")
db.add(nw_client)
db.flush()

# ...and ALSO a client contact at Northwind Digital, same email/person, DIFFERENT
# client + agency + membership row. Same login works for both; a scoped
# session token can only ever represent one of these at a time.
db.add(models.ClientMembership(user_id=shared_user.id, client_id=nw_client.id, agency_id=northwind.id))

nw_project = models.Project(agency_id=northwind.id, client_id=nw_client.id, name="Globex App Launch",
                             description="New mobile app launch campaign")
db.add(nw_project)
db.flush()

db.add(models.ProjectAssignment(agency_id=northwind.id, project_id=nw_project.id, user_id=nw_member.id))

t4 = models.Task(agency_id=northwind.id, project_id=nw_project.id, title="App store listing copy",
                  status=models.TaskStatus.in_review, priority=models.TaskPriority.high,
                  visibility=models.Visibility.client_visible, assignee_user_id=nw_member.id,
                  due_date=date.today() + timedelta(days=3))
t5 = models.Task(agency_id=northwind.id, project_id=nw_project.id, title="Internal: renegotiate contractor rate",
                  status=models.TaskStatus.todo, priority=models.TaskPriority.urgent,
                  visibility=models.Visibility.internal)
db.add_all([t4, t5])
db.flush()

db.add(models.Comment(agency_id=northwind.id, task_id=t4.id, author_user_id=nw_member.id,
                       body="Draft copy is ready for your review.", visibility=models.Visibility.client_visible))

db.add(models.TimeEntry(agency_id=northwind.id, task_id=t4.id, user_id=nw_member.id,
                         duration_minutes=120, note="Copywriting", date=date.today()))

# A pending invite left in place (an admin resends this same invite in the demo)
import uuid as _uuid
db.add(models.Invite(agency_id=pixel.id, email="new-designer@pixelco.dev", role=models.InviteRole.agency_member,
                      token=_uuid.uuid4().hex, invited_by_user_id=pixel_admin.id))

# A platform superadmin, purely for local testing of /platform endpoints -
# there's no API to grant this in a real deployment (see make_superadmin.py).
superadmin = make_user("operator@agencydesk.dev", "Platform Operator")
db.query(models.User).filter(models.User.id == superadmin.id).update({"is_superadmin": True})

db.commit()

print("Seeded successfully.")
print(f"""
================================================================
  PASSWORD FOR ALL SEEDED ACCOUNTS BELOW: {PASSWORD}
  (freshly generated this run - set SEED_PASSWORD to fix it)
================================================================

Login accounts:
  Pixel & Co     admin  -> admin@pixelco.dev
  Pixel & Co     member -> dev@pixelco.dev
  Northwind      admin  -> admin@northwind.dev
  Northwind      member -> dev@northwind.dev
  Shared contact (client_user in BOTH agencies) -> jordan@sharedcontact.dev
  Platform superadmin (POST /platform/session) -> operator@agencydesk.dev
""")
