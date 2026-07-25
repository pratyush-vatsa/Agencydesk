"""Rich group chat (reactions, polls) and 1:1 private direct messages."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_project, make_task, db,
)
from app import models


def test_agency_wide_chat_is_visible_to_every_active_staff_member_automatically():
    """Item 27: a group chat automatically including every agency member -
    no separate join needed, and a brand new member sees it immediately
    upon joining."""
    agency = make_agency("Agency")
    admin = make_user("admin@agencychattest.dev")
    member = make_user("member@agencychattest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@agencychattest.dev", agency)

    client.post("/team/chat", json={"body": "welcome to the team"}, headers=auth_headers(admin_token))

    # A member added AFTER the message was posted still sees it - no
    # separate per-channel membership to grant, just being active staff.
    make_agency_membership(member, agency, role="agency_member")
    member_token = login_and_select("member@agencychattest.dev", agency)

    r = client.get("/team/chat", headers=auth_headers(member_token))
    assert r.status_code == 200
    assert any(m["body"] == "welcome to the team" for m in r.json())


def test_agency_wide_chat_notifies_every_other_active_member():
    agency = make_agency("Agency")
    admin = make_user("admin@agencychatnotiftest.dev")
    member = make_user("member@agencychatnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    admin_token = login_and_select("admin@agencychatnotiftest.dev", agency)
    member_token = login_and_select("member@agencychatnotiftest.dev", agency)

    client.post("/team/chat", json={"body": "hey everyone"}, headers=auth_headers(admin_token))

    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "team_message_posted" for n in notifs)


def test_agency_wide_chat_is_separate_from_any_projects_chat():
    """The two channels never bleed into each other - a project chat
    message doesn't show up in the agency-wide one and vice versa."""
    agency = make_agency("Agency")
    admin = make_user("admin@separatechattest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@separatechattest.dev", agency)

    client.post("/team/chat", json={"body": "agency-wide message"}, headers=auth_headers(token))
    client.post(f"/projects/{project}/chat", json={"body": "project-specific message"}, headers=auth_headers(token))

    agency_chat = client.get("/team/chat", headers=auth_headers(token)).json()
    project_chat = client.get(f"/projects/{project}/chat", headers=auth_headers(token)).json()

    assert any(m["body"] == "agency-wide message" for m in agency_chat)
    assert not any(m["body"] == "project-specific message" for m in agency_chat)
    assert any(m["body"] == "project-specific message" for m in project_chat)
    assert not any(m["body"] == "agency-wide message" for m in project_chat)


def test_team_chat_blocked_for_a_member_not_on_the_project():
    agency = make_agency("Agency")
    admin = make_user("admin@chataccesstest.dev")
    member = make_user("member@chataccesstest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    admin_token = login_and_select("admin@chataccesstest.dev", agency)
    member_token = login_and_select("member@chataccesstest.dev", agency)

    client.post(f"/projects/{project}/chat", json={"body": "hello"}, headers=auth_headers(admin_token))

    r = client.get(f"/projects/{project}/chat", headers=auth_headers(member_token))
    assert r.status_code == 403


def test_team_chat_message_notifies_other_project_members_not_the_author():
    agency = make_agency("Agency")
    admin = make_user("admin@chatnotiftest.dev")
    member = make_user("member@chatnotiftest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=admin))
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    admin_token = login_and_select("admin@chatnotiftest.dev", agency)
    member_token = login_and_select("member@chatnotiftest.dev", agency)

    client.post(f"/projects/{project}/chat", json={"body": "hey team"}, headers=auth_headers(admin_token))

    notifs = client.get("/notifications", headers=auth_headers(member_token)).json()
    assert any(n["type"] == "team_message_posted" for n in notifs)

    # The author never notifies themselves.
    own_notifs = client.get("/notifications", headers=auth_headers(admin_token)).json()
    assert not any(n["type"] == "team_message_posted" for n in own_notifs)


def test_team_chat_reaction_toggles_on_and_off():
    agency = make_agency("Agency")
    admin = make_user("admin@chatreacttest.dev")
    member = make_user("member@chatreacttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    admin_token = login_and_select("admin@chatreacttest.dev", agency)
    member_token = login_and_select("member@chatreacttest.dev", agency)

    r = client.post(f"/projects/{project}/chat", json={"body": "Standup notes for today"},
                     headers=auth_headers(admin_token))
    message_id = r.json()["id"]

    r = client.post(f"/team-chat/{message_id}/reactions", json={"emoji": "👍"}, headers=auth_headers(member_token))
    assert r.json()["status"] == "added"

    r = client.get(f"/projects/{project}/chat", headers=auth_headers(member_token))
    msg = next(m for m in r.json() if m["id"] == message_id)
    assert msg["reactions"] == [{"emoji": "👍", "count": 1, "reacted_by_me": True}]

    r = client.post(f"/team-chat/{message_id}/reactions", json={"emoji": "👍"}, headers=auth_headers(member_token))
    assert r.json()["status"] == "removed"
    r = client.get(f"/projects/{project}/chat", headers=auth_headers(member_token))
    msg = next(m for m in r.json() if m["id"] == message_id)
    assert msg["reactions"] == []


def test_team_chat_poll_create_and_vote():
    agency = make_agency("Agency")
    admin = make_user("admin@polltest.dev")
    member = make_user("member@polltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    admin_token = login_and_select("admin@polltest.dev", agency)
    member_token = login_and_select("member@polltest.dev", agency)

    r = client.post(f"/projects/{project}/chat/poll",
                     json={"question": "Lunch on Friday?", "options": ["Pizza", "Sushi", "Tacos"]},
                     headers=auth_headers(admin_token))
    assert r.status_code == 200
    poll_id = r.json()["poll_id"]

    r = client.get(f"/projects/{project}/chat", headers=auth_headers(admin_token))
    poll_msg = next(m for m in r.json() if m["poll"] and m["poll"]["id"] == poll_id)
    sushi_option = next(o for o in poll_msg["poll"]["options"] if o["text"] == "Sushi")

    r = client.post(f"/team-chat/polls/{poll_id}/vote", json={"option_id": sushi_option["id"]},
                     headers=auth_headers(member_token))
    assert r.status_code == 200

    r = client.get(f"/projects/{project}/chat", headers=auth_headers(member_token))
    poll_msg = next(m for m in r.json() if m["poll"] and m["poll"]["id"] == poll_id)
    sushi_option = next(o for o in poll_msg["poll"]["options"] if o["text"] == "Sushi")
    assert sushi_option["votes"] == 1
    assert poll_msg["poll"]["my_vote_option_id"] == sushi_option["id"]

    pizza_option = next(o for o in poll_msg["poll"]["options"] if o["text"] == "Pizza")
    client.post(f"/team-chat/polls/{poll_id}/vote", json={"option_id": pizza_option["id"]},
                headers=auth_headers(member_token))
    r = client.get(f"/projects/{project}/chat", headers=auth_headers(member_token))
    poll_msg = next(m for m in r.json() if m["poll"] and m["poll"]["id"] == poll_id)
    options_by_text = {o["text"]: o["votes"] for o in poll_msg["poll"]["options"]}
    assert options_by_text["Pizza"] == 1
    assert options_by_text["Sushi"] == 0


def test_poll_requires_at_least_two_options():
    agency = make_agency("Agency")
    admin = make_user("admin@polltest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    token = login_and_select("admin@polltest2.dev", agency)

    r = client.post(f"/projects/{project}/chat/poll", json={"question": "Bad poll", "options": ["Only one"]},
                     headers=auth_headers(token))
    assert r.status_code == 400


def test_direct_message_notifies_the_recipient():
    agency = make_agency("Agency")
    a = make_user("a@dmnotiftest.dev")
    b = make_user("b@dmnotiftest.dev")
    make_agency_membership(a, agency, role="agency_admin")
    make_agency_membership(b, agency, role="agency_member")
    a_token = login_and_select("a@dmnotiftest.dev", agency)
    b_token = login_and_select("b@dmnotiftest.dev", agency)

    client.post("/direct-messages", json={"recipient_user_id": b, "body": "you there?"},
                headers=auth_headers(a_token))

    notifs = client.get("/notifications", headers=auth_headers(b_token)).json()
    assert any(n["type"] == "direct_message_sent" for n in notifs)


def test_direct_message_thread_is_private_and_scoped_by_task():
    agency = make_agency("Agency")
    a = make_user("a@dmtest.dev")
    b = make_user("b@dmtest.dev")
    c = make_user("c@dmtest.dev")
    make_agency_membership(a, agency, role="agency_admin")
    make_agency_membership(b, agency, role="agency_member")
    make_agency_membership(c, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Some task")

    a_token = login_and_select("a@dmtest.dev", agency)
    b_token = login_and_select("b@dmtest.dev", agency)
    c_token = login_and_select("c@dmtest.dev", agency)

    client.post("/direct-messages", json={"recipient_user_id": b, "body": "hey, general chat"},
                headers=auth_headers(a_token))
    client.post("/direct-messages", json={"recipient_user_id": b, "body": "about this specific task",
                                            "task_id": task}, headers=auth_headers(a_token))

    r = client.get(f"/direct-messages/thread/{b}", headers=auth_headers(a_token))
    assert [m["body"] for m in r.json()] == ["hey, general chat"]

    r = client.get(f"/direct-messages/thread/{b}", params={"task_id": task}, headers=auth_headers(a_token))
    assert [m["body"] for m in r.json()] == ["about this specific task"]

    r = client.get(f"/direct-messages/thread/{a}", headers=auth_headers(c_token))
    assert r.json() == []


def test_direct_message_opening_thread_marks_unread_as_read():
    agency = make_agency("Agency")
    a = make_user("a@dmreadtest.dev")
    b = make_user("b@dmreadtest.dev")
    make_agency_membership(a, agency, role="agency_admin")
    make_agency_membership(b, agency, role="agency_member")
    a_token = login_and_select("a@dmreadtest.dev", agency)
    b_token = login_and_select("b@dmreadtest.dev", agency)

    client.post("/direct-messages", json={"recipient_user_id": b, "body": "unread message"},
                headers=auth_headers(a_token))

    r = client.get("/direct-messages/conversations", headers=auth_headers(b_token))
    convo = next(c for c in r.json() if c["other_user_id"] == a)
    assert convo["unread_count"] == 1

    client.get(f"/direct-messages/thread/{a}", headers=auth_headers(b_token))

    r = client.get("/direct-messages/conversations", headers=auth_headers(b_token))
    convo = next(c for c in r.json() if c["other_user_id"] == a)
    assert convo["unread_count"] == 0


def test_cannot_direct_message_someone_outside_the_agency():
    agency = make_agency("Agency")
    other_agency = make_agency("Other Agency")
    a = make_user("a@dmoutsidetest.dev")
    outsider = make_user("outsider@dmoutsidetest.dev")
    make_agency_membership(a, agency, role="agency_admin")
    make_agency_membership(outsider, other_agency, role="agency_admin")
    a_token = login_and_select("a@dmoutsidetest.dev", agency)

    r = client.post("/direct-messages", json={"recipient_user_id": outsider, "body": "hi"},
                     headers=auth_headers(a_token))
    assert r.status_code == 400


def test_direct_message_reaction_toggle():
    agency = make_agency("Agency")
    a = make_user("a@dmreacttest.dev")
    b = make_user("b@dmreacttest.dev")
    make_agency_membership(a, agency, role="agency_admin")
    make_agency_membership(b, agency, role="agency_member")
    a_token = login_and_select("a@dmreacttest.dev", agency)
    b_token = login_and_select("b@dmreacttest.dev", agency)

    r = client.post("/direct-messages", json={"recipient_user_id": b, "body": "funny message"},
                     headers=auth_headers(a_token))
    message_id = r.json()["id"]

    r = client.post(f"/direct-messages/{message_id}/reactions", params={"emoji": "😂"}, headers=auth_headers(b_token))
    assert r.json()["status"] == "added"

    r = client.get(f"/direct-messages/thread/{a}", headers=auth_headers(b_token))
    msg = next(m for m in r.json() if m["id"] == message_id)
    assert msg["reactions"] == [{"emoji": "😂", "count": 1, "reacted_by_me": True}]
