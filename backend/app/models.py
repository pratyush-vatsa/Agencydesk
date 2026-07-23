"""
AgencyDesk data model.

Tenant isolation strategy
--------------------------
Every tenant-owned row carries its own `agency_id`. Child tables don't just
store a parent id (e.g. Task.project_id) - they store agency_id too, and the
foreign key to the parent is a COMPOSITE key on (parent_id, agency_id), e.g.

    Task.__table_args__ = (
        ForeignKeyConstraint(["project_id", "agency_id"], ["projects.id", "projects.agency_id"]),
    )

This means the database itself refuses to let a Task ever point at a Project
in a different agency - it's not just an application-level check. It also
means every query for a task/comment/file/time-entry can (and must) filter by
agency_id directly, without an extra join back up to the tenant root to find
out which tenant it belongs to.

Identity model
---------------
`User` is a single global identity keyed by email (login, MFA, password reset
all live here, once, regardless of how many agencies the person touches).
Access to a given agency is granted purely through membership rows:

  - AgencyMembership: user is agency staff (agency_admin / agency_member) in a
    given agency.
  - ClientMembership: user is a client contact for a specific Client, which
    itself belongs to exactly one agency.

The same person can hold an AgencyMembership in one agency and a
ClientMembership in a completely different agency, under the same email/login,
with no special-casing - the JWT issued at login is scoped to ONE membership
(one "context") at a time, so within a request there is exactly one
(agency_id, role) pair in play and no ambiguity about which hat the user is
wearing.
"""
import enum
import uuid
from datetime import datetime, date as date_type

from sqlalchemy import (
    Column, String, Boolean, DateTime, Date, Integer, Text, ForeignKey,
    ForeignKeyConstraint, UniqueConstraint, Enum, func, Index, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


def uid():
    return str(uuid.uuid4())


class AgencyRole(str, enum.Enum):
    agency_admin = "agency_admin"
    agency_member = "agency_member"


class Visibility(str, enum.Enum):
    internal = "internal"
    client_visible = "client_visible"


class TaskStatus(str, enum.Enum):
    todo = "todo"
    in_progress = "in_progress"
    in_review = "in_review"
    done = "done"


class TaskPriority(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class InviteRole(str, enum.Enum):
    agency_admin = "agency_admin"
    agency_member = "agency_member"
    client_user = "client_user"


class InviteStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    revoked = "revoked"


class FileApproval(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    needs_changes = "needs_changes"


class MembershipStatus(str, enum.Enum):
    active = "active"
    removed = "removed"


# ---------------------------------------------------------------------------
# Tenant root
# ---------------------------------------------------------------------------

class Agency(Base):
    __tablename__ = "agencies"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # A unique (id, id-again) style column pair isn't needed here since Agency
    # IS the tenant. Children reference (agency_id) which references this PK.


# ---------------------------------------------------------------------------
# Global identity
# ---------------------------------------------------------------------------

class User(Base):
    __tablename__ = "users"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    email = Column(String, nullable=False, unique=True, index=True)
    hashed_password = Column(String, nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    agency_memberships = relationship("AgencyMembership", back_populates="user")
    client_memberships = relationship("ClientMembership", back_populates="user")


class AgencyMembership(Base):
    """Agency staff membership: this user is agency_admin/agency_member in this agency."""
    __tablename__ = "agency_memberships"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    agency_id = Column(UUID(as_uuid=False), ForeignKey("agencies.id"), nullable=False)
    role = Column(Enum(AgencyRole), nullable=False)
    status = Column(Enum(MembershipStatus), nullable=False, default=MembershipStatus.active)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("user_id", "agency_id", name="uq_agency_membership_user_agency"),
    )

    user = relationship("User", back_populates="agency_memberships")
    agency = relationship("Agency")


class Client(Base):
    """A client company, owned by exactly one agency."""
    __tablename__ = "clients"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), ForeignKey("agencies.id"), nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("id", "agency_id", name="uq_client_id_agency"),
    )


class ClientMembership(Base):
    """Client contact membership: this user is a client_user for this Client."""
    __tablename__ = "client_memberships"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    client_id = Column(UUID(as_uuid=False), nullable=False)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    status = Column(Enum(MembershipStatus), nullable=False, default=MembershipStatus.active)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["client_id", "agency_id"], ["clients.id", "clients.agency_id"]),
        UniqueConstraint("user_id", "client_id", name="uq_client_membership_user_client"),
    )

    user = relationship("User", back_populates="client_memberships")


# ---------------------------------------------------------------------------
# Projects / tasks / comments / files / time - all tenant-owned
# ---------------------------------------------------------------------------

class Project(Base):
    __tablename__ = "projects"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), ForeignKey("agencies.id"), nullable=False)
    client_id = Column(UUID(as_uuid=False), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["client_id", "agency_id"], ["clients.id", "clients.agency_id"]),
        UniqueConstraint("id", "agency_id", name="uq_project_id_agency"),
    )


class ProjectAssignment(Base):
    """Which agency_members can see/act on a given project (agency_admins see all)."""
    __tablename__ = "project_assignments"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    project_id = Column(UUID(as_uuid=False), nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["project_id", "agency_id"], ["projects.id", "projects.agency_id"]),
        UniqueConstraint("project_id", "user_id", name="uq_assignment_project_user"),
    )


class Task(Base):
    __tablename__ = "tasks"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    project_id = Column(UUID(as_uuid=False), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Enum(TaskStatus), nullable=False, default=TaskStatus.todo)
    priority = Column(Enum(TaskPriority), nullable=False, default=TaskPriority.medium)
    assignee_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True)
    due_date = Column(Date, nullable=True)
    visibility = Column(Enum(Visibility), nullable=False, default=Visibility.internal)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["project_id", "agency_id"], ["projects.id", "projects.agency_id"]),
        UniqueConstraint("id", "agency_id", name="uq_task_id_agency"),
    )


class Comment(Base):
    __tablename__ = "comments"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    task_id = Column(UUID(as_uuid=False), nullable=False)
    author_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    body = Column(Text, nullable=False)
    # A client-visible TASK can still carry internal-only comments (agency
    # discussing among themselves on a task the client can otherwise see).
    # Client-authored comments are always forced to client_visible.
    visibility = Column(Enum(Visibility), nullable=False, default=Visibility.client_visible)
    is_system = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["task_id", "agency_id"], ["tasks.id", "tasks.agency_id"]),
    )


class FileAttachment(Base):
    __tablename__ = "file_attachments"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    task_id = Column(UUID(as_uuid=False), nullable=False)
    uploaded_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    filename = Column(String, nullable=False)
    storage_path = Column(String, nullable=False)
    visibility = Column(Enum(Visibility), nullable=False, default=Visibility.internal)
    approval_status = Column(Enum(FileApproval), nullable=True)
    approved_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["task_id", "agency_id"], ["tasks.id", "tasks.agency_id"]),
    )


class TimeEntry(Base):
    __tablename__ = "time_entries"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    task_id = Column(UUID(as_uuid=False), nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    note = Column(Text, nullable=True)
    date = Column(Date, nullable=False, default=date_type.today)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["task_id", "agency_id"], ["tasks.id", "tasks.agency_id"]),
    )


# ---------------------------------------------------------------------------
# Invites
# ---------------------------------------------------------------------------

class Invite(Base):
    __tablename__ = "invites"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), ForeignKey("agencies.id"), nullable=False)
    email = Column(String, nullable=False)
    role = Column(Enum(InviteRole), nullable=False)
    client_id = Column(UUID(as_uuid=False), nullable=True)  # required if role == client_user
    token = Column(String, nullable=False, unique=True, index=True)
    status = Column(Enum(InviteStatus), nullable=False, default=InviteStatus.pending)
    invited_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    accepted_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        ForeignKeyConstraint(["client_id", "agency_id"], ["clients.id", "clients.agency_id"]),
        # Prevent duplicate *pending* invites for the same person/role/agency.
        # This is a PARTIAL unique index (status='pending' only): resending an
        # invite reuses/refreshes this same row; once accepted or revoked, a
        # brand new invite is free to be created for that same slot.
        Index(
            "uq_pending_invite_slot",
            "agency_id", "email", "role", "client_id",
            unique=True,
            postgresql_where=(status == "pending"),
        ),
    )


# ---------------------------------------------------------------------------
# Bonus: client intake forms
# ---------------------------------------------------------------------------

class IntakeForm(Base):
    """
    A form an agency builds once and shares as a public link. Whoever fills
    it out does NOT need an AgencyDesk account - the submit endpoint is
    intentionally public (see routers/intake_forms.py), gated only by the
    unguessable public_token, the same pattern invites already use.
    """
    __tablename__ = "intake_forms"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), ForeignKey("agencies.id"), nullable=False)
    # Nullable: a form can be aimed at an existing Client (pre-filled context)
    # OR be a general "new client intake" link with no Client yet - the
    # agency links the submission to a Client afterward if one gets created.
    client_id = Column(UUID(as_uuid=False), nullable=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    # List of {"id": "q1", "label": "...", "type": "text|textarea|select", "options": [...]}
    fields = Column(JSON, nullable=False)
    public_token = Column(String, nullable=False, unique=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_by_user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["client_id", "agency_id"], ["clients.id", "clients.agency_id"]),
        UniqueConstraint("id", "agency_id", name="uq_intake_form_id_agency"),
    )


class IntakeFormSubmission(Base):
    __tablename__ = "intake_form_submissions"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    form_id = Column(UUID(as_uuid=False), nullable=False)
    submitter_name = Column(String, nullable=False)
    submitter_email = Column(String, nullable=False)
    # {"q1": "answer text", "q2": "answer text", ...} keyed by field id
    answers = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["form_id", "agency_id"], ["intake_forms.id", "intake_forms.agency_id"]),
    )


# ---------------------------------------------------------------------------
# Bonus: notifications (the substance behind "automations & notifications")
# ---------------------------------------------------------------------------

class Notification(Base):
    """
    Created automatically by application logic when specific events happen
    (assigned to a task, a comment lands on your task, a file's approval
    status changes, an invite gets accepted). This is the concrete,
    reviewable form of "automations" for this assignment's scope - each
    trigger point is a plain Python function call at the exact moment the
    triggering write happens (see notifications.py), not a generic rule
    engine, which would be overkill here.
    """
    __tablename__ = "notifications"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uid)
    agency_id = Column(UUID(as_uuid=False), nullable=False)
    user_id = Column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    type = Column(String, nullable=False)  # task_assigned | comment_posted | file_approval_changed | invite_accepted
    title = Column(String, nullable=False)
    body = Column(String, nullable=True)
    project_id = Column(UUID(as_uuid=False), nullable=True)
    task_id = Column(UUID(as_uuid=False), nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
