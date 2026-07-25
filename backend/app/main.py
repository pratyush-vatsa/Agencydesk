import asyncio
import os
from datetime import date, datetime, timezone, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import (
    auth, invites, clients, projects, tasks, comments, files, time_entries, dashboard, team,
    notifications, intake_forms, team_chat, signup, platform, billing, account,
    project_templates, timer, recurring_tasks, slack_integration, webhooks, api_keys,
    calendar_integration, standups, branding, direct_messages,
)
from .database import SessionLocal
from . import models
from .notifications import (
    notify_task_due_tomorrow, notify_standup_reminder, notify_task_created,
    notify_task_deadline_approaching, notify_project_deadline_approaching,
)
from .calendar_service import is_calendar_configured, create_calendar_event

app = FastAPI(title="AgencyDesk API")

# allow_origins=["*"] combined with allow_credentials=True is actually
# invalid per the CORS spec - browsers reject that exact combination for
# credentialed requests. Locally this defaults to "*" for zero-config dev;
# in production, set CORS_ALLOWED_ORIGINS to your real frontend URL(s)
# (comma-separated) in the environment.
_cors_env = os.environ.get("CORS_ALLOWED_ORIGINS", "*")
_cors_origins = [o.strip() for o in _cors_env.split(",")] if _cors_env != "*" else ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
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
app.include_router(project_templates.router)
app.include_router(timer.router)
app.include_router(recurring_tasks.router)
app.include_router(slack_integration.router)
app.include_router(webhooks.router)
app.include_router(api_keys.router)
app.include_router(calendar_integration.router)
app.include_router(standups.router)
app.include_router(branding.router)
app.include_router(direct_messages.router)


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


def _advance_recurring(template: "models.RecurringTaskTemplate"):
    """Move next_run_at forward exactly one period from itself (not from
    'now') so a template's cadence stays anchored to its original day/time
    even if the loop is occasionally late."""
    if template.frequency == "weekly":
        template.next_run_at = template.next_run_at + timedelta(days=7)
    else:
        # monthly: add a month by re-deriving year/month, keeping the same
        # day-of-month/time - simplest correct way without a dependency.
        year, month = template.next_run_at.year, template.next_run_at.month
        month += 1
        if month > 12:
            month = 1
            year += 1
        template.next_run_at = template.next_run_at.replace(year=year, month=month)


def _run_recurring_tasks():
    """'Every Monday, create a task for the weekly check-in': fires any
    template whose next_run_at has passed, creates the NEXT real Task and
    repoints current_task_id at it (the previous occurrence's Task is left
    exactly as it was - whatever status/history it has stays intact, it
    just stops being "the current one"), and advances next_run_at to the
    following occurrence."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        due = (
            db.query(models.RecurringTaskTemplate)
            .filter(models.RecurringTaskTemplate.is_active == True,  # noqa: E712
                    models.RecurringTaskTemplate.next_run_at <= now)
            .all()
        )
        for template in due:
            new_task = models.Task(
                agency_id=template.agency_id, project_id=template.project_id, title=template.title,
                description=template.description, priority=template.priority, visibility=template.visibility,
                assignee_user_id=template.assignee_user_id, recurring_template_id=template.id,
            )
            db.add(new_task)
            db.flush()
            template.current_task_id = new_task.id
            if template.assignee_user_id:
                project = db.query(models.Project).get(template.project_id)
                notify_task_created(db, agency_id=template.agency_id, task=new_task, project=project,
                                     actor_user_id=template.created_by_user_id)
            _advance_recurring(template)
        db.commit()
    finally:
        db.close()


async def _recurring_tasks_loop():
    while True:
        try:
            _run_recurring_tasks()
        except Exception:
            pass
        await asyncio.sleep(900)  # check every 15 min - fine granularity for a daily/weekly cadence


def _advance_standup(standup: "models.ProjectStandup"):
    if standup.frequency == "daily":
        standup.next_run_at = standup.next_run_at + timedelta(days=1)
    else:
        standup.next_run_at = standup.next_run_at + timedelta(days=7)


def _run_standups():
    """'The team on this project has a daily/weekly Meet about it': fires
    any standup whose next_run_at has passed. Notifies every project member
    plus the organizer; if the organizer has a real Google Calendar
    connected AND the server has real Google credentials configured, also
    creates a real Calendar event with a generated Meet link inviting every
    assigned member - otherwise everyone just gets the static meeting_link
    in their notification, which still works fine on its own."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        due = (
            db.query(models.ProjectStandup)
            .filter(models.ProjectStandup.is_active == True, models.ProjectStandup.next_run_at <= now)  # noqa: E712
            .all()
        )
        for standup in due:
            project = db.query(models.Project).get(standup.project_id)
            member_ids = {
                r[0] for r in db.query(models.ProjectAssignment.user_id)
                .filter(models.ProjectAssignment.project_id == standup.project_id).all()
            }
            member_ids.add(standup.organizer_user_id)

            calendar_event_created = False
            if is_calendar_configured():
                integration = (
                    db.query(models.CalendarIntegration)
                    .filter(models.CalendarIntegration.user_id == standup.organizer_user_id).first()
                )
                if integration and integration.access_token:
                    attendee_emails = [
                        u.email for u in db.query(models.User).filter(models.User.id.in_(member_ids)).all()
                    ]
                    start = now
                    end = now + timedelta(minutes=30)
                    event = create_calendar_event(
                        access_token=integration.access_token, calendar_id=integration.calendar_id or "primary",
                        summary=f"{project.name} standup", start_iso=start.isoformat(), end_iso=end.isoformat(),
                        attendee_emails=attendee_emails, with_meet_link=True,
                    )
                    calendar_event_created = event is not None

            for user_id in member_ids:
                notify_standup_reminder(db, agency_id=standup.agency_id, project=project, member_user_id=user_id,
                                         meeting_link=standup.meeting_link, calendar_event_created=calendar_event_created)
            _advance_standup(standup)
        db.commit()
    finally:
        db.close()


async def _standups_loop():
    while True:
        try:
            _run_standups()
        except Exception:
            pass
        await asyncio.sleep(60)  # standups are time-of-day specific, check every minute


def _run_deadline_reminders():
    """
    'Whoever is assigned is notified once a day for the last 3 days leading
    up to the deadline' - for both tasks and projects. Separate from the
    existing one-time 'due tomorrow' reminder (which only ever fires once,
    the day before): this fires once a day, every day, for 3 days,
    guarded by last_deadline_reminder_sent_at so a task/project already
    reminded today doesn't get reminded again if the loop runs more than
    once in the same day.
    """
    db = SessionLocal()
    try:
        today = date.today()
        now = datetime.now(timezone.utc)

        tasks_due_soon = (
            db.query(models.Task)
            .filter(models.Task.due_date.isnot(None), models.Task.status != models.TaskStatus.done)
            .all()
        )
        for task in tasks_due_soon:
            days_left = (task.due_date - today).days
            if days_left not in (1, 2, 3):
                continue
            already_sent_today = (
                task.last_deadline_reminder_sent_at
                and task.last_deadline_reminder_sent_at.date() == today
            )
            if already_sent_today:
                continue
            project = db.query(models.Project).get(task.project_id)
            notify_task_deadline_approaching(db, agency_id=task.agency_id, task=task, project=project,
                                              days_left=days_left)
            task.last_deadline_reminder_sent_at = now

        projects_due_soon = db.query(models.Project).filter(models.Project.due_date.isnot(None)).all()
        for project in projects_due_soon:
            days_left = (project.due_date - today).days
            if days_left not in (1, 2, 3):
                continue
            already_sent_today = (
                project.last_deadline_reminder_sent_at
                and project.last_deadline_reminder_sent_at.date() == today
            )
            if already_sent_today:
                continue
            notify_project_deadline_approaching(db, agency_id=project.agency_id, project=project,
                                                 days_left=days_left)
            project.last_deadline_reminder_sent_at = now

        db.commit()
    finally:
        db.close()


async def _deadline_reminders_loop():
    while True:
        try:
            _run_deadline_reminders()
        except Exception:
            pass
        await asyncio.sleep(3600)  # hourly is plenty - the daily-guard means only the first run each day matters


@app.on_event("startup")
async def start_reminder_loop():
    asyncio.create_task(_reminder_loop())
    asyncio.create_task(_recurring_tasks_loop())
    asyncio.create_task(_standups_loop())
    asyncio.create_task(_deadline_reminders_loop())


@app.get("/health")
def health():
    return {"status": "ok"}
