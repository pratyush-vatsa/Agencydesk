"""Edge case: removing a team member mid-task auto-unassigns their tasks with an audit trail."""
from .conftest import (
    client, auth_headers, login_and_select, db,
    make_agency, make_user, make_agency_membership, make_client_company, make_project, make_task,
)
from app import models


def test_unassigning_from_a_project_clears_assignee_and_leaves_audit_comment():
    agency = make_agency("Agency")
    admin = make_user("admin@removaltest.dev")
    member = make_user("member@removaltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    client_co = make_client_company(agency)
    project = make_project(agency, client_co)

    admin_token = login_and_select("admin@removaltest.dev", agency)
    client.post(f"/projects/{project}/assignments", json={"user_id": member}, headers=auth_headers(admin_token))

    task = make_task(agency, project, title="Do the thing", assignee_user_id=member)

    r = client.delete(f"/projects/{project}/assignments/{member}", headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()["tasks_reopened"] == 1

    d = db()
    refreshed = d.query(models.Task).get(task)
    assert refreshed.assignee_user_id is None
    comments = d.query(models.Comment).filter(models.Comment.task_id == task).all()
    assert any(c.is_system and "removed" in c.body.lower() for c in comments)
    d.close()


def test_removing_from_agency_entirely_clears_assignments_agency_wide():
    agency = make_agency("Agency")
    admin = make_user("admin@removaltest2.dev")
    member = make_user("member@removaltest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    client_co = make_client_company(agency)
    project1 = make_project(agency, client_co, name="P1")
    project2 = make_project(agency, client_co, name="P2")
    task1 = make_task(agency, project1, title="T1", assignee_user_id=member)
    task2 = make_task(agency, project2, title="T2", assignee_user_id=member)

    admin_token = login_and_select("admin@removaltest2.dev", agency)
    r = client.delete(f"/projects/agency-members/{member}", headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()["tasks_reopened"] == 2

    d = db()
    membership = d.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == member, models.AgencyMembership.agency_id == agency
    ).first()
    assert membership.status == models.MembershipStatus.removed
    assert d.query(models.Task).get(task1).assignee_user_id is None
    assert d.query(models.Task).get(task2).assignee_user_id is None
    d.close()


def test_removed_member_can_no_longer_log_in_to_the_agency():
    agency = make_agency("Agency")
    admin = make_user("admin@removaltest3.dev")
    member = make_user("member@removaltest3.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    admin_token = login_and_select("admin@removaltest3.dev", agency)
    client.delete(f"/projects/agency-members/{member}", headers=auth_headers(admin_token))

    r = client.post("/auth/login", json={"email": "member@removaltest3.dev", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["contexts"] == []  # identity still works, but no active context left to select


def test_standby_member_keeps_login_but_loses_all_assignments():
    agency = make_agency("Agency")
    admin = make_user("admin@standbytest.dev")
    member = make_user("member@standbytest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    admin_token = login_and_select("admin@standbytest.dev", agency)
    client.post(f"/projects/{project}/assignments", json={"user_id": member}, headers=auth_headers(admin_token))
    task = make_task(agency, project, title="Standby task", assignee_user_id=member)

    r = client.delete(f"/projects/agency-members/{member}?mode=standby", headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()["status"] == "standby"
    assert r.json()["tasks_reopened"] == 1

    # Standby member can STILL log in (unlike full removal).
    r = client.post("/auth/login", json={"email": "member@standbytest.dev", "password": "password123"})
    assert len(r.json()["contexts"]) == 1

    # But they see zero projects until reassigned.
    login_token = r.json()["login_token"]
    ctx = r.json()["contexts"][0]
    session = client.post("/auth/select-context", json={"kind": "agency", "agency_id": ctx["agency_id"]},
                           headers=auth_headers(login_token)).json()
    member_token = session["access_token"]
    r = client.get("/projects", headers=auth_headers(member_token))
    assert r.json() == []

    # Reassigning them to a project automatically brings them off standby.
    client.post(f"/projects/{project}/assignments", json={"user_id": member}, headers=auth_headers(admin_token))
    d = db()
    m = d.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == member, models.AgencyMembership.agency_id == agency
    ).first()
    assert m.status == models.MembershipStatus.active
    d.close()


def test_admin_can_change_a_members_role():
    agency = make_agency("Agency")
    admin = make_user("admin@roletest.dev")
    member = make_user("member@roletest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    admin_token = login_and_select("admin@roletest.dev", agency)
    r = client.patch(f"/team/members/{member}/role", json={"role": "agency_admin"}, headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()["role"] == "agency_admin"

    # The promoted member can now do admin-only things, e.g. remove someone.
    member_token = login_and_select("member@roletest.dev", agency)
    r = client.get("/project-requests", headers=auth_headers(member_token))
    assert r.status_code == 200  # admin-only endpoint, now allowed


def test_admin_cannot_demote_themself():
    agency = make_agency("Agency")
    admin = make_user("admin@roletest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@roletest2.dev", agency)
    r = client.patch(f"/team/members/{admin}/role", json={"role": "agency_member"}, headers=auth_headers(admin_token))
    assert r.status_code == 400


def test_role_change_takes_effect_via_refresh_without_a_full_relogin():
    """A session token bakes in the role at issue time - refresh-session is
    what makes a mid-session promotion/demotion actually take effect."""
    agency = make_agency("Agency")
    admin = make_user("admin@roletest3.dev")
    member = make_user("member@roletest3.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    admin_token = login_and_select("admin@roletest3.dev", agency)
    member_token = login_and_select("member@roletest3.dev", agency)

    # Old token still says agency_member - admin-only endpoint still blocked.
    r = client.get("/project-requests", headers=auth_headers(member_token))
    assert r.status_code == 403

    client.patch(f"/team/members/{member}/role", json={"role": "agency_admin"}, headers=auth_headers(admin_token))

    # The OLD token is still stale until refreshed.
    r = client.get("/project-requests", headers=auth_headers(member_token))
    assert r.status_code == 403

    # Refreshing swaps in a token reflecting the new role.
    r = client.post("/auth/refresh-session", headers=auth_headers(member_token))
    assert r.status_code == 200
    assert r.json()["role"] == "agency_admin"
    fresh_token = r.json()["access_token"]

    r = client.get("/project-requests", headers=auth_headers(fresh_token))
    assert r.status_code == 200


def test_refresh_session_is_revoked_after_full_removal():
    agency = make_agency("Agency")
    admin = make_user("admin@roletest4.dev")
    member = make_user("member@roletest4.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    admin_token = login_and_select("admin@roletest4.dev", agency)
    member_token = login_and_select("member@roletest4.dev", agency)

    client.delete(f"/projects/agency-members/{member}?mode=remove", headers=auth_headers(admin_token))

    r = client.post("/auth/refresh-session", headers=auth_headers(member_token))
    assert r.status_code == 401
