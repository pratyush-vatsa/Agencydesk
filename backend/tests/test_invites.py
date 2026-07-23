"""Edge case: resending an invite shouldn't duplicate it; double-accept shouldn't create two accounts."""
from .conftest import client, auth_headers, login_and_select, make_agency, make_user, make_agency_membership
from app import models


def test_resending_invite_does_not_create_duplicate_pending_invites():
    agency = make_agency("Agency")
    admin = make_user("admin@invitetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@invitetest.dev", agency)

    body = {"email": "newhire@invitetest.dev", "role": "agency_member"}
    r1 = client.post("/invites", json=body, headers=auth_headers(token))
    r2 = client.post("/invites", json=body, headers=auth_headers(token))  # "resend"
    assert r1.status_code == 200 and r2.status_code == 200
    # Same underlying invite row, just refreshed - not two separate invites.
    assert r1.json()["id"] == r2.json()["id"]


def test_accepting_same_invite_twice_does_not_create_two_accounts():
    agency = make_agency("Agency")
    admin = make_user("admin@invitetest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@invitetest2.dev", agency)

    r = client.post("/invites", json={"email": "newhire2@invitetest2.dev", "role": "agency_member"},
                     headers=auth_headers(token))
    invite_token = r.json()["token"]

    accept_body = {"token": invite_token, "name": "New Hire", "password": "password123"}
    r1 = client.post("/invites/accept", json=accept_body)
    r2 = client.post("/invites/accept", json=accept_body)  # double-click / retry

    assert r1.status_code == 200
    assert r2.status_code == 409  # second accept is rejected, not silently duplicated

    from .conftest import TestingSessionLocal
    d = TestingSessionLocal()
    count = d.query(models.User).filter(models.User.email == "newhire2@invitetest2.dev").count()
    d.close()
    assert count == 1


def test_accepting_invite_for_an_email_that_already_has_an_account_reuses_it():
    """Supports the same person accepting invites into a second agency without a second account."""
    agency_a = make_agency("Agency A")
    agency_b = make_agency("Agency B")
    admin_a = make_user("admin.a@invitetest3.dev")
    admin_b = make_user("admin.b@invitetest3.dev")
    make_agency_membership(admin_a, agency_a, role="agency_admin")
    make_agency_membership(admin_b, agency_b, role="agency_admin")

    existing_user_email = "veteran@invitetest3.dev"
    from .conftest import make_user as _mk
    _mk(existing_user_email)  # already has an account (e.g. from Agency A onboarding)

    token_b = login_and_select("admin.b@invitetest3.dev", agency_b)
    r = client.post("/invites", json={"email": existing_user_email, "role": "agency_member"},
                     headers=auth_headers(token_b))
    invite_token = r.json()["token"]

    r = client.post("/invites/accept",
                     json={"token": invite_token, "name": "Veteran", "password": "password123"})
    assert r.status_code == 200

    from .conftest import TestingSessionLocal
    d = TestingSessionLocal()
    count = d.query(models.User).filter(models.User.email == existing_user_email).count()
    memberships = d.query(models.AgencyMembership).join(
        models.User, models.AgencyMembership.user_id == models.User.id
    ).filter(models.User.email == existing_user_email).count()
    d.close()
    assert count == 1  # still just one identity
    assert memberships == 1  # only the new Agency B membership (they had none before)


def test_accepting_invite_for_existing_account_with_wrong_password_is_rejected():
    """The security fix: typing ANY password used to silently log you into
    someone else's existing account if their email happened to match an
    invite. Now it must be their real password, or it's rejected outright -
    never a login."""
    agency = make_agency("Agency")
    other_agency = make_agency("Other Agency")
    admin = make_user("admin@invitetest4.dev")
    make_agency_membership(admin, agency, role="agency_admin")

    existing_email = "target@invitetest4.dev"
    target_user = make_user(existing_email)  # password is "password123" via the test helper
    # This identity is genuinely in active use elsewhere - the password
    # check must stay a real security boundary, not treat this as dormant.
    make_agency_membership(target_user, other_agency, role="agency_member")

    token = login_and_select("admin@invitetest4.dev", agency)
    r = client.post("/invites", json={"email": existing_email, "role": "agency_member"},
                     headers=auth_headers(token))
    invite_token = r.json()["token"]

    r = client.post("/invites/accept",
                     json={"token": invite_token, "name": "Attacker", "password": "totally-wrong-password"})
    assert r.status_code == 409
    assert "sign in" in r.json()["detail"].lower()

    # And no membership was granted in the AGENCY THAT INVITED THEM from the
    # failed attempt (they still have their pre-existing membership in the
    # unrelated other_agency - that's the whole point of this test).
    from .conftest import TestingSessionLocal
    d = TestingSessionLocal()
    memberships = d.query(models.AgencyMembership).join(
        models.User, models.AgencyMembership.user_id == models.User.id
    ).filter(models.User.email == existing_email, models.AgencyMembership.agency_id == agency).count()
    d.close()
    assert memberships == 0
