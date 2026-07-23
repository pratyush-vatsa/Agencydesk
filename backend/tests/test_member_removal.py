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


def test_reassigning_a_task_grants_project_access_automatically():
    """The reported bug: assigning someone to a task in a project they
    aren't otherwise assigned to used to leave the task effectively
    invisible to them - the task showed no project access, so it never
    appeared on their dashboard even after being 'reassigned'."""
    agency = make_agency("Agency")
    admin = make_user("admin@assigntest.dev")
    member = make_user("member@assigntest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Needs a home")

    admin_token = login_and_select("admin@assigntest.dev", agency)
    # Note: NOT calling the /assignments endpoint first - going straight to
    # assigning the task, which is exactly the path that used to be broken.
    r = client.patch(f"/tasks/{task}", json={"assignee_user_id": member}, headers=auth_headers(admin_token))
    assert r.status_code == 200

    member_token = login_and_select("member@assigntest.dev", agency)
    r = client.get("/projects", headers=auth_headers(member_token))
    assert r.status_code == 200
    assert any(p["id"] == project for p in r.json())

    r = client.get(f"/tasks/{task}", headers=auth_headers(member_token))
    assert r.status_code == 200


def test_reassigning_from_standby_grants_access_and_flips_them_active():
    agency = make_agency("Agency")
    admin = make_user("admin@assigntest2.dev")
    member = make_user("member@assigntest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Comeback task")

    admin_token = login_and_select("admin@assigntest2.dev", agency)
    client.delete(f"/projects/agency-members/{member}?mode=standby", headers=auth_headers(admin_token))

    # Reassign via the TASK endpoint (not /assignments) while on standby.
    r = client.patch(f"/tasks/{task}", json={"assignee_user_id": member}, headers=auth_headers(admin_token))
    assert r.status_code == 200

    d = db()
    m = d.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == member, models.AgencyMembership.agency_id == agency
    ).first()
    assert m.status == models.MembershipStatus.active
    d.close()

    member_token = login_and_select("member@assigntest2.dev", agency)
    r = client.get("/projects", headers=auth_headers(member_token))
    assert any(p["id"] == project for p in r.json())


def test_standby_member_receives_a_notification():
    agency = make_agency("Agency")
    admin = make_user("admin@standbynotiftest.dev")
    member = make_user("member@standbynotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    admin_token = login_and_select("admin@standbynotiftest.dev", agency)
    client.delete(f"/projects/agency-members/{member}?mode=standby", headers=auth_headers(admin_token))

    member_token = login_and_select("member@standbynotiftest.dev", agency)
    r = client.get("/notifications", headers=auth_headers(member_token))
    assert any(n["type"] == "put_on_standby" for n in r.json())


def test_new_invite_lets_a_fully_removed_identity_set_a_fresh_password():
    """The reported bug: after fully removing someone, admin resends an
    invite to the same email expecting a clean slate - but the account
    still existed with its OLD password, so accepting the new invite with
    a NEW password was rejected as 'account already exists'. Since the
    identity has zero active access anywhere at that point, a fresh invite
    should be allowed to fully re-provision it instead."""
    agency = make_agency("Agency")
    admin = make_user("admin@reactivatetest.dev")
    member = make_user("member@reactivatetest.dev")  # password: password123 (from make_user helper)
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")

    admin_token = login_and_select("admin@reactivatetest.dev", agency)
    client.delete(f"/projects/agency-members/{member}?mode=remove", headers=auth_headers(admin_token))

    # Old password no longer gets in anywhere (membership removed).
    r = client.post("/auth/login", json={"email": "member@reactivatetest.dev", "password": "password123"})
    assert r.json()["contexts"] == []

    # Admin sends a fresh invite to the same email.
    r = client.post("/invites", json={"email": "member@reactivatetest.dev", "role": "agency_member"},
                     headers=auth_headers(admin_token))
    invite_token = r.json()["token"]

    # Accepting with a BRAND NEW password (not the old one) should succeed,
    # not be rejected as "account already exists".
    r = client.post("/invites/accept",
                     json={"token": invite_token, "name": "Reactivated Person", "password": "a-totally-new-password"})
    assert r.status_code == 200

    # New password now works; old one is dead.
    r = client.post("/auth/login", json={"email": "member@reactivatetest.dev", "password": "a-totally-new-password"})
    assert len(r.json()["contexts"]) == 1
    r = client.post("/auth/login", json={"email": "member@reactivatetest.dev", "password": "password123"})
    assert r.status_code == 401


def test_invite_reactivation_still_blocked_if_active_elsewhere():
    """The exception above must NOT apply to someone who still has active
    access in some OTHER agency - their password stays a real security
    boundary as long as it's protecting something live anywhere."""
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@reactivatetest2.dev")
    admin_b = make_user("admin.b@reactivatetest2.dev")
    shared = make_user("shared@reactivatetest2.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")
    make_agency_membership(admin_b, agency_b, role="agency_admin")
    make_agency_membership(shared, agency_a, role="agency_member")  # still active here
    make_agency_membership(shared, agency_b, role="agency_member")

    token_a = login_and_select("admin.a@reactivatetest2.dev", agency_a)
    token_b = login_and_select("admin.b@reactivatetest2.dev", agency_b)

    # Removed from Agency B only - still active in Agency A.
    client.delete(f"/projects/agency-members/{shared}?mode=remove", headers=auth_headers(token_b))

    r = client.post("/invites", json={"email": "shared@reactivatetest2.dev", "role": "agency_member"},
                     headers=auth_headers(token_b))
    invite_token = r.json()["token"]

    r = client.post("/invites/accept",
                     json={"token": invite_token, "name": "Attacker", "password": "wrong-password"})
    assert r.status_code == 409
