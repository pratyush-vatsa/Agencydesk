"""Edge case: same email is a client contact for two different agencies, different roles."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_client_membership,
    make_project, make_task,
)


def test_same_email_can_be_client_in_one_agency_and_staff_in_another():
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")

    shared = make_user("shared@identitytest.dev")
    make_agency_membership(shared, agency_a, role="agency_member")  # staff in A

    client_b = make_client_company(agency_b, "Client at B")
    make_client_membership(shared, client_b, agency_b)  # client contact in B

    # Logging in surfaces BOTH contexts for the one identity.
    r = client.post("/auth/login", json={"email": "shared@identitytest.dev", "password": "password123"})
    assert r.status_code == 200
    contexts = r.json()["contexts"]
    assert len(contexts) == 2
    kinds = sorted(c["kind"] for c in contexts)
    assert kinds == ["agency", "client"]

    # Selecting the "agency" context in Agency A gives agency_member powers there...
    token_a = login_and_select("shared@identitytest.dev", agency_a, kind="agency")
    r = client.get("/projects", headers=auth_headers(token_a))
    assert r.status_code == 200  # allowed as agency staff

    # ...and selecting the "client" context in Agency B gives only client powers there,
    # scoped to Client B, with zero visibility into Agency A.
    token_b = login_and_select("shared@identitytest.dev", agency_b, kind="client", client_id=client_b)
    project_b = make_project(agency_b, client_b)
    r = client.get(f"/projects/{project_b}/tasks", headers=auth_headers(token_b))
    assert r.status_code == 200

    # A session token minted for the client context can't be reused to act as
    # staff, even in the same agency - each token is locked to one role.
    r = client.post(f"/projects/{project_b}/tasks", json={"title": "x"}, headers=auth_headers(token_b))
    assert r.status_code == 403


def test_selecting_a_context_the_user_does_not_actually_hold_is_rejected():
    """The client can't just echo back an arbitrary agency_id to select-context."""
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    make_user("loner@identitytest.dev")  # no memberships anywhere

    r = client.post("/auth/login", json={"email": "loner@identitytest.dev", "password": "password123"})
    login_token = r.json()["login_token"]

    r = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency_a},
                     headers=auth_headers(login_token))
    assert r.status_code == 403
