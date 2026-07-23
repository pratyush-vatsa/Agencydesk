"""
Grants or revokes platform superadmin on a user, by email.

There is NO API endpoint for this anywhere, on purpose - is_superadmin is a
platform-operator-only flag, and the only way to set it is by running this
script with direct database access (i.e. you already have to be someone
trusted with the production database to use it).

Usage:
    python make_superadmin.py someone@example.com          # grant
    python make_superadmin.py someone@example.com --revoke  # revoke
"""
import sys

from app.database import SessionLocal
from app import models


def main():
    if len(sys.argv) < 2:
        print("Usage: python make_superadmin.py <email> [--revoke]")
        sys.exit(1)

    email = sys.argv[1]
    revoke = "--revoke" in sys.argv

    db = SessionLocal()
    user = db.query(models.User).filter(models.User.email == email).first()
    if not user:
        print(f"No user found with email {email}")
        sys.exit(1)

    user.is_superadmin = not revoke
    db.commit()
    db.close()
    print(f"{email} is now {'NOT ' if revoke else ''}a platform superadmin.")


if __name__ == "__main__":
    main()
