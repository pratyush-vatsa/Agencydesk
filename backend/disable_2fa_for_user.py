"""
Emergency 2FA reset for a user who's locked out (e.g. their authenticator
app and the server's stored secret fell out of sync). Run with direct
database access - there is deliberately no API for this, same principle as
make_superadmin.py.

Usage:
    python disable_2fa_for_user.py someone@example.com
"""
import sys

from app.database import SessionLocal
from app import models


def main():
    if len(sys.argv) < 2:
        print("Usage: python disable_2fa_for_user.py <email>")
        sys.exit(1)

    email = sys.argv[1]
    db = SessionLocal()
    user = db.query(models.User).filter(models.User.email == email).first()
    if not user:
        print(f"No user found with email {email}")
        sys.exit(1)

    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    db.close()
    print(f"2FA has been disabled for {email}. They can log in with just their password now, "
          f"and can re-enable 2FA fresh from Security settings if they want it back on.")


if __name__ == "__main__":
    main()
