"""Assign credentials to the local, unclaimed prototype account once."""

from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from auth import Registration, hasher
from database import SessionLocal, database_path
from models import User


def activate(credentials: Registration):
    digest = hasher.hash(credentials.password.get_secret_value())
    with SessionLocal.begin() as db:
        changed = db.execute(
            update(User)
            .where(User.id == 1, User.email == "me@test.local", User.password_hash == "placeholder")
            .values(email=credentials.email, password_hash=digest)
        )
        if changed.rowcount != 1:
            raise ValueError("No unclaimed prototype account in this database.")


def main():
    print(f"Activate the original prototype account in {database_path().name}.")
    email = input("Choose an unused email address: ")
    password = getpass("New passphrase (15-128 characters): ")
    if password != getpass("Confirm passphrase: "):
        raise SystemExit("Passphrases do not match.")
    try:
        activate(Registration(email=email, password=password))
    except ValidationError:
        raise SystemExit("Check your email and passphrase length.") from None
    except IntegrityError:
        raise SystemExit("Choose an unused email address.") from None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print("Account activated. Sign in with your chosen email and passphrase.")


if __name__ == "__main__":
    main()
