import argparse

from sqlalchemy import select

from app.database import SessionLocal
from app.models.user import User


def main():
    parser = argparse.ArgumentParser(
        description="Promote an existing Find-X account to administrator."
    )
    parser.add_argument("email", help="Email address of the existing account to promote")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None:
            raise SystemExit("No account exists with that email. Register the account first.")
        user.role = "admin"
        db.commit()
        print(f"Administrator role granted to account ID {user.id}.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
