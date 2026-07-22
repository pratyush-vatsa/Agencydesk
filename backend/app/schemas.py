from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr


# ---- auth ----

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ContextOut(BaseModel):
    kind: str  # "agency" | "client"
    agency_id: str
    agency_name: str
    role: str
    client_id: Optional[str] = None
    client_name: Optional[str] = None


class LoginResponse(BaseModel):
    login_token: str
    contexts: List[ContextOut]


class SelectContextRequest(BaseModel):
    kind: str  # "agency" | "client"
    agency_id: str
    client_id: Optional[str] = None


class SessionResponse(BaseModel):
    access_token: str
    role: str
    agency_id: str
    agency_name: str
    client_id: Optional[str] = None


# ---- invites ----

class InviteCreate(BaseModel):
    email: EmailStr
    role: str  # agency_admin | agency_member | client_user
    client_id: Optional[str] = None


class InviteOut(BaseModel):
    id: str
    email: str
    role: str
    status: str
    client_id: Optional[str]
    token: str

    class Config:
        from_attributes = True


class AcceptInviteRequest(BaseModel):
    token: str
    name: str
    password: str


# ---- clients ----

class ClientCreate(BaseModel):
    name: str


class ClientOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


# ---- projects ----

class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None
    client_id: str


class ProjectOut(BaseModel):
    id: str
    name: str
    description: Optional[str]
    client_id: str

    class Config:
        from_attributes = True


class ProjectAssignmentCreate(BaseModel):
    user_id: str


# ---- tasks ----

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    priority: str = "medium"
    due_date: Optional[date] = None
    visibility: str = "internal"
    assignee_user_id: Optional[str] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    due_date: Optional[date] = None
    visibility: Optional[str] = None
    assignee_user_id: Optional[str] = None


class TaskOut(BaseModel):
    id: str
    project_id: str
    title: str
    description: Optional[str]
    status: str
    priority: str
    due_date: Optional[date]
    visibility: str
    assignee_user_id: Optional[str]

    class Config:
        from_attributes = True


# ---- comments ----

class CommentCreate(BaseModel):
    body: str
    visibility: str = "client_visible"  # agency staff may set "internal"


class CommentOut(BaseModel):
    id: str
    task_id: str
    author_user_id: str
    body: str
    visibility: str
    is_system: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ---- files ----

class FileCreate(BaseModel):
    filename: str
    storage_path: str
    visibility: str = "internal"


class FileApprovalUpdate(BaseModel):
    approval_status: str  # approved | needs_changes


class FileOut(BaseModel):
    id: str
    task_id: str
    filename: str
    storage_path: str
    visibility: str
    approval_status: Optional[str]
    uploaded_by_user_id: str

    class Config:
        from_attributes = True


# ---- time entries ----

class TimeEntryCreate(BaseModel):
    duration_minutes: int
    note: Optional[str] = None
    date: Optional[date] = None


class TimeEntryOut(BaseModel):
    id: str
    task_id: str
    user_id: str
    duration_minutes: int
    note: Optional[str]
    date: date

    class Config:
        from_attributes = True


# ---- dashboard ----

class ProjectDashboard(BaseModel):
    project_id: str
    task_counts_by_status: dict
    total_hours: float
