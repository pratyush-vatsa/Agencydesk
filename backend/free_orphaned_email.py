"""
Retroactively frees an email address that got permanently stuck before
the orphaned-account fix existed - specifically, an account whose only
agency was deleted via Platform Admin before delete_agency_permanently
started auto-anonymizing anyone left with zero memberships anywhere.

This does exactly what that fix now does automatically going forward:
confirms the account genuinely has no memberships left anywhere (refuses
to touch it otherwise, as a safety check), then anonymizes it the same
way the app's own self-service "close my account" flow does - freeing
the original email to sign up fresh again.

There is NO API endpoint for this, on purpose - same reasoning as
make_superadmin.py: this needs direct database access, since it's a
one-time repair for accounts stuck before the real fix shipped, not
something that should ever be reachable day-to-day.

Usage:
    python free_orphaned_email.py admin@avionicstudio.com
"""
import sys
import uuid
from datetime import datetime, timezone

from app.database import SessionLocal
from app import models


def main():
    if len(sys.argv) < 2:
        print("Usage: python free_orphaned_email.py <email>")
        sys.exit(1)

    email = sys.argv[1]
    db = SessionLocal()

    user = db.query(models.User).filter(models.User.email == email).first()
    if not user:
        print(f"No user found with email {email}")
        sys.exit(1)
    if user.deleted_at:
        print(f"{email} is already anonymized/deleted - nothing to do.")
        sys.exit(0)
    if user.is_superadmin:
        print(f"{email} is a superadmin - refusing to touch this account. "
              f"Revoke superadmin first if you're sure this is right.")
        sys.exit(1)

    has_agency = db.query(models.AgencyMembership).filter(
        models.AgencyMembership.user_id == user.id,
        models.AgencyMembership.status != models.MembershipStatus.removed,
    ).first()
    has_client = db.query(models.ClientMembership).filter(
        models.ClientMembership.user_id == user.id,
        models.ClientMembership.status != models.MembershipStatus.removed,
    ).first()
    if has_agency or has_client:
        print(f"{email} still has active access somewhere - refusing to touch it. "
              f"This script is only for accounts genuinely stuck with zero memberships anywhere.")
        sys.exit(1)

    user.name = "Deleted User"
    user.email = f"deleted-{uuid.uuid4().hex[:12]}@deleted.agencydesk.local"
    user.hashed_password = uuid.uuid4().hex
    user.totp_enabled = False
    user.totp_secret = None
    user.deleted_at = datetime.now(timezone.utc)
    db.commit()
    db.close()
    print(f"Done. {email} is now free to sign up again.")


if __name__ == "__main__":
    main()