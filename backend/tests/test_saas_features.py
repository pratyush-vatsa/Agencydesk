"""Sellable-SaaS features: self-serve signup, password reset, email
verification, 2FA, platform-level superadmin, billing seat limits, and
GDPR-style account export/deletion."""
import pyotp

from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, make_project, make_task,
    make_client_membership, db,
)
from app import models


def test_login_is_blocked_until_email_is_verified():
    """The actual reported gap: previously nothing checked
    email_verified_at at login at all - anyone could sign in immediately
    with an unverified email."""
    client.post("/signup", json={
        "agency_name": "Unverified Co", "name": "Founder", "email": "founder@unverifiedco.dev",
        "password": "password123", "accepted_tos": True,
    })

    r = client.post("/auth/login", json={"email": "founder@unverifiedco.dev", "password": "password123"})
    assert r.status_code == 403
    assert "verify your email" in r.json()["detail"].lower()

    d = db()
    user = d.query(models.User).filter(models.User.email == "founder@unverifiedco.dev").first()
    verify_token = (
        d.query(models.AuthToken)
        .filter(models.AuthToken.user_id == user.id, models.AuthToken.purpose == "email_verify")
        .first()
    )
    token_value = verify_token.token
    d.close()
    r = client.post("/auth/verify-email", json={"token": token_value})
    assert r.status_code == 200

    r = client.post("/auth/login", json={"email": "founder@unverifiedco.dev", "password": "password123"})
    assert r.status_code == 200


def test_wrong_password_still_reported_before_verification_status():
    """A wrong password on an unverified account should still just say
    'invalid credentials' - not leak that the email exists and is merely
    unverified to someone who doesn't actually know the password."""
    client.post("/signup", json={
        "agency_name": "Unverified Co 2", "name": "Founder", "email": "founder@unverifiedco2.dev",
        "password": "password123", "accepted_tos": True,
    })
    r = client.post("/auth/login", json={"email": "founder@unverifiedco2.dev", "password": "totally wrong"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid credentials"


def test_accepting_an_invite_automatically_satisfies_email_verification():
    """Receiving and clicking a real invite link is equivalent proof of
    email ownership to clicking a verification link - an invited person
    should be able to log in immediately, no separate verification step."""
    agency = make_agency("Auto Verify Agency")
    admin = make_user("admin@autoverifytest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@autoverifytest.dev", agency)

    r = client.post("/invites", json={"email": "newmember@autoverifytest.dev", "role": "agency_member"},
                     headers=auth_headers(admin_token))
    invite_token = r.json()["token"]
    client.post("/invites/accept", json={"token": invite_token, "name": "New Member", "password": "password123"})

    r = client.post("/auth/login", json={"email": "newmember@autoverifytest.dev", "password": "password123"})
    assert r.status_code == 200


def test_signup_seeds_starter_project_templates():
    r = client.post("/signup", json={
        "agency_name": "Templated Agency", "name": "Founder", "email": "founder@templatedagency.dev",
        "password": "password123", "accepted_tos": True,
    })
    agency_id = r.json()["agency_id"]
    login_token = r.json()["login_token"]

    d = db()
    contexts = client.get("/auth/contexts", headers=auth_headers(login_token)).json()["contexts"]
    d.close()
    session_token = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency_id},
                                 headers=auth_headers(login_token)).json()["access_token"]

    r = client.get("/project-templates", headers=auth_headers(session_token))
    names = {t["name"] for t in r.json()}
    assert names == {
        "Website Redesign", "Logo Design", "Brand Marketing Campaign", "Mobile App Development",
        "SEO Audit & Optimization", "Social Media Management (Monthly)", "Email Marketing Campaign",
        "E-commerce Store Launch", "Content Marketing / Blog Strategy", "Video Production",
    }
    assert all(t["task_count"] > 0 for t in r.json())


def test_self_serve_signup_creates_agency_and_first_admin():
    r = client.post("/signup", json={
        "agency_name": "Brand New Agency", "name": "Founder", "email": "founder@newagency.dev",
        "password": "password123", "accepted_tos": True,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["agency_name"] == "Brand New Agency"

    d = db()
    membership = (
        d.query(models.AgencyMembership)
        .join(models.User, models.AgencyMembership.user_id == models.User.id)
        .filter(models.User.email == "founder@newagency.dev")
        .first()
    )
    assert membership.role == models.AgencyRole.agency_admin
    d.close()


def test_signup_requires_accepting_tos():
    r = client.post("/signup", json={
        "agency_name": "No ToS Agency", "name": "Founder", "email": "notos@newagency.dev",
        "password": "password123", "accepted_tos": False,
    })
    assert r.status_code == 400


def test_signup_rejects_duplicate_email():
    client.post("/signup", json={
        "agency_name": "First", "name": "A", "email": "dupe@newagency.dev",
        "password": "password123", "accepted_tos": True,
    })
    r = client.post("/signup", json={
        "agency_name": "Second", "name": "B", "email": "dupe@newagency.dev",
        "password": "password123", "accepted_tos": True,
    })
    assert r.status_code == 409


def test_forgot_password_always_returns_generic_response():
    r1 = client.post("/auth/forgot-password", json={"email": "nonexistent@nowhere.dev"})
    r2 = client.post("/auth/forgot-password", json={"email": "admin@resettest.dev"})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json() == r2.json()


def test_password_reset_flow_end_to_end():
    make_user("reset@resettest.dev")
    client.post("/auth/forgot-password", json={"email": "reset@resettest.dev"})

    d = db()
    token_row = d.query(models.AuthToken).filter(
        models.AuthToken.purpose == "password_reset"
    ).order_by(models.AuthToken.created_at.desc()).first()
    token = token_row.token
    d.close()

    r = client.post("/auth/reset-password", json={"token": token, "new_password": "brand-new-password"})
    assert r.status_code == 200

    r = client.post("/auth/login", json={"email": "reset@resettest.dev", "password": "brand-new-password"})
    assert r.status_code == 200
    r = client.post("/auth/login", json={"email": "reset@resettest.dev", "password": "password123"})
    assert r.status_code == 401

    r = client.post("/auth/reset-password", json={"token": token, "new_password": "another-one"})
    assert r.status_code == 400


def test_email_verification_flow():
    r = client.post("/signup", json={
        "agency_name": "Verify Agency", "name": "Founder", "email": "verifyme@newagency.dev",
        "password": "password123", "accepted_tos": True,
    })
    login_token = r.json()["login_token"]

    d = db()
    user = d.query(models.User).filter(models.User.email == "verifyme@newagency.dev").first()
    assert user.email_verified_at is None
    token_row = d.query(models.AuthToken).filter(
        models.AuthToken.user_id == user.id, models.AuthToken.purpose == "email_verify"
    ).first()
    token = token_row.token
    d.close()

    r = client.post("/auth/verify-email", json={"token": token})
    assert r.status_code == 200

    d = db()
    user = d.query(models.User).filter(models.User.email == "verifyme@newagency.dev").first()
    assert user.email_verified_at is not None
    d.close()

    r = client.post("/auth/resend-verification", headers=auth_headers(login_token))
    assert r.status_code == 200
    assert r.json()["status"] == "already verified"


def test_2fa_setup_enable_and_login_challenge():
    agency = make_agency("2FA Agency")
    admin = make_user("admin@2fatest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    session_token = login_and_select("admin@2fatest.dev", agency)

    r = client.post("/auth/2fa/setup", headers=auth_headers(session_token))
    assert r.status_code == 200
    secret = r.json()["secret"]

    code = pyotp.TOTP(secret).now()
    r = client.post("/auth/2fa/enable", json={"code": code}, headers=auth_headers(session_token))
    assert r.status_code == 200

    r = client.post("/auth/login", json={"email": "admin@2fatest.dev", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["mfa_required"] is True
    mfa_token = r.json()["mfa_token"]

    r = client.post("/auth/login/verify-2fa", json={"mfa_token": mfa_token, "code": "000000"})
    assert r.status_code == 401

    fresh_code = pyotp.TOTP(secret).now()
    r = client.post("/auth/login/verify-2fa", json={"mfa_token": mfa_token, "code": fresh_code})
    assert r.status_code == 200
    assert len(r.json()["contexts"]) == 1


def test_session_reports_real_2fa_status_and_setup_refuses_to_regenerate_when_already_enabled():
    """The exact lockout bug that was reported: the frontend had no way to
    know 2FA was already enabled (it only tracked local state that reset
    on every page load), so a user could click "Set up 2FA" a second time
    and silently get a brand-new secret while their authenticator app still
    had the old one scanned in - enabled stayed True, but the code they
    typed from their real app could never match the new, un-scanned secret
    again. Two independent fixes, both proven here: the session now
    reports the real totp_enabled status, and /2fa/setup itself refuses to
    hand out a new secret once 2FA is already confirmed enabled."""
    agency = make_agency("Lockout Agency")
    admin = make_user("admin@lockouttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    session_token = login_and_select("admin@lockouttest.dev", agency)

    secret = client.post("/auth/2fa/setup", headers=auth_headers(session_token)).json()["secret"]
    client.post("/auth/2fa/enable", json={"code": pyotp.TOTP(secret).now()}, headers=auth_headers(session_token))

    # The session now correctly reports 2FA as enabled - this is what the
    # frontend uses instead of local-only state that used to reset.
    r = client.post("/auth/refresh-session", headers=auth_headers(session_token))
    assert r.json()["totp_enabled"] is True

    # Calling setup again (exactly what happened in the real bug report)
    # must NOT silently hand out a new secret while still enabled.
    r = client.post("/auth/2fa/setup", headers=auth_headers(session_token))
    assert r.status_code == 400

    # The ORIGINAL secret/code still works - nothing was overwritten.
    login_resp = client.post("/auth/login", json={"email": "admin@lockouttest.dev", "password": "password123"})
    mfa_token = login_resp.json()["mfa_token"]
    r = client.post("/auth/login/verify-2fa", json={"mfa_token": mfa_token, "code": pyotp.TOTP(secret).now()})
    assert r.status_code == 200


def test_2fa_disable_requires_correct_code():
    agency = make_agency("2FA Agency 2")
    admin = make_user("admin@2fatest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    session_token = login_and_select("admin@2fatest2.dev", agency)

    secret = client.post("/auth/2fa/setup", headers=auth_headers(session_token)).json()["secret"]
    client.post("/auth/2fa/enable", json={"code": pyotp.TOTP(secret).now()}, headers=auth_headers(session_token))

    r = client.post("/auth/2fa/disable", json={"code": "000000"}, headers=auth_headers(session_token))
    assert r.status_code == 400

    r = client.post("/auth/2fa/disable", json={"code": pyotp.TOTP(secret).now()}, headers=auth_headers(session_token))
    assert r.status_code == 200



def test_superadmin_can_list_and_suspend_agencies():
    agency = make_agency("Suspendable Agency")
    admin = make_user("admin@suspendtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")

    operator = make_user("operator@platform.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()

    r = client.post("/auth/login", json={"email": "operator@platform.dev", "password": "password123"})
    login_token = r.json()["login_token"]
    r = client.post("/platform/session", headers=auth_headers(login_token))
    assert r.status_code == 200
    platform_token = r.json()["platform_token"]

    r = client.get("/platform/agencies", headers=auth_headers(platform_token))
    assert r.status_code == 200
    assert any(a["id"] == agency for a in r.json())

    r = client.post(f"/platform/agencies/{agency}/suspend", json={"reason": "non-payment"},
                     headers=auth_headers(platform_token))
    assert r.status_code == 200

    admin_login = client.post("/auth/login", json={"email": "admin@suspendtest.dev", "password": "password123"})
    assert admin_login.json()["contexts"] == []

    r = client.get("/platform/stats", headers=auth_headers(platform_token))
    assert r.status_code == 200
    assert r.json()["suspended_agencies"] >= 1


def test_superadmin_can_use_their_own_agency_session_token_for_platform_endpoints():
    """The one-click 'jump to platform mode' path: no separate token
    exchange needed if you're already signed into your own agency AND
    happen to be a superadmin."""
    agency = make_agency("Dual Role Agency")
    superadmin = make_user("dualrole@platformtest.dev")
    make_agency_membership(superadmin, agency, role="agency_admin")
    d = db()
    d.query(models.User).filter(models.User.id == superadmin).update({"is_superadmin": True})
    d.commit()
    d.close()

    session_token = login_and_select("dualrole@platformtest.dev", agency)
    r = client.get("/platform/agencies", headers=auth_headers(session_token))
    assert r.status_code == 200


def test_regular_admin_cannot_reach_platform_endpoints():
    agency = make_agency("Regular Agency 2")
    admin = make_user("admin@notplatform2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    session_token = login_and_select("admin@notplatform2.dev", agency)

    r = client.get("/platform/agencies", headers=auth_headers(session_token))
    assert r.status_code == 403  # right token type, but not actually a superadmin


def test_regular_admin_cannot_get_a_platform_token():
    agency = make_agency("Not Superadmin Agency")
    admin = make_user("admin@notsuper.dev")
    make_agency_membership(admin, agency, role="agency_admin")

    r = client.post("/auth/login", json={"email": "admin@notsuper.dev", "password": "password123"})
    login_token = r.json()["login_token"]
    r = client.post("/platform/session", headers=auth_headers(login_token))
    assert r.status_code == 403


def test_login_response_exposes_is_superadmin_flag():
    agency = make_agency("Flag Agency")
    regular = make_user("regular@flagtest.dev")
    superadmin = make_user("super@flagtest.dev")
    make_agency_membership(regular, agency, role="agency_admin")
    make_agency_membership(superadmin, agency, role="agency_admin")
    d = db()
    d.query(models.User).filter(models.User.id == superadmin).update({"is_superadmin": True})
    d.commit()
    d.close()

    r = client.post("/auth/login", json={"email": "regular@flagtest.dev", "password": "password123"})
    assert r.json()["is_superadmin"] is False

    r = client.post("/auth/login", json={"email": "super@flagtest.dev", "password": "password123"})
    assert r.json()["is_superadmin"] is True

    # A superadmin who ALSO has a normal agency can select that context
    # normally, and the resulting session still carries the flag - the
    # frontend uses this to offer a "Platform Admin" link without forcing a
    # separate login flow just because someone is superadmin AND an
    # ordinary agency admin somewhere.
    session_token = login_and_select("super@flagtest.dev", agency)
    r = client.get("/team/members", headers=auth_headers(session_token))
    assert r.status_code == 200  # still works as a normal agency session


def test_platform_agency_detail_returns_members_clients_and_projects():
    agency = make_agency("Detail Agency")
    admin = make_user("admin@detailtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency, "Detail Client")
    make_project(agency, client_co, name="Detail Project")

    operator = make_user("operator@detailtest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()
    login_token = client.post("/auth/login", json={"email": "operator@detailtest.dev", "password": "password123"}).json()["login_token"]
    platform_token = client.post("/platform/session", headers=auth_headers(login_token)).json()["platform_token"]

    r = client.get(f"/platform/agencies/{agency}", headers=auth_headers(platform_token))
    assert r.status_code == 200
    body = r.json()
    assert any(m["email"] == "admin@detailtest.dev" for m in body["members"])
    assert any(c["name"] == "Detail Client" for c in body["clients"])
    assert any(p["name"] == "Detail Project" for p in body["projects"])


def test_platform_agency_detail_includes_scoped_billing_history_not_raw_stripe_id():
    agency = make_agency("Billing Detail Agency")
    admin = make_user("admin@billingdetailtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    operator = make_user("operator@billingdetailtest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.query(models.Agency).filter(models.Agency.id == agency).update({"stripe_customer_id": "cus_secretlookingid"})
    d.commit()
    d.close()
    login_token = client.post("/auth/login", json={"email": "operator@billingdetailtest.dev",
                                                     "password": "password123"}).json()["login_token"]
    platform_token = client.post("/platform/session", headers=auth_headers(login_token)).json()["platform_token"]

    client.patch(f"/platform/agencies/{agency}/plan", json={"plan": "pro", "seat_limit": 15},
                 headers=auth_headers(platform_token))

    r = client.get(f"/platform/agencies/{agency}", headers=auth_headers(platform_token))
    body = r.json()
    assert "stripe_customer_id" not in body  # raw Stripe ID never exposed
    assert body["stripe_connected"] is True  # boolean summary instead
    assert len(body["billing_history"]) == 1
    assert body["billing_history"][0]["plan"] == "pro"
    assert body["billing_history"][0]["payment_id"].startswith("RCPT-")


def test_platform_can_permanently_delete_an_agency():
    agency = make_agency("Doomed Agency")
    admin = make_user("admin@doomedtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency, "Doomed Client")
    project = make_project(agency, client_co, name="Doomed Project")
    make_task(agency, project, title="Doomed Task")

    operator = make_user("operator@doomedtest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()
    login_token = client.post("/auth/login", json={"email": "operator@doomedtest.dev",
                                                     "password": "password123"}).json()["login_token"]
    platform_token = client.post("/platform/session", headers=auth_headers(login_token)).json()["platform_token"]

    r = client.delete(f"/platform/agencies/{agency}", headers=auth_headers(platform_token))
    assert r.status_code == 200
    assert r.json()["status"] == "permanently deleted"

    d = db()
    assert d.query(models.Agency).get(agency) is None
    assert d.query(models.Project).filter(models.Project.agency_id == agency).count() == 0
    assert d.query(models.Task).filter(models.Task.agency_id == agency).count() == 0
    assert d.query(models.Client).filter(models.Client.agency_id == agency).count() == 0
    assert d.query(models.AgencyMembership).filter(models.AgencyMembership.agency_id == agency).count() == 0
    d.close()

    # The old admin's login for this agency is simply gone - not an error,
    # just nothing left to select.
    r = client.post("/auth/login", json={"email": "admin@doomedtest.dev", "password": "password123"})
    assert r.json()["contexts"] == []


def test_platform_can_manually_override_plan_and_seat_limit():
    agency = make_agency("Override Agency")
    admin = make_user("admin@overridetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")

    operator = make_user("operator@overridetest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()
    login_token = client.post("/auth/login", json={"email": "operator@overridetest.dev", "password": "password123"}).json()["login_token"]
    platform_token = client.post("/platform/session", headers=auth_headers(login_token)).json()["platform_token"]

    r = client.patch(f"/platform/agencies/{agency}/plan", json={"plan": "pro", "seat_limit": 50},
                      headers=auth_headers(platform_token))
    assert r.status_code == 200
    assert r.json() == {"status": "updated", "plan": "pro", "seat_limit": 50}

    d = db()
    updated = d.query(models.Agency).get(agency)
    assert updated.plan == "pro" and updated.seat_limit == 50
    d.close()


def test_free_plan_seat_limit_blocks_further_invites():
    agency = make_agency("Small Agency")
    admin = make_user("admin@seattest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    d = db()
    d.query(models.Agency).filter(models.Agency.id == agency).update({"seat_limit": 1})
    d.commit()
    d.close()

    admin_token = login_and_select("admin@seattest.dev", agency)
    r = client.post("/invites", json={"email": "toomany@seattest.dev", "role": "agency_member"},
                     headers=auth_headers(admin_token))
    assert r.status_code == 402


def test_billing_status_reports_plan_and_seats():
    agency = make_agency("Billing Agency")
    admin = make_user("admin@billingtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@billingtest.dev", agency)

    r = client.get("/billing/status", headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()["plan"] == "free"
    assert r.json()["seats_used"] == 1
    assert r.json()["billing_configured"] is False


def test_checkout_returns_not_implemented_without_stripe_configured():
    agency = make_agency("Checkout Agency")
    admin = make_user("admin@checkouttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@checkouttest.dev", agency)

    r = client.post("/billing/checkout", json={"plan": "pro"}, headers=auth_headers(admin_token))
    assert r.status_code == 501


def test_export_returns_only_my_own_data():
    agency = make_agency("Export Agency")
    admin = make_user("admin@exporttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@exporttest.dev", agency)

    r = client.get("/account/export", headers=auth_headers(admin_token))
    assert r.status_code == 200
    assert r.json()["profile"]["email"] == "admin@exporttest.dev"


def test_agency_member_self_delete_removes_their_recurring_task_assignments():
    """A real gap found during re-verification: the person could still
    delete their own account, and the recurring task they were assigned to
    would keep pointing at them forever - a dangling reference on a live,
    still-firing recurring series."""
    agency = make_agency("Recur Cleanup Agency")
    admin = make_user("admin@recurcleanuptest.dev")
    member = make_user("member@recurcleanuptest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    admin_token = login_and_select("admin@recurcleanuptest.dev", agency)

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly sync", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": member,
    }, headers=auth_headers(admin_token))
    template_id = r.json()["id"]
    current_task_id = r.json()["current_task_id"]

    member_token = login_and_select("member@recurcleanuptest.dev", agency)
    client.post("/account/delete", json={"password": "password123"}, headers=auth_headers(member_token))

    r = client.get("/recurring-tasks", headers=auth_headers(admin_token))
    assert not any(rt["id"] == template_id for rt in r.json())

    d = db()
    assert d.query(models.RecurringTaskTemplate).filter(models.RecurringTaskTemplate.id == template_id).first() is None
    # The current task instance survives, just detached.
    task = d.query(models.Task).filter(models.Task.id == current_task_id).first()
    assert task is not None
    assert task.recurring_template_id is None
    d.close()


def test_admin_removing_a_member_also_removes_their_recurring_task_assignments():
    agency = make_agency("Recur Cleanup Agency 2")
    admin = make_user("admin@recurcleanuptest2.dev")
    member = make_user("member@recurcleanuptest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()
    admin_token = login_and_select("admin@recurcleanuptest2.dev", agency)

    r = client.post("/recurring-tasks", json={
        "project_id": project, "title": "Weekly sync", "frequency": "weekly", "day_of_week": 0,
        "assignee_user_id": member,
    }, headers=auth_headers(admin_token))
    template_id = r.json()["id"]

    client.delete(f"/projects/agency-members/{member}", headers=auth_headers(admin_token))

    r = client.get("/recurring-tasks", headers=auth_headers(admin_token))
    assert not any(rt["id"] == template_id for rt in r.json())


def test_agency_member_self_delete_unassigns_and_notifies_admin():
    agency = make_agency("Member Self Delete Agency")
    admin = make_user("admin@memberselfdeltest.dev")
    member = make_user("member@memberselfdeltest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    task = make_task(agency, project, title="Member's task", assignee_user_id=member)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    member_token = login_and_select("member@memberselfdeltest.dev", agency)
    r = client.post("/account/delete", json={"password": "password123"}, headers=auth_headers(member_token))
    assert r.status_code == 200

    d = db()
    task_row = d.query(models.Task).get(task)
    assert task_row.assignee_user_id is None
    membership = d.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == member, models.AgencyMembership.agency_id == agency).first()
    assert membership.status == models.MembershipStatus.removed
    assignment_count = d.query(models.ProjectAssignment).filter(
        models.ProjectAssignment.user_id == member).count()
    assert assignment_count == 0
    d.close()

    admin_token = login_and_select("admin@memberselfdeltest.dev", agency)
    notifs = client.get("/notifications", headers=auth_headers(admin_token)).json()
    assert any(n["type"] == "member_deleted_own_account" for n in notifs)


def test_agency_admin_self_delete_with_other_admins_just_removes_that_admin():
    agency = make_agency("Multi Admin Agency")
    admin1 = make_user("admin1@multiadmintest.dev")
    admin2 = make_user("admin2@multiadmintest.dev")
    make_agency_membership(admin1, agency, role="agency_admin")
    make_agency_membership(admin2, agency, role="agency_admin")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co, name="Should Survive Project")

    admin1_token = login_and_select("admin1@multiadmintest.dev", agency)
    r = client.post("/account/delete", json={"password": "password123"}, headers=auth_headers(admin1_token))
    assert r.status_code == 200

    d = db()
    membership = d.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == admin1, models.AgencyMembership.agency_id == agency).first()
    assert membership.status == models.MembershipStatus.removed
    # The project and the OTHER admin survive - there was still leadership left.
    assert d.query(models.Project).get(project) is not None
    other_admin_membership = d.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == admin2, models.AgencyMembership.agency_id == agency).first()
    assert other_admin_membership.status != models.MembershipStatus.removed
    d.close()


def test_last_admin_self_delete_wipes_chat_and_notification_history():
    agency = make_agency("Chat Wipe Agency")
    admin = make_user("admin@chatwipetest.dev")
    member = make_user("member@chatwipetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency)
    project = make_project(agency, client_co)
    d = db()
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=admin))
    d.add(models.ProjectAssignment(agency_id=agency, project_id=project, user_id=member))
    d.commit()
    d.close()

    admin_token = login_and_select("admin@chatwipetest.dev", agency)
    client.post(f"/projects/{project}/chat", json={"body": "team chat message"}, headers=auth_headers(admin_token))
    client.post("/direct-messages", json={"recipient_user_id": member, "body": "dm message"},
                headers=auth_headers(admin_token))

    r = client.post("/account/delete", json={"password": "password123"}, headers=auth_headers(admin_token))
    assert r.status_code == 200

    d = db()
    assert d.query(models.TeamMessage).filter(models.TeamMessage.agency_id == agency).count() == 0
    assert d.query(models.DirectMessage).filter(models.DirectMessage.agency_id == agency).count() == 0
    # The only notification left standing is the fresh "agency closed" one
    # created AFTER the wipe - not any of the pre-closure chat history.
    remaining = d.query(models.Notification).filter(models.Notification.agency_id == agency).all()
    assert all(n.type == "agency_closed" for n in remaining)
    d.close()


def test_last_admin_self_delete_closes_agency_but_keeps_clients():
    agency = make_agency("Last Admin Agency")
    admin = make_user("admin@lastadmintest.dev")
    member = make_user("member@lastadmintest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency, "Surviving Client Co")
    project = make_project(agency, client_co, name="Doomed By Closure")
    client_contact = make_user("contact@lastadmintest.dev")
    make_client_membership(client_contact, client_co, agency)

    admin_token = login_and_select("admin@lastadmintest.dev", agency)
    r = client.post("/account/delete", json={"password": "password123"}, headers=auth_headers(admin_token))
    assert r.status_code == 200

    d = db()
    # The project is gone...
    assert d.query(models.Project).get(project) is None
    # ...but the client itself survives.
    client_row = d.query(models.Client).get(client_co)
    assert client_row is not None
    assert client_row.name == "Surviving Client Co"
    # The remaining member's access is revoked too.
    member_membership = d.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == member, models.AgencyMembership.agency_id == agency).first()
    assert member_membership.status == models.MembershipStatus.removed
    d.close()

    # The member can no longer select this agency context.
    r = client.post("/auth/login", json={"email": "member@lastadmintest.dev", "password": "password123"})
    login_token = r.json()["login_token"]
    r = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency},
                     headers=auth_headers(login_token))
    assert r.status_code == 403

    # The client contact is notified, and can still sign in (client access is preserved).
    client_token = login_and_select("contact@lastadmintest.dev", agency, kind="client", client_id=client_co)
    notifs = client.get("/notifications", headers=auth_headers(client_token)).json()
    assert any(n["type"] == "agency_closed" for n in notifs)


def test_client_deleting_account_notifies_agency_staff():
    agency = make_agency("Client Delete Notify Agency")
    admin = make_user("admin@clientdeletetest.dev")
    member = make_user("member@clientdeletetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    client_co = make_client_company(agency, "Deleting Client Co")
    client_contact = make_user("contact@clientdeletetest.dev")
    make_client_membership(client_contact, client_co, agency)

    client_token = login_and_select("contact@clientdeletetest.dev", agency, kind="client", client_id=client_co)
    r = client.post("/account/delete", json={"password": "password123"}, headers=auth_headers(client_token))
    assert r.status_code == 200

    admin_token = login_and_select("admin@clientdeletetest.dev", agency)
    member_token = login_and_select("member@clientdeletetest.dev", agency)
    for token in (admin_token, member_token):
        notifs = client.get("/notifications", headers=auth_headers(token)).json()
        assert any(n["type"] == "client_account_deleted" for n in notifs)


def test_account_deletion_scrubs_pii_and_blocks_future_login():
    agency = make_agency("Delete Agency")
    admin = make_user("admin@deletetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    session_token = login_and_select("admin@deletetest.dev", agency)

    r = client.post("/account/delete", json={"password": "wrong-password"}, headers=auth_headers(session_token))
    assert r.status_code == 401

    r = client.post("/account/delete", json={"password": "password123"}, headers=auth_headers(session_token))
    assert r.status_code == 200

    r = client.post("/auth/login", json={"email": "admin@deletetest.dev", "password": "password123"})
    assert r.status_code == 401

    d = db()
    user = d.query(models.User).get(admin)
    assert user.name == "Deleted User"
    assert user.deleted_at is not None
    membership = d.query(models.AgencyMembership).filter(models.AgencyMembership.user_id == admin).first()
    assert membership.status == models.MembershipStatus.removed
    d.close()
