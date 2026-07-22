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
