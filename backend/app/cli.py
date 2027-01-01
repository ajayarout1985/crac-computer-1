"""Administrative commands that must be run directly on the server."""

import argparse
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import SessionLocal
from app.core.security import hash_password
from app.models.user import Role, User


def create_initial_super_admin(db: Session, email: str, password: str) -> User:
    if db.scalar(select(User.id).limit(1)) is not None:
        raise ValueError("Bootstrap is only allowed before the first account exists.")
    if len(password) < 12 or len(password) > 128:
        raise ValueError("The password must contain between 12 and 128 characters.")
    try:
        normalized_email = str(TypeAdapter(EmailStr).validate_python(email)).lower()
    except ValidationError as exc:
        raise ValueError("Enter a valid email address.") from exc

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        role=Role.SUPER_ADMIN.value,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "bootstrap-admin",
        help="Create the first super-admin (prompts for credentials securely)",
    )
    arguments = parser.parse_args()

    if arguments.command == "bootstrap-admin":
        email = input("Super-admin email: ").strip()
        password = getpass("Super-admin password (minimum 12 characters): ")
        confirmation = getpass("Confirm password: ")
        if password != confirmation:
            parser.error("The passwords do not match.")
        with SessionLocal() as db:
            try:
                user = create_initial_super_admin(db, email, password)
            except ValueError as exc:
                parser.error(str(exc))
        print(f"Created the first super-admin account for {user.email}.")


if __name__ == "__main__":
    main()
