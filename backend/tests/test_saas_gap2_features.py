"""Domain-matched signup/invites, employee records, white-labeling, billing receipts."""
from .conftest import (
    client, auth_headers, login_and_select,
    make_agency, make_user, make_agency_membership, make_client_company, db,
)
from app import models


def test_signup_derives_email_domain_from_founder_email():
    r = client.post("/signup", json={
        "agency_name": "Example", "name": "Founder", "email": "founder@example.org",
        "password": "password123", "accepted_tos": True,
    })
    agency_id = r.json()["agency_id"]
    d = db()
    agency = d.query(models.Agency).get(agency_id)
    assert agency.email_domain == "example.org"
    d.close()


def test_account_details_shows_agency_signup_info_to_admin():
    """Item 19: an industry-standard 'Account Details' view - the admin
    should see their agency's own signup details, which previously only
    the platform superadmin could see anywhere."""
    r = client.post("/signup", json={
        "agency_name": "Account Details Co", "name": "Founder", "email": "founder@accountdetailstest.dev",
        "password": "password123", "accepted_tos": True,
        "industry": "Design", "company_size": "1-10", "website": "https://accountdetailstest.dev",
        "phone": "555-0155",
    })
    login_token = r.json()["login_token"]
    agency_id = r.json()["agency_id"]
    token = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency_id},
                         headers=auth_headers(login_token)).json()["access_token"]

    r = client.get("/account/details", headers=auth_headers(token))
    body = r.json()
    assert body["name"] == "Founder"
    assert body["email"] == "founder@accountdetailstest.dev"
    assert body["agency"]["industry"] == "Design"
    assert body["agency"]["email_domain"] == "accountdetailstest.dev"


def test_account_details_shows_employee_record_to_member():
    agency = make_agency("Account Details Member Agency")
    admin = make_user("admin@accountdetailsmembertest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@accountdetailsmembertest.dev", agency)

    r = client.post("/invites", json={"email": "member@accountdetailsmembertest.dev", "role": "agency_member"},
                     headers=auth_headers(admin_token))
    invite_token = r.json()["token"]
    client.post("/invites/accept", json={"token": invite_token, "name": "Member", "password": "password123",
                                           "job_title": "Copywriter", "phone": "555-0166"})

    member_token = login_and_select("member@accountdetailsmembertest.dev", agency)
    r = client.get("/account/details", headers=auth_headers(member_token))
    body = r.json()
    assert body["employee_record"]["job_title"] == "Copywriter"
    assert body["employee_record"]["phone"] == "555-0166"


def test_account_details_shows_contact_and_company_info_to_client():
    agency = make_agency("Account Details Client Agency")
    admin = make_user("admin@accountdetailsclienttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    admin_token = login_and_select("admin@accountdetailsclienttest.dev", agency)

    r = client.post("/clients", json={"name": "Client Co", "website": "https://clientco.dev"},
                     headers=auth_headers(admin_token))
    client_co = r.json()["id"]
    r = client.post("/invites", json={"email": "contact@accountdetailsclienttest.dev", "role": "client_user",
                                        "client_id": client_co}, headers=auth_headers(admin_token))
    invite_token = r.json()["token"]
    client.post("/invites/accept", json={"token": invite_token, "name": "Contact", "password": "password123",
                                           "job_title": "Marketing Lead", "phone": "555-0177"})

    client_token = login_and_select("contact@accountdetailsclienttest.dev", agency, kind="client", client_id=client_co)
    r = client.get("/account/details", headers=auth_headers(client_token))
    body = r.json()
    assert body["client_contact"]["job_title"] == "Marketing Lead"
    assert body["company"]["name"] == "Client Co"
    assert body["company"]["website"] == "https://clientco.dev"


def test_signup_captures_extra_agency_details():
    r = client.post("/signup", json={
        "agency_name": "Detailed Agency", "name": "Founder", "email": "founder@detailedagency.dev",
        "password": "password123", "accepted_tos": True,
        "industry": "Marketing", "company_size": "11-50", "website": "https://detailedagency.dev",
        "phone": "555-0100",
    })
    agency_id = r.json()["agency_id"]
    d = db()
    agency = d.query(models.Agency).get(agency_id)
    assert agency.industry == "Marketing"
    assert agency.company_size == "11-50"
    assert agency.website == "https://detailedagency.dev"
    d.close()


def test_staff_invite_must_match_agency_domain():
    r = client.post("/signup", json={
        "agency_name": "Axxela Two", "name": "Founder", "email": "founder@axxelatwo.in",
        "password": "password123", "accepted_tos": True,
    })
    agency_id = r.json()["agency_id"]
    login_token = r.json()["login_token"]
    token = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency_id},
                         headers=auth_headers(login_token)).json()["access_token"]

    r = client.post("/invites", json={"email": "rohan@gmail.com", "role": "agency_member"},
                     headers=auth_headers(token))
    assert r.status_code == 400
    assert "domain" in r.json()["detail"].lower()

    r = client.post("/invites", json={"email": "rohan@axxelatwo.in", "role": "agency_member"},
                     headers=auth_headers(token))
    assert r.status_code == 200


def test_invite_preview_lets_the_acceptance_form_know_the_role_before_submitting():
    agency = make_agency("Preview Test Agency")
    admin = make_user("admin@previewtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    token = login_and_select("admin@previewtest.dev", agency)

    r = client.post("/invites", json={"email": "contact@previewtest.dev", "role": "client_user",
                                        "client_id": client_co}, headers=auth_headers(token))
    invite_token = r.json()["token"]

    r = client.get(f"/invites/preview/{invite_token}")
    assert r.status_code == 200
    assert r.json() == {"email": "contact@previewtest.dev", "role": "client_user"}


def test_invite_preview_404s_for_a_bogus_token():
    r = client.get("/invites/preview/not-a-real-token")
    assert r.status_code == 404


def test_client_contact_details_captured_at_invite_acceptance():
    """Item 22: clients get their own relevant fields (job title, phone)
    captured at acceptance, distinct from the staff employee-record
    fields which don't apply to someone who doesn't work at the agency."""
    agency = make_agency("Client Details Agency")
    admin = make_user("admin@clientdetailstest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    client_co = make_client_company(agency)
    token = login_and_select("admin@clientdetailstest.dev", agency)

    r = client.post("/invites", json={"email": "contact@clientdetailstest.dev", "role": "client_user",
                                        "client_id": client_co}, headers=auth_headers(token))
    invite_token = r.json()["token"]

    client.post("/invites/accept", json={
        "token": invite_token, "name": "Client Contact", "password": "password123",
        "job_title": "Marketing Director", "phone": "555-0188",
    })

    d = db()
    membership = d.query(models.ClientMembership).filter(
        models.ClientMembership.client_id == client_co).first()
    assert membership.job_title == "Marketing Director"
    assert membership.phone == "555-0188"
    d.close()


def test_client_invite_is_not_domain_restricted():
    r = client.post("/signup", json={
        "agency_name": "Axxela Three", "name": "Founder", "email": "founder@axxelathree.in",
        "password": "password123", "accepted_tos": True,
    })
    agency_id = r.json()["agency_id"]
    login_token = r.json()["login_token"]
    token = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency_id},
                         headers=auth_headers(login_token)).json()["access_token"]

    r = client.post("/clients", json={"name": "Some Client Co"}, headers=auth_headers(token))
    client_id = r.json()["id"]

    r = client.post("/invites", json={"email": "client-contact@totallyexternal.com", "role": "client_user",
                                        "client_id": client_id}, headers=auth_headers(token))
    assert r.status_code == 200


def test_invite_email_is_always_lowercased():
    agency = make_agency("Case Test Agency")
    admin = make_user("admin@casetest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@casetest.dev", agency)

    r = client.post("/invites", json={"email": "Rohan@CaseTest.dev", "role": "agency_member"},
                     headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["email"] == "rohan@casetest.dev"


def test_agencies_without_a_domain_are_not_restricted():
    agency = make_agency("No Domain Agency")
    admin = make_user("admin@nodomaintest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@nodomaintest.dev", agency)

    r = client.post("/invites", json={"email": "anyone@wherever.com", "role": "agency_member"},
                     headers=auth_headers(token))
    assert r.status_code == 200


def test_invite_acceptance_no_longer_accepts_employee_id_or_department():
    """Confirms the actual reported fix: employee_id/department are no
    longer settable at invite-acceptance time at all - only job_title and
    phone are, everything else is assigned later by an admin."""
    r = client.post("/signup", json={
        "agency_name": "No Early Employee Co", "name": "Founder", "email": "founder@noearlyemployee.dev",
        "password": "password123", "accepted_tos": True,
    })
    agency_id = r.json()["agency_id"]
    login_token = r.json()["login_token"]
    admin_token = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency_id},
                               headers=auth_headers(login_token)).json()["access_token"]

    r = client.post("/invites", json={"email": "rohan@noearlyemployee.dev", "role": "agency_member"},
                     headers=auth_headers(admin_token))
    invite_token = r.json()["token"]

    # Even if a client tried to send employee_id/department, the schema
    # simply has no field for it anymore - AcceptInviteRequest ignores
    # any extra keys rather than accepting them.
    client.post("/invites/accept", json={
        "token": invite_token, "name": "Rohan", "password": "password123",
        "employee_id": "EMP-999", "department": "Should Be Ignored",
    })

    r = client.get("/team/members", headers=auth_headers(admin_token))
    rohan = next(m for m in r.json() if m["name"] == "Rohan")
    assert rohan["employee_id"] is None
    assert rohan["department"] is None


def test_admin_assigns_employee_id_following_fixed_regex():
    agency = make_agency("Regex Test Agency")
    admin = make_user("admin@regextest.dev")
    member = make_user("member@regextest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    token = login_and_select("admin@regextest.dev", agency)

    r = client.patch(f"/team/members/{member}/employee-record",
                      json={"employee_id": "not-the-right-format"}, headers=auth_headers(token))
    assert r.status_code == 400

    r = client.patch(f"/team/members/{member}/employee-record",
                      json={"employee_id": "EMP-042", "department": "Engineering"}, headers=auth_headers(token))
    assert r.status_code == 200
    assert r.json()["employee_id"] == "EMP-042"

    r = client.get("/team/members", headers=auth_headers(token))
    updated = next(m for m in r.json() if m["user_id"] == member)
    assert updated["employee_id"] == "EMP-042"
    assert updated["department"] == "Engineering"


def test_employee_record_captured_at_invite_acceptance_and_visible_to_admin_and_self():
    r = client.post("/signup", json={
        "agency_name": "Employee Records Co", "name": "Founder", "email": "founder@employeerecords.dev",
        "password": "password123", "accepted_tos": True,
    })
    agency_id = r.json()["agency_id"]
    login_token = r.json()["login_token"]
    admin_token = client.post("/auth/select-context", json={"kind": "agency", "agency_id": agency_id},
                               headers=auth_headers(login_token)).json()["access_token"]

    r = client.post("/invites", json={"email": "rohan@employeerecords.dev", "role": "agency_member"},
                     headers=auth_headers(admin_token))
    invite_token = r.json()["token"]

    client.post("/invites/accept", json={
        "token": invite_token, "name": "Rohan", "password": "password123",
        "job_title": "Developer", "phone": "555-0199",
    })

    # Admin assigns the employee ID and department afterward, following
    # the fixed format - not something Rohan provided at signup.
    r = client.get("/team/members", headers=auth_headers(admin_token))
    rohan_id = next(m for m in r.json() if m["name"] == "Rohan")["user_id"]
    client.patch(f"/team/members/{rohan_id}/employee-record",
                 json={"employee_id": "EMP-042", "department": "Engineering"}, headers=auth_headers(admin_token))

    r = client.get("/team/members", headers=auth_headers(admin_token))
    rohan = next(m for m in r.json() if m["name"] == "Rohan")
    assert rohan["employee_id"] == "EMP-042"
    assert rohan["department"] == "Engineering"
    assert rohan["job_title"] == "Developer"

    rohan_token = login_and_select("rohan@employeerecords.dev", agency_id)
    r = client.get("/team/me", headers=auth_headers(rohan_token))
    assert r.json()["employee_id"] == "EMP-042"
    assert r.json()["job_title"] == "Developer"


def test_branding_defaults_to_agency_name_and_can_be_customized():
    agency = make_agency("Brand Test Agency")
    admin = make_user("admin@brandtest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    token = login_and_select("admin@brandtest.dev", agency)

    r = client.get("/agency/branding", headers=auth_headers(token))
    assert r.json() == {"brand_name": "Brand Test Agency", "logo_url": None}

    r = client.put("/agency/branding", json={"brand_name": "Totally Custom Brand"}, headers=auth_headers(token))
    assert r.json()["brand_name"] == "Totally Custom Brand"

    r = client.get("/agency/branding", headers=auth_headers(token))
    assert r.json()["brand_name"] == "Totally Custom Brand"


def test_non_admin_cannot_change_branding():
    agency = make_agency("Brand Test Agency 2")
    admin = make_user("admin@brandtest2.dev")
    member = make_user("member@brandtest2.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    make_agency_membership(member, agency, role="agency_member")
    member_token = login_and_select("member@brandtest2.dev", agency)

    r = client.put("/agency/branding", json={"brand_name": "Hacked"}, headers=auth_headers(member_token))
    assert r.status_code == 403


def test_stripe_webhook_checkout_completed_notifies_superadmins():
    """The exact reported gap: a real Stripe payment updated the agency's
    plan/seats/receipt correctly, but no superadmin ever heard about it -
    the only way to notice was to happen to check the Platform Admin
    dashboard. Mocks the webhook signature verification (which needs a
    real Stripe secret to test end-to-end) to simulate what a genuine
    checkout.session.completed event looks like."""
    from unittest.mock import patch

    agency = make_agency("Webhook Notify Agency")
    admin = make_user("admin@webhooknotifytest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    operator = make_user("operator@webhooknotifytest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()

    fake_event = {
        "type": "checkout.session.completed",
        "data": {"object": {
            "client_reference_id": agency, "metadata": {"plan": "pro"},
            "customer": "cus_fake", "subscription": "sub_fake", "amount_total": 4900,
        }},
    }

    with patch("app.routers.billing.construct_webhook_event", return_value=fake_event), \
         patch("app.routers.billing.send_payment_notification_to_superadmins") as mock_notify:
        r = client.post("/billing/webhook", headers={"stripe-signature": "fake"}, content=b"{}")
        assert r.status_code == 200

    assert mock_notify.called
    call_kwargs = mock_notify.call_args.kwargs
    assert "operator@webhooknotifytest.dev" in call_kwargs["to_emails"]
    assert call_kwargs["agency_name"] == "Webhook Notify Agency"
    assert call_kwargs["plan"] == "pro"

    d = db()
    updated_agency = d.query(models.Agency).get(agency)
    assert updated_agency.plan == "pro"
    d.close()


def test_manual_plan_override_creates_a_printable_receipt():
    agency = make_agency("Receipt Test Agency")
    admin = make_user("admin@receipttest.dev")
    make_agency_membership(admin, agency, role="agency_admin")
    operator = make_user("operator@receipttest.dev")
    d = db()
    d.query(models.User).filter(models.User.id == operator).update({"is_superadmin": True})
    d.commit()
    d.close()

    login_token = client.post("/auth/login", json={"email": "operator@receipttest.dev",
                                                     "password": "password123"}).json()["login_token"]
    platform_token = client.post("/platform/session", headers=auth_headers(login_token)).json()["platform_token"]
    client.patch(f"/platform/agencies/{agency}/plan", json={"plan": "pro", "seat_limit": 20},
                 headers=auth_headers(platform_token))

    admin_token = login_and_select("admin@receipttest.dev", agency)
    r = client.get("/billing/receipts", headers=auth_headers(admin_token))
    assert len(r.json()) == 1
    assert r.json()[0]["plan"] == "pro"
    assert r.json()[0]["source"] == "manual_override"
    assert r.json()[0]["receipt_number"].startswith("RCPT-")

    receipt_id = r.json()[0]["id"]
    r = client.get(f"/billing/receipts/{receipt_id}", headers=auth_headers(admin_token))
    assert r.json()["agency_name"] == "Receipt Test Agency"
