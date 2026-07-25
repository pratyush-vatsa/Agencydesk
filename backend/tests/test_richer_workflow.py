"""Richer workflow features: dependencies/subtasks, project templates, real
timer, time entry approval, recurring tasks, Slack/webhooks/API keys."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_project, make_task,
    make_client_membership, db,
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


def test_project_has_start_and_due_dates_visible_to_client():
    agency = make_agency("Agency")
    admin = make_user("admin@projdatetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    client_contact = make_user("client@projdatetest.dev")
    make_client_membership(client_contact, client_co, agency)
    token = login_and_select("admin@projdatetest.dev", agency)

    r = client.post("/projects", json={
        "name": "Dated Project", "client_id": client_co,
        "start_date": "2026-01-01", "due_date": "2026-03-01",
    }, headers=auth_headers(token))
    assert r.status_code == 200
    project_id = r.json()["id"]
    assert r.json()["start_date"] == "2026-01-01"
    assert r.json()["due_date"] == "2026-03-01"

    # The client sees the exact same dates - no internal/client split here.
    client_token = login_and_select("client@projdatetest.dev", agency, kind="client", client_id=client_co)
    r = client.get(f"/projects/{project_id}", headers=auth_headers(client_token))
    assert r.json()["start_date"] == "2026-01-01"
    assert r.json()["due_date"] == "2026-03-01"


def test_project_start_date_change_shifts_task_dates_and_notifies_client():
    agency = make_agency("Agency")
    admin = make_user("admin@cascadetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    client_contact = make_user("client@cascadetest.dev")
    make_client_membership(client_contact, client_co, agency)
    token = login_and_select("admin@cascadetest.dev", agency)

    r = client.post("/projects", json={
        "name": "Cascade Project", "client_id": client_co, "start_date": "2026-01-01",
    }, headers=auth_headers(token))
    project_id = r.json()["id"]

    r = client.post(f"/projects/{project_id}/tasks", json={
        "title": "Client visible task", "visibility": "client_visible",
        "start_date": "2026-01-05", "due_date": "2026-01-10",
    }, headers=auth_headers(token))
    task_id = r.json()["id"]

    client.post(f"/projects/{project_id}/tasks", json={
        "title": "Internal task", "visibility": "internal",
        "start_date": "2026-01-03", "due_date": "2026-01-08",
    }, headers=auth_headers(token))

    # Project slips 10 days.
    r = client.patch(f"/projects/{project_id}", json={"start_date": "2026-01-11"}, headers=auth_headers(token))
    assert r.status_code == 200

    r = client.get(f"/projects/{project_id}/tasks", headers=auth_headers(token))
    tasks_by_title = {t["title"]: t for t in r.json()}
    assert tasks_by_title["Client visible task"]["start_date"] == "2026-01-15"
    assert tasks_by_title["Client visible task"]["due_date"] == "2026-01-20"
    assert tasks_by_title["Internal task"]["start_date"] == "2026-01-13"
    assert tasks_by_title["Internal task"]["due_date"] == "2026-01-18"

    # The client only hears about the client-visible task's date change.
    client_token = login_and_select("client@cascadetest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    due_date_notifs = [n for n in notifs if n["type"] == "task_due_date_changed"]
    assert len(due_date_notifs) == 1
    assert "Client visible task" in due_date_notifs[0]["title"]


def test_delete_project_cascades_everything_and_notifies_unassigned_members():
    agency = make_agency("Agency")
    admin = make_user("admin@projdeltest.dev")
    member = make_user("member@projdeltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@projdeltest.dev", agency)

    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    task = make_task(agency, project, title="Doomed task", assignee_user_id=member)
    client.post(f"/tasks/{task}/comments", json={"body": "a comment", "visibility": "internal"},
                headers=auth_headers(token))
    client.post(f"/tasks/{task}/time-entries", json={"duration_minutes": 30}, headers=auth_headers(token))

    r = client.delete(f"/projects/{project}", headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["unassigned_count"] == 1

    d = db()
    assert d.query(models.Project).get(project) is None
    assert d.query(models.Task).filter(models.Task.id == task).first() is None
    assert d.query(models.Comment).filter(models.Comment.task_id == task).count() == 0
    assert d.query(models.TimeEntry).filter(models.TimeEntry.task_id == task).count() == 0
    assert d.query(models.ProjectAssignment).filter(models.ProjectAssignment.project_id == project).count() == 0
    d.close()

    member_token = login_and_select("member@projdeltest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "project_deleted" for n in notifs)


def test_creating_a_project_notifies_the_client():
    agency = make_agency("Agency")
    admin = make_user("admin@newprojnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    contact = make_user("contact@newprojnotiftest.dev")
    make_client_membership(contact, client_co, agency)
    token = login_and_select("admin@newprojnotiftest.dev", agency)

    r = client.post("/projects", json={"name": "Brand New Project", "client_id": client_co},
                     headers=auth_headers(token))
    assert r.status_code == 200

    client_token = login_and_select("contact@newprojnotiftest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    assert any(n["type"] == "project_created" for n in notifs)


def test_deleting_a_project_notifies_the_client_too():
    agency = make_agency("Agency")
    admin = make_user("admin@projdelclienttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    contact = make_user("contact@projdelclienttest.dev")
    make_client_membership(contact, client_co, agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@projdelclienttest.dev", agency)

    client.delete(f"/projects/{project}", headers=auth_headers(token))

    client_token = login_and_select("contact@projdelclienttest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    assert any(n["type"] == "project_deleted" for n in notifs)


def test_unassigning_a_member_from_a_project_notifies_them():
    agency = make_agency("Agency")
    admin = make_user("admin@unassignnotiftest.dev")
    member = make_user("member@unassignnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@unassignnotiftest.dev", agency)

    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    r = client.delete(f"/projects/{project}/assignments/{member}", headers=auth_headers(token))
    assert r.status_code == 200

    member_token = login_and_select("member@unassignnotiftest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "unassigned_from_project" for n in notifs)


def test_changing_project_due_date_notifies_client_and_admin():
    agency = make_agency("Agency")
    admin = make_user("admin@duedatetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    client_contact = make_user("client@duedatetest.dev")
    make_client_membership(client_contact, client_co, agency)
    token = login_and_select("admin@duedatetest.dev", agency)

    r = client.post("/projects", json={"name": "Notify Project", "client_id": client_co, "due_date": "2026-03-01"},
                     headers=auth_headers(token))
    project_id = r.json()["id"]

    r = client.patch(f"/projects/{project_id}", json={"due_date": "2026-04-15"}, headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["due_date"] == "2026-04-15"

    client_token = login_and_select("client@duedatetest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    assert any(n["type"] == "project_due_date_changed" for n in notifs)


def test_task_has_start_date():
    agency = make_agency("Agency")
    admin = make_user("admin@taskstartdatetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@taskstartdatetest.dev", agency)

    r = client.post(f"/projects/{project}/tasks", json={
        "title": "Dated task", "start_date": "2026-02-01", "due_date": "2026-02-15",
    }, headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["start_date"] == "2026-02-01"
    assert r.json()["due_date"] == "2026-02-15"


def test_cannot_start_a_task_before_its_dependency_is_due():
    agency = make_agency("Agency")
    admin = make_user("admin@gatetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@gatetest.dev", agency)

    # Blocking task due far in the future.
    blocker = make_task(agency, project, title="Wireframes")
    d = db()
    from datetime import date, timedelta
    future_due = date.today() + timedelta(days=30)
    d.query(models.Task).filter(models.Task.id == blocker).update({"due_date": future_due})
    d.commit()
    d.close()

    dependent = make_task(agency, project, title="Frontend development")
    client.post(f"/tasks/{dependent}/dependencies", json={"depends_on_task_id": blocker}, headers=auth_headers(token))

    r = client.patch(f"/tasks/{dependent}", json={"status": "in_progress"}, headers=auth_headers(token))
    assert r.status_code == 400
    assert "depends on" in r.json()["detail"].lower()


def test_can_start_a_task_once_its_dependency_due_date_has_passed():
    agency = make_agency("Agency")
    admin = make_user("admin@gatetest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@gatetest2.dev", agency)

    blocker = make_task(agency, project, title="Wireframes")
    d = db()
    from datetime import date, timedelta
    past_due = date.today() - timedelta(days=1)
    d.query(models.Task).filter(models.Task.id == blocker).update({"due_date": past_due})
    d.commit()
    d.close()

    dependent = make_task(agency, project, title="Frontend development")
    client.post(f"/tasks/{dependent}/dependencies", json={"depends_on_task_id": blocker}, headers=auth_headers(token))

    r = client.patch(f"/tasks/{dependent}", json={"status": "in_progress"}, headers=auth_headers(token))
    assert r.status_code == 200


def test_task_with_no_due_date_on_blocker_imposes_no_gate():
    agency = make_agency("Agency")
    admin = make_user("admin@gatetest3.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@gatetest3.dev", agency)

    blocker = make_task(agency, project, title="No due date task")  # due_date is None
    dependent = make_task(agency, project, title="Dependent task")
    client.post(f"/tasks/{dependent}/dependencies", json={"depends_on_task_id": blocker}, headers=auth_headers(token))

    r = client.patch(f"/tasks/{dependent}", json={"status": "in_progress"}, headers=auth_headers(token))
    assert r.status_code == 200


def test_deleting_a_task_with_a_timer_session_on_it_succeeds_and_notifies_assignee():
    """The exact reported bug: TimerSession rows weren't being cleaned up
    before deleting a task, which would hit a foreign-key violation for
    any task that ever had a timer started on it - manifesting client-side
    as a failed delete that silently didn't happen (the task would
    reappear after a refresh)."""
    agency = make_agency("Agency")
    admin = make_user("admin@timerdeltest.dev")
    member = make_user("member@timerdeltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Timed then deleted", assignee_user_id=member)
    token = login_and_select("admin@timerdeltest.dev", agency)

    r = client.post(f"/tasks/{task}/timer/start", headers=auth_headers(token))
    timer_id = r.json()["id"]
    client.post(f"/timer/{timer_id}/stop", headers=auth_headers(token))

    r = client.delete(f"/tasks/{task}", headers=auth_headers(token))
    assert r.status_code == 200

    d = db()
    assert d.query(models.Task).filter(models.Task.id == task).first() is None
    assert d.query(models.TimerSession).filter(models.TimerSession.task_id == task).count() == 0
    d.close()

    member_token = login_and_select("member@timerdeltest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "task_deleted" for n in notifs)


def test_deleting_a_subtask():
    agency = make_agency("Agency")
    admin = make_user("admin@subtaskdeltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    parent = make_task(agency, project, title="Parent")
    r = client.post(f"/projects/{project}/tasks", json={"title": "Subtask", "parent_task_id": parent},
                     headers=auth_headers(login_and_select("admin@subtaskdeltest.dev", agency)))
    subtask_id = r.json()["id"]
    token = login_and_select("admin@subtaskdeltest.dev", agency)

    r = client.delete(f"/tasks/{subtask_id}", headers=auth_headers(token))
    assert r.status_code == 200

    r = client.get(f"/tasks/{parent}/subtasks", headers=auth_headers(token))
    assert r.json() == []


def test_cannot_delete_a_task_that_still_has_subtasks():
    agency = make_agency("Agency")
    admin = make_user("admin@subtaskdeltest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@subtaskdeltest2.dev", agency)
    parent = make_task(agency, project, title="Parent")
    client.post(f"/projects/{project}/tasks", json={"title": "Subtask", "parent_task_id": parent},
                headers=auth_headers(token))

    r = client.delete(f"/tasks/{parent}", headers=auth_headers(token))
    assert r.status_code == 409


def test_template_with_dependencies_recreates_them_on_instantiation():
    agency = make_agency("Agency")
    admin = make_user("admin@tmpldeptest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    token = login_and_select("admin@tmpldeptest.dev", agency)

    r = client.post("/project-templates", json={
        "name": "Chained Template",
        "tasks": [
            {"title": "Design", "relative_start_days": 0, "relative_due_days": 5, "depends_on_indices": []},
            {"title": "Build", "relative_start_days": 5, "relative_due_days": 10, "depends_on_indices": [0]},
        ],
    }, headers=auth_headers(token))
    template_id = r.json()["id"]

    r = client.get(f"/project-templates/{template_id}", headers=auth_headers(token))
    tasks_by_title = {t["title"]: t for t in r.json()["tasks"]}
    build_id = tasks_by_title["Build"]["id"]
    design_id = tasks_by_title["Design"]["id"]
    assert tasks_by_title["Build"]["depends_on_template_task_ids"] == [design_id]

    r = client.post(f"/project-templates/{template_id}/instantiate",
                     json={"client_id": client_co, "name": "Chained Project", "start_date": "2026-01-01"},
                     headers=auth_headers(token))
    project_id = r.json()["id"]
    assert r.json()["start_date"] == "2026-01-01"

    r = client.get(f"/projects/{project_id}/tasks", headers=auth_headers(token))
    real_tasks = {t["title"]: t for t in r.json()}
    assert real_tasks["Design"]["due_date"] == "2026-01-06"  # start + 5 days
    assert real_tasks["Build"]["start_date"] == "2026-01-06"  # start + 5 days
    assert real_tasks["Build"]["due_date"] == "2026-01-11"  # start + 10 days

    r = client.get(f"/tasks/{real_tasks['Build']['id']}/dependencies", headers=auth_headers(token))
    assert [d["title"] for d in r.json()["blocked_by"]] == ["Design"]


def test_deadline_reminders_fire_daily_for_last_three_days():
    from datetime import date, timedelta
    from app.main import _run_deadline_reminders

    agency = make_agency("Agency")
    admin = make_user("admin@deadlinetest.dev")
    member = make_user("member@deadlinetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    task = make_task(agency, project, title="Deadline task", assignee_user_id=member)
    d = db()
    two_days_out = date.today() + timedelta(days=2)
    d.query(models.Task).filter(models.Task.id == task).update({"due_date": two_days_out})
    d.query(models.Project).filter(models.Project.id == project).update({"due_date": two_days_out})
    d.commit()
    d.close()

    _run_deadline_reminders()

    member_token = login_and_select("member@deadlinetest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "task_deadline_approaching" for n in notifs)
    assert any(n["type"] == "project_deadline_approaching" for n in notifs)

    # Running it again the same day must NOT double-send.
    count_before = len(notifs)
    _run_deadline_reminders()
    notifs_after = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert len(notifs_after) == count_before


def test_deadline_reminder_does_not_fire_outside_the_three_day_window():
    from datetime import date, timedelta
    from app.main import _run_deadline_reminders

    agency = make_agency("Agency")
    admin = make_user("admin@deadlinetest2.dev")
    member = make_user("member@deadlinetest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Far off task", assignee_user_id=member)
    d = db()
    far_out = date.today() + timedelta(days=10)
    d.query(models.Task).filter(models.Task.id == task).update({"due_date": far_out})
    d.commit()
    d.close()

    _run_deadline_reminders()

    member_token = login_and_select("member@deadlinetest2.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert not any(n["type"] == "task_deadline_approaching" for n in notifs)


def test_dependency_graph_returns_all_project_tasks_and_edges():
    agency = make_agency("Agency")
    admin = make_user("admin@graphtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    design = make_task(agency, project, title="Design")
    build = make_task(agency, project, title="Build")
    unrelated = make_task(agency, project, title="Unrelated")
    token = login_and_select("admin@graphtest.dev", agency)
    client.post(f"/tasks/{build}/dependencies", json={"depends_on_task_id": design}, headers=auth_headers(token))

    r = client.get(f"/projects/{project}/dependency-graph", headers=auth_headers(token))
    assert r.status_code == 200
    body = r.json()
    assert {t["title"] for t in body["tasks"]} == {"Design", "Build", "Unrelated"}
    assert body["edges"] == [{"task_id": build, "depends_on_task_id": design}]


def test_dependency_graph_blocked_for_unassigned_member():
    agency = make_agency("Agency")
    admin = make_user("admin@graphtest2.dev")
    member = make_user("member@graphtest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)

    member_token = login_and_select("member@graphtest2.dev", agency)
    r = client.get(f"/projects/{project}/dependency-graph", headers=auth_headers(member_token))
    assert r.status_code == 403


def test_task_start_date_change_notifies_assignee():
    agency = make_agency("Agency")
    admin = make_user("admin@startdatenotiftest.dev")
    member = make_user("member@startdatenotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Task", assignee_user_id=member)
    token = login_and_select("admin@startdatenotiftest.dev", agency)

    r = client.patch(f"/tasks/{task}", json={"start_date": "2026-05-01"}, headers=auth_headers(token))
    assert r.status_code == 200

    member_token = login_and_select("member@startdatenotiftest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "task_start_date_changed" for n in notifs)


def test_task_visibility_change_notifies_assignee_and_client_when_now_visible():
    agency = make_agency("Agency")
    admin = make_user("admin@visnotiftest.dev")
    member = make_user("member@visnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    client_contact = make_user("client@visnotiftest.dev")
    make_client_membership(client_contact, client_co, agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Task", visibility="internal", assignee_user_id=member)
    token = login_and_select("admin@visnotiftest.dev", agency)

    r = client.patch(f"/tasks/{task}", json={"visibility": "client_visible"}, headers=auth_headers(token))
    assert r.status_code == 200

    member_token = login_and_select("member@visnotiftest.dev", agency)
    assert any(n["type"] == "task_visibility_changed"
               for n in client.get("/notifications", headers=auth_headers(member_token)).json())

    client_token = login_and_select("client@visnotiftest.dev", agency, kind="client", client_id=client_co)
    assert any(n["type"] == "task_visibility_changed"
               for n in client.get("/notifications", headers=auth_headers(client_token)).json())


def test_adding_and_removing_a_dependency_notifies_assignee():
    agency = make_agency("Agency")
    admin = make_user("admin@depnotiftest.dev")
    member = make_user("member@depnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    blocker = make_task(agency, project, title="Design")
    dependent = make_task(agency, project, title="Build", assignee_user_id=member)
    token = login_and_select("admin@depnotiftest.dev", agency)

    r = client.post(f"/tasks/{dependent}/dependencies", json={"depends_on_task_id": blocker},
                     headers=auth_headers(token))
    dependency_id = r.json()["id"]

    member_token = login_and_select("member@depnotiftest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "dependency_added" for n in notifs)

    client.delete(f"/tasks/{dependent}/dependencies/{dependency_id}", headers=auth_headers(token))
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "dependency_removed" for n in notifs)


def test_member_starting_their_own_timer_notifies_admin():
    """The actual reported gap: the existing behavior only ever notified
    the ASSIGNEE when someone else started a timer, but never told the
    ADMIN in the far more common case of a member starting a timer on
    their OWN task - the direction actually asked for."""
    agency = make_agency("Agency")
    admin = make_user("admin@membertimernotiftest.dev")
    member = make_user("member@membertimernotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Task", assignee_user_id=member)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    member_token = login_and_select("member@membertimernotiftest.dev", agency)

    r = client.post(f"/tasks/{task}/timer/start", headers=auth_headers(member_token))
    assert r.status_code == 200

    admin_token = login_and_select("admin@membertimernotiftest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(admin_token)).json()
    assert any("started logging time" in n["title"] for n in notifs)


def test_starting_a_timer_on_someone_elses_task_notifies_them():
    agency = make_agency("Agency")
    admin = make_user("admin@timernotiftest.dev")
    member = make_user("member@timernotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Task", assignee_user_id=member)
    token = login_and_select("admin@timernotiftest.dev", agency)

    r = client.post(f"/tasks/{task}/timer/start", headers=auth_headers(token))
    assert r.status_code == 200

    member_token = login_and_select("member@timernotiftest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "timer_started" for n in notifs)


def test_starting_your_own_timer_does_not_notify_yourself():
    agency = make_agency("Agency")
    admin = make_user("admin@ownertimertest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Task", assignee_user_id=admin)
    token = login_and_select("admin@ownertimertest.dev", agency)

    r = client.post(f"/tasks/{task}/timer/start", headers=auth_headers(token))
    assert r.status_code == 200

    notifs = client.get("/notifications", headers=auth_headers(token)).json()
    assert not any(n["type"] == "timer_started" for n in notifs)


def test_cannot_create_a_subtask_of_a_subtask():
    agency = make_agency("Agency")
    admin = make_user("admin@nonesttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@nonesttest.dev", agency)

    r = client.post(f"/projects/{project}/tasks", json={"title": "Parent"}, headers=auth_headers(token))
    parent = r.json()["id"]
    r = client.post(f"/projects/{project}/tasks", json={"title": "Subtask", "parent_task_id": parent},
                     headers=auth_headers(token))
    subtask = r.json()["id"]

    r = client.post(f"/projects/{project}/tasks", json={"title": "Sub-subtask", "parent_task_id": subtask},
                     headers=auth_headers(token))
    assert r.status_code == 400


def test_subtasks_cannot_have_dependencies():
    agency = make_agency("Agency")
    admin = make_user("admin@nosubdeptest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@nosubdeptest.dev", agency)

    r = client.post(f"/projects/{project}/tasks", json={"title": "Parent"}, headers=auth_headers(token))
    parent = r.json()["id"]
    r = client.post(f"/projects/{project}/tasks", json={"title": "Subtask", "parent_task_id": parent},
                     headers=auth_headers(token))
    subtask = r.json()["id"]
    other_task = make_task(agency, project, title="Other")

    r = client.post(f"/tasks/{subtask}/dependencies", json={"depends_on_task_id": other_task},
                     headers=auth_headers(token))
    assert r.status_code == 400
    r = client.post(f"/tasks/{other_task}/dependencies", json={"depends_on_task_id": subtask},
                     headers=auth_headers(token))
    assert r.status_code == 400


def test_deleting_the_current_task_of_a_recurring_series_does_not_crash():
    """The exact bug this reproduces: RecurringTaskTemplate.current_task_id
    is a real foreign key - deleting that task directly (not through the
    recurring-task deletion endpoint) used to hit an unhandled foreign-key
    violation, which is what a 'failed to fetch' / task silently not
    actually deleting looks like from the browser."""
    agency = make_agency("Agency")
    admin = make_user("admin@recurdeltest.dev")
    member = make_user("member@recurdeltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    token = login_and_select("admin@recurdeltest.dev", agency)

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly sync", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": member,
    }, headers=auth_headers(token))
    current_task_id = r.json()["current_task_id"]
    template_id = r.json()["id"]

    # Delete the task DIRECTLY, not via DELETE /recurring-tasks/{id}.
    r = client.delete(f"/tasks/{current_task_id}", headers=auth_headers(token))
    assert r.status_code == 200

    d = db()
    template = d.query(models.RecurringTaskTemplate).filter(models.RecurringTaskTemplate.id == template_id).first()
    assert template is not None  # the recurring series itself survives
    assert template.current_task_id is None  # just detached, not left dangling
    d.close()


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


def test_recurring_task_rejects_assignee_who_is_not_a_project_member():
    """Reverses an earlier decision on purpose: a recurring task used to
    auto-add its assignee to the project. The audit explicitly asked for
    the opposite - only an EXISTING project member should be assignable,
    full stop, so a recurring task doesn't silently grant project access
    the way a one-off task assignment does."""
    agency = make_agency("Agency")
    admin = make_user("admin@recurvistest.dev")
    member = make_user("member@recurvistest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@recurvistest.dev", agency)

    # Not on the project yet - rejected.
    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly check-in", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": member,
    }, headers=auth_headers(token))
    assert r.status_code == 400

    # Add them to the project team first, same as any deliberate assignment.
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly check-in", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": member,
    }, headers=auth_headers(token))
    assert r.status_code == 200


def test_recurring_task_visible_to_its_own_assignee_not_just_admin():
    """The other half of the fix: previously GET /recurring-tasks was
    admin-only entirely, so even a member who somehow already had project
    access still had no way to actually see the recurring task existed -
    only a notification each time it fired."""
    agency = make_agency("Agency")
    admin = make_user("admin@recurvistest2.dev")
    member = make_user("member@recurvistest2.dev")
    other_member = make_user("other@recurvistest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    make_agency_membership(other_member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@recurvistest2.dev", agency)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    client.post("/recurring-tasks", json={
        "project_id": project, "title": "Monthly report", "frequency": "monthly", "day_of_month": 1,
        "assignee_user_id": member,
    }, headers=auth_headers(token))

    member_token = login_and_select("member@recurvistest2.dev", agency)
    r = client.get("/recurring-tasks", headers=auth_headers(member_token))
    assert r.status_code == 200
    assert any(rt["title"] == "Monthly report" for rt in r.json())

    # A DIFFERENT member, not the assignee, doesn't see it.
    other_token = login_and_select("other@recurvistest2.dev", agency)
    r = client.get("/recurring-tasks", headers=auth_headers(other_token))
    assert not any(rt["title"] == "Monthly report" for rt in r.json())


def test_create_recurring_task_computes_next_run_at():
    agency = make_agency("Agency")
    admin = make_user("admin@recurtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@recurtest.dev", agency)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=admin))
    d.commit()
    d.close()

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly check-in", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": admin,
    }, headers=auth_headers(token))
    assert r.status_code == 200
    assert "next_run_at" in r.json()

    r = client.get("/recurring-tasks", headers=auth_headers(token))
    assert any(t["title"] == "Weekly check-in" for t in r.json())


def test_recurring_task_creates_a_real_task_immediately_visible_on_the_board():
    """Issues 1 and 4 from the audit: a recurring task should behave
    exactly like a normal task from the moment it's created - visible on
    the project board, trackable, updatable - not an invisible schedule
    that only produces something real once it first fires."""
    agency = make_agency("Agency")
    admin = make_user("admin@realtasktest.dev")
    member = make_user("member@realtasktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    token = login_and_select("admin@realtasktest.dev", agency)

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly sync", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": member,
    }, headers=auth_headers(token))
    current_task_id = r.json()["current_task_id"]
    assert current_task_id

    tasks = client.get(f"/projects/{project}/tasks", headers=auth_headers(token)).json()
    assert any(t["id"] == current_task_id and t["title"] == "Weekly sync" for t in tasks)

    r = client.patch(f"/tasks/{current_task_id}", json={"status": "in_progress"}, headers=auth_headers(token))
    assert r.status_code == 200

    r = client.post(f"/tasks/{current_task_id}/time-entries", json={"duration_minutes": 45},
                     headers=auth_headers(token))
    assert r.status_code == 200


def test_deleting_a_recurring_template_detaches_but_does_not_destroy_the_current_task():
    agency = make_agency("Agency")
    admin = make_user("admin@detachtest.dev")
    member = make_user("member@detachtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    token = login_and_select("admin@detachtest.dev", agency)

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly sync", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": member,
    }, headers=auth_headers(token))
    template_id = r.json()["id"]
    current_task_id = r.json()["current_task_id"]

    client.delete(f"/recurring-tasks/{template_id}", headers=auth_headers(token))

    d = db()
    task = d.query(models.Task).filter(models.Task.id == current_task_id).first()
    assert task is not None
    assert task.recurring_template_id is None
    d.close()


def test_recurring_task_requires_day_of_week_when_weekly():
    agency = make_agency("Agency")
    admin = make_user("admin@recurtest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@recurtest2.dev", agency)

    r = client.post("/recurring-tasks", json={"project_id": project, "title": "Bad", "frequency": "weekly",
                                                "assignee_user_id": admin},
                     headers=auth_headers(token))
    assert r.status_code == 400


def test_slack_status_when_not_connected():
    agency = make_agency("Agency")
    admin = make_user("admin@slacktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@slacktest.dev", agency)

    r = client.get("/integrations/slack", headers=auth_headers(token))
    assert r.json() == {"connected": False}


def test_slack_fires_for_status_changes_and_comments_not_just_creation():
    """The exact gap a user found: Slack was only ever wired into task/
    project creation, even though status changes and comments were
    documented as included too. Mocks the actual HTTP call so this can be
    proven without a real Slack workspace."""
    from unittest.mock import patch

    agency = make_agency("Agency")
    admin = make_user("admin@slackfiretest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@slackfiretest.dev", agency)

    client.put("/integrations/slack", json={"webhook_url": "https://hooks.slack.example.invalid/x"},
               headers=auth_headers(token))

    task = make_task(agency, project, title="Slack test task")

    with patch("app.slack_service.requests.post") as mock_post:
        mock_post.return_value.status_code = 200

        client.patch(f"/tasks/{task}", json={"status": "in_progress"}, headers=auth_headers(token))
        assert mock_post.called, "status change should have posted to Slack"
        status_call_text = mock_post.call_args.kwargs["json"]["text"]
        assert "in progress" in status_call_text.lower()

        mock_post.reset_mock()
        client.post(f"/tasks/{task}/comments", json={"body": "Looks good", "visibility": "internal"},
                    headers=auth_headers(token))
        assert mock_post.called, "posting a comment should have posted to Slack"
        comment_call_text = mock_post.call_args.kwargs["json"]["text"]
        assert "Looks good" in comment_call_text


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


def test_calendar_events_rejected_when_not_connected():
    """The actual reported gap: the integration only ever connected -
    nothing anywhere let you see what's actually on your calendar. This
    confirms the new endpoint exists and correctly requires a real
    connection first (the Google API call itself needs real credentials
    to test beyond this, which is exactly the same honest limitation the
    rest of this integration already has)."""
    agency = make_agency("Agency")
    admin = make_user("admin@calevttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@calevttest.dev", agency)

    r = client.get("/integrations/calendar/events", headers=auth_headers(token))
    assert r.status_code == 400
    assert "not connected" in r.json()["detail"].lower()


def test_standup_auto_generates_a_real_meeting_link_when_none_provided():
    """The exact reported complaint: 'what's the point of a daily standup
    if I have to create a link every time.' No meeting_link provided at
    all - a real, working link should be generated automatically."""
    agency = make_agency("Agency")
    admin = make_user("admin@autolinktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@autolinktest.dev", agency)

    r = client.post(f"/projects/{project}/standups", json={"frequency": "daily", "time_of_day": "09:00"},
                     headers=auth_headers(token))
    assert r.status_code == 200

    r = client.get(f"/projects/{project}/standups", headers=auth_headers(token))
    link = r.json()[0]["meeting_link"]
    assert link.startswith("https://meet.jit.si/")


def test_standup_meeting_link_is_persistent_across_the_same_project():
    """'Reusing a persistent meeting room' - the SAME project's standup
    should always generate the SAME room, not a fresh random one every
    time, so joining "today's" standup link still works for tomorrow's."""
    agency = make_agency("Agency")
    admin = make_user("admin@persistlinktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@persistlinktest.dev", agency)

    r1 = client.post(f"/projects/{project}/standups", json={"frequency": "daily", "time_of_day": "09:00"},
                      headers=auth_headers(token))
    link1 = client.get(f"/projects/{project}/standups", headers=auth_headers(token)).json()[0]["meeting_link"]
    client.delete(f"/standups/{r1.json()['id']}", headers=auth_headers(token))

    r2 = client.post(f"/projects/{project}/standups", json={"frequency": "weekly", "time_of_day": "10:00",
                                                              "day_of_week": 2}, headers=auth_headers(token))
    link2 = client.get(f"/projects/{project}/standups", headers=auth_headers(token)).json()[0]["meeting_link"]

    assert link1 == link2


def test_standup_still_accepts_a_manually_provided_meeting_link():
    agency = make_agency("Agency")
    admin = make_user("admin@manuallinktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@manuallinktest.dev", agency)

    r = client.post(f"/projects/{project}/standups",
                     json={"frequency": "daily", "time_of_day": "09:00",
                           "meeting_link": "https://zoom.us/my-custom-room"},
                     headers=auth_headers(token))
    assert r.status_code == 200
    link = client.get(f"/projects/{project}/standups", headers=auth_headers(token)).json()[0]["meeting_link"]
    assert link == "https://zoom.us/my-custom-room"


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

    r = client.post(f"/projects/{project}/standups", json={"frequency": "weekly", "time_of_day": "09:00",
                                                              "meeting_link": "https://meet.google.com/abc-defg-hij"},
                     headers=auth_headers(token))
    assert r.status_code == 400
