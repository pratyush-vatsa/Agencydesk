import asyncio
from datetime import date, datetime, timezone, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import (
    auth, invites, clients, projects, tasks, comments, files, time_entries, dashboard, team,
    notifications, intake_forms, team_chat, signup, platform, billing, account,
)
from .database import SessionLocal
from . import models
from .notifications import notify_task_due_tomorrow

app = FastAPI(title="AgencyDesk API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(invites.router)
app.include_router(clients.router)
app.include_router(projects.router)
app.include_router(tasks.router)
app.include_router(comments.router)
app.include_router(files.router)
app.include_router(time_entries.router)
app.include_router(dashboard.router)
app.include_router(team.router)
app.include_router(notifications.router)
app.include_router(intake_forms.router)
app.include_router(team_chat.router)
app.include_router(signup.router)
app.include_router(platform.router)
app.include_router(billing.router)
app.include_router(account.router)


def _send_due_tomorrow_reminders():
    """
    'Task due tomorrow -> send reminder': runs on a schedule, not in
    response to any request. due_reminder_sent_at guards against sending
    the same reminder twice if the loop runs more than once before the due
    date passes.
    """
    db = SessionLocal()
    try:
        tomorrow = date.today() + timedelta(days=1)
        tasks_due = (
            db.query(models.Task)
            .filter(models.Task.due_date == tomorrow, models.Task.due_reminder_sent_at.is_(None),
                    models.Task.status != models.TaskStatus.done)
            .all()
        )
        for task in tasks_due:
            project = db.query(models.Project).get(task.project_id)
            notify_task_due_tomorrow(db, agency_id=task.agency_id, task=task, project=project)
            task.due_reminder_sent_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


async def _reminder_loop():
    while True:
        try:
            _send_due_tomorrow_reminders()
        except Exception:
            pass
        await asyncio.sleep(3600)  # hourly is plenty for a "due tomorrow" check


@app.on_event("startup")
async def start_reminder_loop():
    asyncio.create_task(_reminder_loop())


@app.get("/health")
def health():
    return {"status": "ok"}
