"""Edge case: Tenant A can't read/write Tenant B's data, even by guessing an ID."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_project, make_task,
)


def test_cannot_read_other_agencys_project_by_guessing_id():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")

    admin_a = make_user("admin.a@test1.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")

    client_b = make_client_company(agency_b)
    secret_project = make_project(agency_b, client_b, name="Agency B's Secret Project")

    token_a = login_and_select("admin.a@test1.dev", agency_a)

    r = client.get(f"/projects/{secret_project}", headers=auth_headers(token_a))
    # 404, not 403 - Tenant A learns nothing about whether the id even exists.
    assert r.status_code == 404


def test_project_list_never_includes_other_tenants_projects():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@test2.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")

    client_a = make_client_company(agency_a)
    client_b = make_client_company(agency_b)
    make_project(agency_a, client_a, name="A's project")
    make_project(agency_b, client_b, name="B's project")

    token_a = login_and_select("admin.a@test2.dev", agency_a)
    r = client.get("/projects", headers=auth_headers(token_a))
    assert r.status_code == 200
    names = [p["name"] for p in r.json()]
    assert names == ["A's project"]


def test_cannot_write_task_into_another_tenants_project():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@test3.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")

    client_b = make_client_company(agency_b)
    other_project = make_project(agency_b, client_b)

    token_a = login_and_select("admin.a@test3.dev", agency_a)
    r = client.post(f"/projects/{other_project}/tasks", json={"title": "sneaky task"},
                     headers=auth_headers(token_a))
    assert r.status_code == 404


def test_cannot_read_task_belonging_to_other_tenant():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@test4.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")

    client_b = make_client_company(agency_b)
    project_b = make_project(agency_b, client_b)
    task_b = make_task(agency_b, project_b, visibility="client_visible")

    token_a = login_and_select("admin.a@test4.dev", agency_a)
    r = client.get(f"/tasks/{task_b}", headers=auth_headers(token_a))
    assert r.status_code == 404

    r = client.get(f"/tasks/{task_b}/comments", headers=auth_headers(token_a))
    assert r.status_code == 404

    r = client.post(f"/tasks/{task_b}/comments", json={"body": "hi"}, headers=auth_headers(token_a))
    assert r.status_code == 404
