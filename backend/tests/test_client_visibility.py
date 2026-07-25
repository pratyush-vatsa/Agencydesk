"""Edge case: internal content must never leak to clients, on ANY code path."""
from .conftest import (
    client, auth_headers, login_and_select, db,
    make_agency, make_user, make_agency_membership, make_client_company, make_client_membership,
    make_project, make_task,
)
from app import models


def _setup():
    agency = make_agency("Agency")
    admin = make_user("admin@leaktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    client_contact = make_user("client@leaktest.dev")
    make_client_membership(client_contact, client_co, agency)
    project = make_project(agency, client_co)
    internal_task = make_task(agency, project, title="Internal only task", visibility="internal")
    visible_task = make_task(agency, project, title="Visible task", visibility="client_visible")
    return agency, admin, client_co, project, internal_task, visible_task


def test_task_list_excludes_internal_tasks_for_client():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)

    r = client.get(f"/projects/{project}/tasks", headers=auth_headers(token))
    assert r.status_code == 200
    titles = [t["title"] for t in r.json()]
    assert titles == ["Visible task"]


def test_client_cannot_fetch_internal_task_directly_by_id():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)

    r = client.get(f"/tasks/{internal_task}", headers=auth_headers(token))
    assert r.status_code == 404


def test_internal_comment_on_a_visible_task_is_hidden_from_client():
    """A client-visible TASK can still have internal-only comments the client must never see."""
    agency, admin, client_co, project, internal_task, visible_task = _setup()

    admin_token = login_and_select("admin@leaktest.dev", agency)
    client.post(f"/tasks/{visible_task}/comments",
                json={"body": "internal chatter about the client", "visibility": "internal"},
                headers=auth_headers(admin_token))
    client.post(f"/tasks/{visible_task}/comments",
                json={"body": "hey client, all good", "visibility": "client_visible"},
                headers=auth_headers(admin_token))

    client_token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)
    r = client.get(f"/tasks/{visible_task}/comments", headers=auth_headers(client_token))
    assert r.status_code == 200
    bodies = [c["body"] for c in r.json()]
    assert bodies == ["hey client, all good"]


def test_client_never_notified_about_a_comment_on_an_internal_task_even_if_comment_claims_client_visible():
    """A real bug: the notification only checked the COMMENT's own
    visibility flag, not whether the TASK itself was even visible to the
    client - so marking a comment 'client_visible' on an INTERNAL task
    fired a dangling notification pointing at something the client could
    never actually open. No data ever leaked (the task/comment fetch was
    always correctly gated), but the notification itself was wrong."""
    agency, admin, client_co, project, internal_task, visible_task = _setup()

    admin_token = login_and_select("admin@leaktest.dev", agency)
    client.post(f"/tasks/{internal_task}/comments",
                json={"body": "oops, marked client visible by mistake", "visibility": "client_visible"},
                headers=auth_headers(admin_token))

    client_token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    assert not any(n["type"] == "comment_posted" for n in notifs)


def test_client_comment_is_always_forced_client_visible_even_if_they_claim_internal():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    client_token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)

    r = client.post(f"/tasks/{visible_task}/comments",
                     json={"body": "trying to sneak internal flag", "visibility": "internal"},
                     headers=auth_headers(client_token))
    assert r.status_code == 200
    assert r.json()["visibility"] == "client_visible"


def test_internal_file_is_hidden_from_client_file_list():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    admin_token = login_and_select("admin@leaktest.dev", agency)

    client.post(f"/tasks/{visible_task}/files",
                files={"file": ("internal-notes.txt", b"secret stuff", "text/plain")},
                data={"visibility": "internal"},
                headers=auth_headers(admin_token))
    client.post(f"/tasks/{visible_task}/files",
                files={"file": ("draft.png", b"fake png bytes", "image/png")},
                data={"visibility": "client_visible"},
                headers=auth_headers(admin_token))

    client_token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)
    r = client.get(f"/tasks/{visible_task}/files", headers=auth_headers(client_token))
    assert r.status_code == 200
    filenames = [f["filename"] for f in r.json()]
    assert filenames == ["draft.png"]


def test_client_cannot_download_internal_file_even_by_id():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    admin_token = login_and_select("admin@leaktest.dev", agency)

    r = client.post(f"/tasks/{visible_task}/files",
                     files={"file": ("internal-notes.txt", b"secret stuff", "text/plain")},
                     data={"visibility": "internal"},
                     headers=auth_headers(admin_token))
    file_id = r.json()["id"]

    client_token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)
    r = client.get(f"/files/{file_id}/download", headers=auth_headers(client_token))
    assert r.status_code == 404


def test_client_cannot_change_task_status_or_create_tasks():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    client_token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)

    r = client.patch(f"/tasks/{visible_task}", json={"status": "done"}, headers=auth_headers(client_token))
    assert r.status_code == 403

    r = client.post(f"/projects/{project}/tasks", json={"title": "client trying to add a task"},
                     headers=auth_headers(client_token))
    assert r.status_code == 403


def test_dashboard_excludes_internal_tasks_and_hours_for_client():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    admin_token = login_and_select("admin@leaktest.dev", agency)

    client.post(f"/tasks/{internal_task}/time-entries", json={"duration_minutes": 600},
                headers=auth_headers(admin_token))
    client.post(f"/tasks/{visible_task}/time-entries", json={"duration_minutes": 60},
                headers=auth_headers(admin_token))

    client_token = login_and_select("client@leaktest.dev", agency, kind="client", client_id=client_co)
    r = client.get(f"/projects/{project}/dashboard", headers=auth_headers(client_token))
    assert r.status_code == 200
    data = r.json()
    assert data["total_hours"] == 1.0  # only the 60 min on the visible task
    assert sum(data["task_counts_by_status"].values()) == 1  # only the visible task counted


def test_client_from_a_different_client_company_same_agency_cannot_see_this_clients_project():
    agency, admin, client_co, project, internal_task, visible_task = _setup()
    other_client_co = make_client_company(agency, name="A different client")
    other_contact = make_user("other-client@leaktest.dev")
    make_client_membership(other_contact, other_client_co, agency)

    token = login_and_select("other-client@leaktest.dev", agency, kind="client", client_id=other_client_co)
    r = client.get(f"/projects/{project}/tasks", headers=auth_headers(token))
    assert r.status_code == 404
