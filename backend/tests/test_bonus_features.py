"""Bonus features: notifications and client intake forms - still held to the
same tenant-isolation bar as everything else."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_client_membership, make_project, db,
)
from app import models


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


def test_project_request_flow_end_to_end():
    """Invite a client -> they accept -> admin sends the default project-request
    form (in-portal, authenticated) -> client submits -> a ProjectRequest is
    created -> admin accepts it -> a real Project is created."""
    agency = make_agency("Agency")
    admin = make_user("admin@intaketest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency, "Acme Retail")
    contact = make_user("contact@intaketest.dev")
    make_client_membership(contact, client_co, agency)

    admin_token = login_and_select("admin@intaketest.dev", agency)

    # The built-in template is lazily created on first list.
    forms = client.get("/intake-forms", headers=auth_headers(admin_token)).json()
    default_form = next(f for f in forms if f["kind"] == "project_request")

    r = client.post(f"/clients/{client_co}/form-requests", json={"form_id": default_form["id"]},
                     headers=auth_headers(admin_token))
    assert r.status_code == 200
    form_request_id = r.json()["id"]

    client_token = login_and_select("contact@intaketest.dev", agency, kind="client", client_id=client_co)
    pending = client.get("/my/form-requests", headers=auth_headers(client_token)).json()
    assert len(pending) == 1

    r = client.post(f"/form-requests/{form_request_id}/submit", json={
        "answers": {"project_name": "Website Redesign", "business_name": "Acme Retail",
                    "requirements": "Modern responsive site", "deadline": "2026-09-10", "budget": "$5000"},
    }, headers=auth_headers(client_token))
    assert r.status_code == 200
    project_request_id = r.json()["project_request_id"]
    assert project_request_id is not None

    # Only admins see the review queue.
    requests_ = client.get("/project-requests", headers=auth_headers(admin_token)).json()
    assert any(pr["id"] == project_request_id for pr in requests_)

    r = client.post(f"/project-requests/{project_request_id}/accept", headers=auth_headers(admin_token))
    assert r.status_code == 200
    new_project_id = r.json()["project_id"]

    projects = client.get("/projects", headers=auth_headers(admin_token)).json()
    assert any(p["id"] == new_project_id and p["name"] == "Website Redesign" for p in projects)


def test_client_cannot_submit_another_clients_form_request():
    agency = make_agency("Agency")
    admin = make_user("admin@intaketest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_a = make_client_company(agency, "Client A")
    client_b = make_client_company(agency, "Client B")
    contact_a = make_user("contact.a@intaketest2.dev")
    contact_b = make_user("contact.b@intaketest2.dev")
    make_client_membership(contact_a, client_a, agency)
    make_client_membership(contact_b, client_b, agency)

    admin_token = login_and_select("admin@intaketest2.dev", agency)
    default_form = next(f for f in client.get("/intake-forms", headers=auth_headers(admin_token)).json()
                         if f["kind"] == "project_request")
    r = client.post(f"/clients/{client_a}/form-requests", json={"form_id": default_form["id"]},
                     headers=auth_headers(admin_token))
    form_request_id = r.json()["id"]

    # Client B tries to submit a form request that was sent to Client A.
    token_b = login_and_select("contact.b@intaketest2.dev", agency, kind="client", client_id=client_b)
    r = client.post(f"/form-requests/{form_request_id}/submit", json={"answers": {}}, headers=auth_headers(token_b))
    assert r.status_code == 404


def test_project_requests_not_visible_to_agency_member_or_other_agency():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@intaketest3.dev")
    member_a = make_user("member.a@intaketest3.dev")
    admin_b = make_user("admin.b@intaketest3.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")
    make_agency_membership(member_a, agency_a, role="agency_member")
    make_agency_membership(admin_b, agency_b, role="agency_admin")

    # agency_member cannot even reach the review queue.
    member_token = login_and_select("member.a@intaketest3.dev", agency_a)
    r = client.get("/project-requests", headers=auth_headers(member_token))
    assert r.status_code == 403

    # A different agency's admin sees an empty list, not Agency A's requests.
    token_b = login_and_select("admin.b@intaketest3.dev", agency_b)
    r = client.get("/project-requests", headers=auth_headers(token_b))
    assert r.status_code == 200
    assert r.json() == []


def test_client_log_masks_staff_names_as_agency_team_for_the_client():
    """A real gap: this endpoint returned the real staff name to every
    viewer, unlike task comments which already mask it - fixed to match."""
    agency = make_agency("Agency")
    admin = make_user("admin@masknametest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    contact = make_user("contact@masknametest.dev")
    make_client_membership(contact, client_co, agency)

    admin_token = login_and_select("admin@masknametest.dev", agency)
    client.post(f"/clients/{client_co}/log", json={"body": "Hello from staff"}, headers=auth_headers(admin_token))

    # Staff sees the real name.
    log = client.get(f"/clients/{client_co}/log", headers=auth_headers(admin_token)).json()
    assert log[0]["author_name"] != "Agency team"

    # The client sees "Agency team" instead.
    client_token = login_and_select("contact@masknametest.dev", agency, kind="client", client_id=client_co)
    log = client.get(f"/clients/{client_co}/log", headers=auth_headers(client_token)).json()
    assert log[0]["author_name"] == "Agency team"


def test_client_log_combines_system_events_and_chat_and_is_tenant_isolated():
    agency = make_agency("Agency")
    admin = make_user("admin@intaketest4.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    contact = make_user("contact@intaketest4.dev")
    make_client_membership(contact, client_co, agency)

    admin_token = login_and_select("admin@intaketest4.dev", agency)
    client.post(f"/clients/{client_co}/log", json={"body": "Welcome aboard!"}, headers=auth_headers(admin_token))

    client_token = login_and_select("contact@intaketest4.dev", agency, kind="client", client_id=client_co)
    client.post(f"/clients/{client_co}/log", json={"body": "Thanks, excited to get started"},
                headers=auth_headers(client_token))

    log = client.get(f"/clients/{client_co}/log", headers=auth_headers(admin_token)).json()
    assert len(log) == 2
    assert log[0]["author_is_client"] is False
    assert log[1]["author_is_client"] is True

    # A different client contact can't read this client's log.
    other_client = make_client_company(agency, "Other Client")
    other_contact = make_user("other@intaketest4.dev")
    make_client_membership(other_contact, other_client, agency)
    other_token = login_and_select("other@intaketest4.dev", agency, kind="client", client_id=other_client)
    r = client.get(f"/clients/{client_co}/log", headers=auth_headers(other_token))
    assert r.status_code == 404


def test_client_log_threads_are_strictly_separated_per_conversation():
    """Same guarantee as switching between contacts in a chat app: General,
    'Website Redesign', and 'Logo Design' are fully independent threads -
    nothing said in one shows up in another, in either direction."""
    agency = make_agency("Agency")
    admin = make_user("admin@threadtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project_a = make_project(agency, client_co, name="Website Redesign")
    project_b = make_project(agency, client_co, name="Logo Design")

    admin_token = login_and_select("admin@threadtest.dev", agency)
    client.post(f"/clients/{client_co}/log", json={"body": "General message"}, headers=auth_headers(admin_token))
    client.post(f"/clients/{client_co}/log", json={"body": "About the website", "project_id": project_a},
                headers=auth_headers(admin_token))
    client.post(f"/clients/{client_co}/log", json={"body": "About the logo", "project_id": project_b},
                headers=auth_headers(admin_token))

    general = client.get(f"/clients/{client_co}/log", headers=auth_headers(admin_token)).json()
    thread_a = client.get(f"/clients/{client_co}/log?project_id={project_a}", headers=auth_headers(admin_token)).json()
    thread_b = client.get(f"/clients/{client_co}/log?project_id={project_b}", headers=auth_headers(admin_token)).json()

    assert [e["body"] for e in general if e["type"] == "message"] == ["General message"]
    assert [e["body"] for e in thread_a if e["type"] == "message"] == ["About the website"]
    assert [e["body"] for e in thread_b if e["type"] == "message"] == ["About the logo"]


def test_branding_change_notifies_staff_and_clients():
    agency = make_agency("Notify Brand Agency")
    admin = make_user("admin@brandnotiftest.dev")
    member = make_user("member@brandnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    contact = make_user("contact@brandnotiftest.dev")
    make_client_membership(contact, client_co, agency)
    token = login_and_select("admin@brandnotiftest.dev", agency)

    client.put("/agency/branding", json={"brand_name": "New Brand"}, headers=auth_headers(token))

    member_token = login_and_select("member@brandnotiftest.dev", agency)
    assert any(n["type"] == "branding_changed"
               for n in client.get("/notifications", headers=auth_headers(member_token)).json())

    client_token = login_and_select("contact@brandnotiftest.dev", agency, kind="client", client_id=client_co)
    assert any(n["type"] == "branding_changed"
               for n in client.get("/notifications", headers=auth_headers(client_token)).json())


def test_superadmin_agency_detail_includes_every_signup_detail():
    """A real gap: industry/company_size/website/phone/email_domain were
    all collected at signup but none of them were ever exposed to the
    superadmin's agency detail view."""
    r = client.post("/signup", json={
        "agency_name": "Full Detail Co", "name": "Founder", "email": "founder@fulldetailtest.dev",
        "password": "password123", "accepted_tos": True,
        "industry": "Marketing", "company_size": "11-50", "website": "https://fulldetailtest.dev",
        "phone": "555-0177",
    })
    agency_id = r.json()["agency_id"]

    operator = make_user("operator@fulldetailtest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()
    login_token = client.post("/auth/login", json={"email": "operator@fulldetailtest.dev",
                                                     "password": "password123"}).json()["login_token"]
    platform_token = client.post("/platform/session", headers=auth_headers(login_token)).json()["platform_token"]

    r = client.get(f"/platform/agencies/{agency_id}", headers=auth_headers(platform_token))
    body = r.json()
    assert body["email_domain"] == "fulldetailtest.dev"
    assert body["industry"] == "Marketing"
    assert body["company_size"] == "11-50"
    assert body["website"] == "https://fulldetailtest.dev"
    assert body["phone"] == "555-0177"


def test_superadmin_agency_detail_includes_branding():
    agency = make_agency("Superadmin Brand Agency")
    admin = make_user("admin@superadminbrandtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@superadminbrandtest.dev", agency)
    client.put("/agency/branding", json={"brand_name": "Visible To Superadmin"}, headers=auth_headers(token))

    operator = make_user("operator@superadminbrandtest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()
    login_token = client.post("/auth/login", json={"email": "operator@superadminbrandtest.dev",
                                                     "password": "password123"}).json()["login_token"]
    platform_token = client.post("/platform/session", headers=auth_headers(login_token)).json()["platform_token"]

    r = client.get(f"/platform/agencies/{agency}", headers=auth_headers(platform_token))
    assert r.json()["brand_name"] == "Visible To Superadmin"


def test_client_message_notification_masks_staff_name_in_title_and_detail():
    """The real gap: the read endpoint was already masked, but the
    notification's title AND its raw detail payload both still leaked the
    real staff name directly to the client."""
    agency = make_agency("Agency")
    admin = make_user("admin@notifmasktest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    contact = make_user("contact@notifmasktest.dev")
    make_client_membership(contact, client_co, agency)

    admin_token = login_and_select("admin@notifmasktest.dev", agency)
    client.post(f"/clients/{client_co}/log", json={"body": "Hello from staff"}, headers=auth_headers(admin_token))

    client_token = login_and_select("contact@notifmasktest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    msg_notif = next(n for n in notifs if n["type"] == "client_message")
    assert "Agency Team" in msg_notif["title"]
    assert "admin@notifmasktest" not in str(msg_notif) and "Test User" not in msg_notif["detail"].get("actor", "")
    assert msg_notif["detail"]["actor"] == "Agency Team"


def test_client_message_notification_names_the_conversation():
    agency = make_agency("Agency")
    admin = make_user("admin@convnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co, name="Website Redesign")
    contact = make_user("contact@convnotiftest.dev")
    make_client_membership(contact, client_co, agency)

    admin_token = login_and_select("admin@convnotiftest.dev", agency)
    client.post(f"/clients/{client_co}/log", json={"body": "Hi", "project_id": project},
                headers=auth_headers(admin_token))
    client.post(f"/clients/{client_co}/log", json={"body": "General hi"}, headers=auth_headers(admin_token))

    client_token = login_and_select("contact@convnotiftest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    titles = [n["title"] for n in notifs]
    assert any("Website Redesign" in t for t in titles)
    assert any("General" in t for t in titles)


def test_cannot_tag_a_client_message_with_a_foreign_project_id():
    agency = make_agency("Agency")
    admin = make_user("admin@foreignprojtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_a = make_client_company(agency, "Client A")
    client_b = make_client_company(agency, "Client B")
    project_b = make_project(agency, client_b, name="Client B's project")

    admin_token = login_and_select("admin@foreignprojtest.dev", agency)
    r = client.post(f"/clients/{client_a}/log", json={"body": "sneaky", "project_id": project_b},
                     headers=auth_headers(admin_token))
    assert r.status_code == 404
