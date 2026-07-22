"""
Real invite emails via SMTP.

This works with ANY standard SMTP provider - Gmail (with an App Password),
a transactional service like Resend/Postmark/SendGrid's SMTP endpoint, or a
sandbox catcher like Mailtrap for local testing without touching a real
inbox. Configure via environment variables (see backend/.env.example):

    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, FROM_EMAIL, FROM_NAME
    APP_BASE_URL   (the frontend origin used to build the accept-invite link)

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


def is_email_configured() -> bool:
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD)


def build_invite_link(token: str) -> str:
    return f"{APP_BASE_URL}/accept-invite?token={token}"


def send_invite_email(*, to_email: str, agency_name: str, role: str, token: str) -> bool:
    """Returns True if an email was actually sent, False if SMTP isn't
    configured (caller should fall back to showing the link in the UI)."""
    link = build_invite_link(token)
    role_label = role.replace("_", " ")

    if not is_email_configured():
        print(f"[email:not-configured] Would send invite to {to_email} -> {link}")
        return False

    subject = f"You've been invited to {agency_name} on AgencyDesk"
    text_body = (
        f"You've been invited to join {agency_name} on AgencyDesk as a {role_label}.\n\n"
        f"Accept your invite here: {link}\n\n"
        f"This link lets you set your own password and create your account."
    )
    html_body = f"""
    <div style="font-family: -apple-system, Segoe UI, Inter, sans-serif; max-width: 480px; margin: auto;">
      <h2 style="color:#1F6F6B;">You're invited to {agency_name}</h2>
      <p>You've been invited to join <strong>{agency_name}</strong> on AgencyDesk as a
      <strong>{role_label}</strong>.</p>
      <p><a href="{link}"
         style="display:inline-block;background:#1F6F6B;color:#fff;padding:10px 18px;
                border-radius:6px;text-decoration:none;font-weight:600;">
         Accept invite &amp; set your password
      </a></p>
      <p style="color:#6B7280;font-size:13px;">Or paste this link into your browser:<br>{link}</p>
    </div>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{FROM_NAME} <{FROM_EMAIL}>"
    msg["To"] = to_email
    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(FROM_EMAIL, [to_email], msg.as_string())
        return True
    except Exception as e:
        # Don't let a flaky mail server break invite creation - the invite
        # row and link still exist and can be resent or copied manually.
        print(f"[email:error] Failed to send invite to {to_email}: {e}")
        return False
