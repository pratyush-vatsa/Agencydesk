"""Richer workflow features: dependencies/subtasks, project templates, real
timer, time entry approval, recurring tasks, Slack/webhooks/API keys."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_project, make_task, db,
)
from app import models


def test_creating_a_task_with_a_parent_makes_it_a_subtask():
    agency = make_agency("Agency")
    admin = make_user("admin@subtasktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    parent = make_task(agency, project, title="Parent task")

    token = login_and_select("admin@subtasktest.dev", agency)
    r = client.post(f"/projects/{project}/tasks", json={"title": "Subtask one", "parent_task_id": parent},
                     headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["parent_task_id"] == parent

    r = client.get(f"/tasks/{parent}/subtasks", headers=auth_headers(token))
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Subtask one"]


def test_subtask_must_be_in_same_project():
    agency = make_agency("Agency")
    admin = make_user("admin@subtasktest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project_a = make_project(agency, client_co, name="A")
    project_b = make_project(agency, client_co, name="B")
    parent = make_task(agency, project_a, title="Parent in A")

    token = login_and_select("admin@subtasktest2.dev", agency)
    r = client.post(f"/projects/{project_b}/tasks", json={"title": "Bad subtask", "parent_task_id": parent},
                     headers=auth_headers(token))
    assert r.status_code == 400


def test_task_dependency_created_and_listed():
    agency = make_agency("Agency")
    admin = make_user("admin@deptest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    design = make_task(agency, project, title="Design")
    build = make_task(agency, project, title="Build")

    token = login_and_select("admin@deptest.dev", agency)
    r = client.post(f"/tasks/{build}/dependencies", json={"depends_on_task_id": design}, headers=auth_headers(token))
    assert r.status_code == 200

    r = client.get(f"/tasks/{build}/dependencies", headers=auth_headers(token))
    assert [d["title"] for d in r.json()["blocked_by"]] == ["Design"]

    r = client.get(f"/tasks/{design}/dependencies", headers=auth_headers(token))
    assert [d["title"] for d in r.json()["blocking"]] == ["Build"]


def test_task_dependency_rejects_direct_cycle():
    agency = make_agency("Agency")
    admin = make_user("admin@deptest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    a = make_task(agency, project, title="A")
    b = make_task(agency, project, title="B")

    token = login_and_select("admin@deptest2.dev", agency)
    client.post(f"/tasks/{b}/dependencies", json={"depends_on_task_id": a}, headers=auth_headers(token))
    r = client.post(f"/tasks/{a}/dependencies", json={"depends_on_task_id": b}, headers=auth_headers(token))
    assert r.status_code == 400
    assert "circular" in r.json()["detail"].lower()


def test_task_dependency_rejects_longer_cycle():
    agency = make_agency("Agency")
    admin = make_user("admin@deptest3.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    a = make_task(agency, project, title="A")
    b = make_task(agency, project, title="B")
    c = make_task(agency, project, title="C")

    token = login_and_select("admin@deptest3.dev", agency)
    client.post(f"/tasks/{b}/dependencies", json={"depends_on_task_id": a}, headers=auth_headers(token))
    client.post(f"/tasks/{c}/dependencies", json={"depends_on_task_id": b}, headers=auth_headers(token))
    r = client.post(f"/tasks/{a}/dependencies", json={"depends_on_task_id": c}, headers=auth_headers(token))
    assert r.status_code == 400


def test_task_dependency_rejects_cross_project():
    agency = make_agency("Agency")
    admin = make_user("admin@deptest4.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project_a = make_project(agency, client_co, name="A")
    project_b = make_project(agency, client_co, name="B")
    a = make_task(agency, project_a, title="A task")
    b = make_task(agency, project_b, title="B task")

    token = login_and_select("admin@deptest4.dev", agency)
    r = client.post(f"/tasks/{a}/dependencies", json={"depends_on_task_id": b}, headers=auth_headers(token))
    assert r.status_code == 400


def test_create_and_instantiate_project_template():
    agency = make_agency("Agency")
    admin = make_user("admin@templatetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    token = login_and_select("admin@templatetest.dev", agency)

    r = client.post("/project-templates", json={
        "name": "Website Redesign", "description": "Standard site redesign",
        "tasks": [
            {"title": "Kickoff call", "visibility": "client_visible", "relative_due_days": 1},
            {"title": "Wireframes", "visibility": "internal", "relative_due_days": 7},
            {"title": "Design review", "visibility": "client_visible", "relative_due_days": 14},
        ],
    }, headers=auth_headers(token))
    assert r.status_code == 200
    template_id = r.json()["id"]

    r = client.get("/project-templates", headers=auth_headers(token))
    assert any(t["id"] == template_id and t["task_count"] == 3 for t in r.json())

    r = client.post(f"/project-templates/{template_id}/instantiate",
                     json={"client_id": client_co, "name": "Acme Redesign"}, headers=auth_headers(token))
    assert r.status_code == 200
    project_id = r.json()["id"]

    r = client.get(f"/projects/{project_id}/tasks", headers=auth_headers(token))
    titles = {t["title"] for t in r.json()}
    assert titles == {"Kickoff call", "Wireframes", "Design review"}
    client_visible = [t for t in r.json() if t["visibility"] == "client_visible"]
    assert len(client_visible) == 2


def test_timer_start_stop_creates_time_entry():
    agency = make_agency("Agency")
    admin = make_user("admin@timertest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Timed task", assignee_user_id=admin)
    token = login_and_select("admin@timertest.dev", agency)

    r = client.get("/timer/active", headers=auth_headers(token))
    assert r.json() is None

    r = client.post(f"/tasks/{task}/timer/start", headers=auth_headers(token))
    assert r.status_code == 200
    timer_id = r.json()["id"]

    r = client.get("/timer/active", headers=auth_headers(token))
    assert r.json()["id"] == timer_id

    r = client.post(f"/timer/{timer_id}/stop", headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["duration_minutes"] >= 1

    r = client.get("/timer/active", headers=auth_headers(token))
    assert r.json() is None

    r = client.get(f"/tasks/{task}/time-entries", headers=auth_headers(token))
    assert any(e["started_from_timer"] for e in r.json())


def test_starting_a_new_timer_auto_stops_the_previous_one():
    agency = make_agency("Agency")
    admin = make_user("admin@timertest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task_a = make_task(agency, project, title="Task A")
    task_b = make_task(agency, project, title="Task B")
    token = login_and_select("admin@timertest2.dev", agency)

    client.post(f"/tasks/{task_a}/timer/start", headers=auth_headers(token))
    r = client.post(f"/tasks/{task_b}/timer/start", headers=auth_headers(token))
    assert r.status_code == 200

    r = client.get(f"/tasks/{task_a}/time-entries", headers=auth_headers(token))
    assert len(r.json()) == 1

    r = client.get("/timer/active", headers=auth_headers(token))
    assert r.json()["task_id"] == task_b


def test_time_entry_approval_workflow():
    agency = make_agency("Agency")
    admin = make_user("admin@approvaltest.dev")
    member = make_user("member@approvaltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Billable task", assignee_user_id=member)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    member_token = login_and_select("member@approvaltest.dev", agency)
    r = client.post(f"/tasks/{task}/time-entries", json={"duration_minutes": 90}, headers=auth_headers(member_token))
    entry_id = r.json()["id"]
    assert r.json()["approval_status"] == "pending"

    r = client.patch(f"/time-entries/{entry_id}/approve", headers=auth_headers(member_token))
    assert r.status_code == 403

    admin_token = login_and_select("admin@approvaltest.dev", agency)
    r = client.patch(f"/time-entries/{entry_id}/approve", headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()["approval_status"] == "approved"
    assert r.json()["approved_by_user_id"] is not None

    r = client.get("/notifications", headers=auth_headers(member_token))
    assert any(n["type"] == "time_entry_reviewed" for n in r.json())


def test_create_recurring_task_computes_next_run_at():
    agency = make_agency("Agency")
    admin = make_user("admin@recurtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@recurtest.dev", agency)

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly check-in", "frequency": "weekly", "day_of_week": 0,
    }, headers=auth_headers(token))
    assert r.status_code == 200
    assert "next_run_at" in r.json()

    r = client.get("/recurring-tasks", headers=auth_headers(token))
    assert any(t["title"] == "Weekly check-in" for t in r.json())


def test_recurring_task_requires_day_of_week_when_weekly():
    agency = make_agency("Agency")
    admin = make_user("admin@recurtest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@recurtest2.dev", agency)

    r = client.post("/recurring-tasks", json={"project_id": project, "title": "Bad", "frequency": "weekly"},
                     headers=auth_headers(token))
    assert r.status_code == 400


def test_slack_status_when_not_connected():
    agency = make_agency("Agency")
    admin = make_user("admin@slacktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@slacktest.dev", agency)

    r = client.get("/integrations/slack", headers=auth_headers(token))
    assert r.json() == {"connected": False}


def test_slack_test_send_fails_gracefully_with_a_fake_webhook_url():
    agency = make_agency("Agency")
    admin = make_user("admin@slacktest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@slacktest2.dev", agency)

    client.put("/integrations/slack", json={"webhook_url": "https://hooks.slack.example.invalid/x"},
               headers=auth_headers(token))
    r = client.get("/integrations/slack", headers=auth_headers(token))
    assert r.json()["connected"] is True

    r = client.post("/integrations/slack/test", headers=auth_headers(token))
    assert r.status_code == 400


def test_webhook_subscription_created_with_secret_shown_once():
    agency = make_agency("Agency")
    admin = make_user("admin@webhooktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@webhooktest.dev", agency)

    r = client.get("/webhooks/event-types", headers=auth_headers(token))
    assert "task.created" in r.json()

    r = client.post("/webhooks", json={"url": "https://hooks.zapier.com/x", "event_types": ["task.created"]},
                     headers=auth_headers(token))
    assert r.status_code == 200
    assert "secret" in r.json()

    r = client.get("/webhooks", headers=auth_headers(token))
    assert len(r.json()) == 1
    assert "secret" not in r.json()[0]


def test_webhook_rejects_unknown_event_type():
    agency = make_agency("Agency")
    admin = make_user("admin@webhooktest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@webhooktest2.dev", agency)

    r = client.post("/webhooks", json={"url": "https://example.com/hook", "event_types": ["not.a.real.event"]},
                     headers=auth_headers(token))
    assert r.status_code == 400


def test_api_key_created_and_authenticates_like_a_normal_session():
    agency = make_agency("Agency")
    admin = make_user("admin@apikeytest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@apikeytest.dev", agency)

    r = client.post("/api-keys", json={"name": "Zapier integration"}, headers=auth_headers(token))
    assert r.status_code == 200
    raw_key = r.json()["api_key"]
    assert raw_key.startswith("ad_live_")

    r = client.get("/clients", headers=auth_headers(raw_key))
    assert r.status_code == 200

    r = client.get("/api-keys", headers=auth_headers(token))
    assert r.json()[0]["key_prefix"] == raw_key[:14]
    assert "key_hash" not in r.json()[0]


def test_revoked_api_key_stops_working():
    agency = make_agency("Agency")
    admin = make_user("admin@apikeytest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@apikeytest2.dev", agency)

    r = client.post("/api-keys", json={"name": "To be revoked"}, headers=auth_headers(token))
    key_id = r.json()["id"]
    raw_key = r.json()["api_key"]

    client.delete(f"/api-keys/{key_id}", headers=auth_headers(token))

    r = client.get("/clients", headers=auth_headers(raw_key))
    assert r.status_code == 401


def test_calendar_not_configured_by_default():
    agency = make_agency("Agency")
    admin = make_user("admin@caltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@caltest.dev", agency)

    r = client.get("/integrations/calendar/status", headers=auth_headers(token))
    assert r.json() == {"configured_on_server": False, "connected": False, "provider": None}

    r = client.get("/integrations/calendar/connect", headers=auth_headers(token))
    assert r.status_code == 501


def test_create_standup_computes_next_run_at():
    agency = make_agency("Agency")
    admin = make_user("admin@standuptest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@standuptest.dev", agency)

    r = client.post(f"/projects/{project}/standups", json={
        "frequency": "daily", "time_of_day": "09:00", "meeting_link": "https://meet.google.com/abc-defg-hij",
    }, headers=auth_headers(token))
    assert r.status_code == 200
    assert "next_run_at" in r.json()

    r = client.get(f"/projects/{project}/standups", headers=auth_headers(token))
    assert len(r.json()) == 1
    assert r.json()[0]["meeting_link"] == "https://meet.google.com/abc-defg-hij"


def test_weekly_standup_requires_day_of_week():
    agency = make_agency("Agency")
    admin = make_user("admin@standuptest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@standuptest2.dev", agency)

    r = client.post(f"/projects/{project}/standups", json={"frequency": "weekly", "time_of_day": "09:00"},
                     headers=auth_headers(token))
    assert r.status_code == 400
