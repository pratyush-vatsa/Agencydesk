"""
Real invite emails via SMTP.

This works with ANY standard SMTP provider - Gmail (with an App Password),
a transactional service like Resend/Postmark/SendGrid's SMTP endpoint, or a
sandbox catcher like Mailtrap for local testing without touching a real
inbox. Configure via environment variables (see backend/.env.example):

    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, FROM_EMAIL, FROM_NAME
    APP_BASE_URL   (the frontend origin used to build the accept-invite link)

Optionally, different email types can send from different addresses
under the same verified domain (no extra DNS/provider setup needed - just
a different local part of a domain you've already verified):

    FROM_EMAIL_INVITES  (invites - defaults to FROM_EMAIL if unset)
    FROM_EMAIL_SUPPORT  (password resets - defaults to FROM_EMAIL if unset)
    FROM_EMAIL_NOREPLY  (verification, system alerts - defaults to FROM_EMAIL if unset)

If SMTP_HOST isn't set, we don't fail the request - invites still work,
the link just isn't emailed (this is what "unconfigured" looks like out of
the box, e.g. right after cloning the repo before you've set up SMTP). The
API response tells the caller which happened (`email_sent: true/false`) so
the UI can show the right message instead of guessing.
"""
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SMTP_HOST = os.environ.get("SMTP_HOST")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD")
FROM_EMAIL = os.environ.get("FROM_EMAIL", SMTP_USER or "no-reply@agencydesk.local")
FROM_NAME = os.environ.get("FROM_NAME", "AgencyDesk")
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5173")

# Different kinds of email can send from different addresses under the
# same verified domain - no extra DNS/provider setup needed, since it's
# still the same domain the provider already verified, just a different
# local part. Each one falls back to the single FROM_EMAIL if you haven't
# set the more specific ones, so existing simple configs keep working
# unchanged.
FROM_EMAIL_INVITES = os.environ.get("FROM_EMAIL_INVITES", FROM_EMAIL)
FROM_EMAIL_SUPPORT = os.environ.get("FROM_EMAIL_SUPPORT", FROM_EMAIL)
FROM_EMAIL_NOREPLY = os.environ.get("FROM_EMAIL_NOREPLY", FROM_EMAIL)


def is_email_configured() -> bool:
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD)


def build_invite_link(token: str) -> str:
    return f"{APP_BASE_URL}/accept-invite?token={token}"


def send_invite_email(*, to_email: str, agency_name: str, role: str, token: str) -> bool:
    """Returns True if an email was actually sent, False if SMTP isn't
    configured (caller should fall back to showing the link in the UI)."""
    link = build_invite_link(token)
    role_label = role.replace("_", " ")
    is_client = role == "client_user"

    subject = f"You're invited to {agency_name} on AgencyDesk"

    intro = (
        f"{agency_name} has invited you to their client portal on AgencyDesk, where you'll be "
        f"able to track progress, comment, and review files for your projects with them."
        if is_client else
        f"You've been added to {agency_name}'s team on AgencyDesk as {'an' if role_label[0] in 'aeiou' else 'a'} {role_label}."
    )

    text_body = (
        f"You're invited to {agency_name} on AgencyDesk\n\n"
        f"{intro}\n\n"
        f"Accept your invite and set a password here:\n{link}\n\n"
        f"If you weren't expecting this, you can safely ignore this email."
    )

    if not is_email_configured():
        print(f"[email:not-configured] Would send invite to {to_email} -> {link}")
        return False

    role_badge_color = "#1F6F6B" if not is_client else "#B9822A"
    html_body = f"""\
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#F2F4F2;font-family:-apple-system,'Segoe UI',Inter,Arial,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F2F4F2;padding:32px 16px;">
    <tr><td align="center">
      <table role="presentation" width="480" cellpadding="0" cellspacing="0"
             style="background:#ffffff;border-radius:16px;overflow:hidden;max-width:480px;width:100%;">
        <tr>
          <td style="background:linear-gradient(135deg,#0F3230,#1F6F6B);padding:32px 36px;">
            <table role="presentation" cellpadding="0" cellspacing="0"><tr>
              <td style="width:26px;height:26px;background:#1F6F6B;border-radius:7px;"></td>
              <td style="padding-left:10px;color:#ffffff;font-size:18px;font-weight:700;">AgencyDesk</td>
            </tr></table>
          </td>
        </tr>
        <tr>
          <td style="padding:36px;">
            <div style="display:inline-block;background:{role_badge_color}1A;color:{role_badge_color};
                        font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.04em;
                        padding:4px 10px;border-radius:999px;margin-bottom:16px;">
              {'Client invite' if is_client else 'Team invite'}
            </div>
            <h1 style="font-size:21px;color:#14181A;margin:0 0 14px;line-height:1.35;">
              You're invited to {agency_name}
            </h1>
            <p style="font-size:14.5px;color:#3A413D;line-height:1.6;margin:0 0 26px;">
              {intro}
            </p>
            <table role="presentation" cellpadding="0" cellspacing="0"><tr>
              <td style="background:#1F6F6B;border-radius:8px;">
                <a href="{link}"
                   style="display:inline-block;padding:12px 22px;color:#ffffff;text-decoration:none;
                          font-weight:600;font-size:14px;">
                  Accept invite &amp; set your password
                </a>
              </td>
            </tr></table>
            <p style="font-size:12px;color:#8A928D;margin:26px 0 0;line-height:1.6;">
              Or paste this link into your browser:<br>
              <span style="color:#1F6F6B;word-break:break-all;">{link}</span>
            </p>
          </td>
        </tr>
        <tr>
          <td style="padding:18px 36px;background:#F7F8F6;border-top:1px solid #E4E7E3;">
            <p style="font-size:11.5px;color:#8A928D;margin:0;">
              Sent by {agency_name} via AgencyDesk. If you weren't expecting this invite,
              you can safely ignore this email.
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>
"""

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{FROM_NAME} <{FROM_EMAIL_INVITES}>"
    msg["To"] = to_email
    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(FROM_EMAIL_INVITES, [to_email], msg.as_string())
        return True
    except Exception as e:
        # Don't let a flaky mail server break invite creation - the invite
        # row and link still exist and can be resent or copied manually.
        print(f"[email:error] Failed to send invite to {to_email}: {e}")
        return False


def _send_simple(to_email: str, subject: str, heading: str, body_html: str, cta_label: str, cta_link: str,
                  from_email: str = None) -> bool:
    """Shared template for the smaller transactional emails (password
    reset, email verification) - same header/CTA-button visual language as
    the invite email, just a shorter body. Each caller passes its own
    appropriate from_email (support@, noreply@, etc.) - defaults to
    FROM_EMAIL_NOREPLY if a caller doesn't specify."""
    from_email = from_email or FROM_EMAIL_NOREPLY
    if not is_email_configured():
        print(f"[email:not-configured] Would send '{subject}' to {to_email} -> {cta_link}")
        return False

    text_body = f"{heading}\n\n{cta_label}: {cta_link}\n\nIf you didn't request this, you can safely ignore this email."
    html_body = f"""\
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#F2F4F2;font-family:-apple-system,'Segoe UI',Inter,Arial,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F2F4F2;padding:32px 16px;">
    <tr><td align="center">
      <table role="presentation" width="480" cellpadding="0" cellspacing="0"
             style="background:#ffffff;border-radius:16px;overflow:hidden;max-width:480px;width:100%;">
        <tr>
          <td style="background:linear-gradient(135deg,#0F3230,#1F6F6B);padding:28px 36px;">
            <span style="color:#ffffff;font-size:18px;font-weight:700;">AgencyDesk</span>
          </td>
        </tr>
        <tr>
          <td style="padding:36px;">
            <h1 style="font-size:20px;color:#14181A;margin:0 0 14px;">{heading}</h1>
            <p style="font-size:14.5px;color:#3A413D;line-height:1.6;margin:0 0 26px;">{body_html}</p>
            <table role="presentation" cellpadding="0" cellspacing="0"><tr>
              <td style="background:#1F6F6B;border-radius:8px;">
                <a href="{cta_link}" style="display:inline-block;padding:12px 22px;color:#ffffff;
                   text-decoration:none;font-weight:600;font-size:14px;">{cta_label}</a>
              </td>
            </tr></table>
            <p style="font-size:12px;color:#8A928D;margin:26px 0 0;">
              Or paste this link into your browser:<br><span style="color:#1F6F6B;word-break:break-all;">{cta_link}</span>
            </p>
          </td>
        </tr>
        <tr>
          <td style="padding:18px 36px;background:#F7F8F6;border-top:1px solid #E4E7E3;">
            <p style="font-size:11.5px;color:#8A928D;margin:0;">If you didn't request this, you can safely ignore this email.</p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>
"""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{FROM_NAME} <{from_email}>"
    msg["To"] = to_email
    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(from_email, [to_email], msg.as_string())
        return True
    except Exception as e:
        print(f"[email:error] Failed to send '{subject}' to {to_email}: {e}")
        return False


def send_password_reset_email(*, to_email: str, token: str) -> bool:
    link = f"{APP_BASE_URL}/reset-password?token={token}"
    return _send_simple(
        to_email, "Reset your AgencyDesk password", "Reset your password",
        "We received a request to reset the password on your AgencyDesk account. "
        "This link expires in 1 hour.",
        "Reset password", link, from_email=FROM_EMAIL_SUPPORT,
    )


def send_verification_email(*, to_email: str, token: str) -> bool:
    link = f"{APP_BASE_URL}/verify-email?token={token}"
    return _send_simple(
        to_email, "Verify your AgencyDesk email", "Verify your email address",
        "One quick step to finish setting up your account.",
        "Verify email", link, from_email=FROM_EMAIL_NOREPLY,
    )


def send_payment_notification_to_superadmins(*, to_emails: list[str], agency_name: str, plan: str,
                                              amount_cents: int, receipt_number: str) -> bool:
    """
    The webhook that processes a real Stripe payment was updating the
    agency's plan/seats/receipt correctly, but nobody running the
    platform ever heard about it - a real payment could come in and the
    only way to notice was to happen to check the Platform Admin
    dashboard. This closes that gap with a real email to every
    superadmin, sent the moment a payment is actually processed.
    """
    if not is_email_configured():
        print(f"[email:not-configured] Would notify superadmins of payment from {agency_name}")
        return False
    amount_display = f"${amount_cents / 100:,.2f}" if amount_cents else "$0.00"
    heading = f"{agency_name} just upgraded to {plan.title()}"
    body = (
        f"A real payment of {amount_display} was just processed for <strong>{agency_name}</strong>, "
        f"upgrading them to the <strong>{plan.title()}</strong> plan. Receipt <strong>{receipt_number}</strong> "
        f"has been generated and is visible on their billing page."
    )
    ok = True
    for to_email in to_emails:
        result = _send_simple(
            to_email, subject=f"Payment received: {agency_name} upgraded to {plan.title()}",
            heading=heading, body_html=body,
            cta_label="View in Platform Admin", cta_link=f"{APP_BASE_URL}/platform",
            from_email=FROM_EMAIL_NOREPLY,
        )
        ok = ok and result
    return ok

