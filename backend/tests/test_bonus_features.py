"""Bonus features: notifications and client intake forms - still held to the
same tenant-isolation bar as everything else."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_project,
)


def test_task_assignment_creates_a_notification_for_the_assignee():
    agency = make_agency("Agency")
    admin = make_user("admin@notiftest.dev")
    member = make_user("member@notiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)

    admin_token = login_and_select("admin@notiftest.dev", agency)
    client.post(f"/projects/{project}/assignments", json={"user_id": member}, headers=auth_headers(admin_token))
    r = client.post(f"/projects/{project}/tasks", json={"title": "Do the thing", "assignee_user_id": member},
                     headers=auth_headers(admin_token))
    assert r.status_code == 200

    member_token = login_and_select("member@notiftest.dev", agency)
    r = client.get("/notifications", headers=auth_headers(member_token))
    assert r.status_code == 200
    assert any(n["type"] == "task_assigned" for n in r.json())


def test_notifications_are_never_visible_across_agencies():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@notiftest2.dev")
    member = make_user("shared-member@notiftest2.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")
    make_agency_membership(member, agency_a, role="agency_member")
    make_agency_membership(member, agency_b, role="agency_member")  # same person, staff in both

    client_co = make_client_company(agency_a)
    project = make_project(agency_a, client_co)
    admin_token = login_and_select("admin.a@notiftest2.dev", agency_a)
    client.post(f"/projects/{project}/assignments", json={"user_id": member}, headers=auth_headers(admin_token))
    client.post(f"/projects/{project}/tasks", json={"title": "Agency A task", "assignee_user_id": member},
                headers=auth_headers(admin_token))

    # Same person, but viewing from their Agency B context - must see zero
    # notifications from Agency A even though it's the same user_id.
    member_token_b = login_and_select("shared-member@notiftest2.dev", agency_b)
    r = client.get("/notifications", headers=auth_headers(member_token_b))
    assert r.status_code == 200
    assert r.json() == []


def test_intake_form_public_submission_and_admin_visibility():
    agency = make_agency("Agency")
    admin = make_user("admin@intaketest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@intaketest.dev", agency)

    r = client.post("/intake-forms", json={
        "title": "New client intake",
        "fields": [{"id": "q1", "label": "What's your budget?", "type": "text"}],
    }, headers=auth_headers(admin_token))
    assert r.status_code == 200
    public_token = r.json()["public_token"]

    # Fully unauthenticated - no headers at all.
    r = client.get(f"/public/intake-forms/{public_token}")
    assert r.status_code == 200
    assert r.json()["title"] == "New client intake"

    r = client.post(f"/public/intake-forms/{public_token}/submit", json={
        "submitter_name": "Prospective Client", "submitter_email": "prospect@example.com",
        "answers": {"q1": "$10k/month"},
    })
    assert r.status_code == 200

    form_id = client.get("/intake-forms", headers=auth_headers(admin_token)).json()[0]["id"]
    r = client.get(f"/intake-forms/{form_id}/submissions", headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()[0]["submitter_email"] == "prospect@example.com"


def test_intake_form_from_another_agency_is_not_reachable_by_guessing_id():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@intaketest2.dev")
    admin_b = make_user("admin.b@intaketest2.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")
    make_agency_membership(admin_b, agency_b, role="agency_admin")

    token_a = login_and_select("admin.a@intaketest2.dev", agency_a)
    r = client.post("/intake-forms", json={"title": "Agency A form", "fields": []}, headers=auth_headers(token_a))
    form_id = r.json()["id"]

    token_b = login_and_select("admin.b@intaketest2.dev", agency_b)
    r = client.get(f"/intake-forms/{form_id}/submissions", headers=auth_headers(token_b))
    assert r.status_code == 404
