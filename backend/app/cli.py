"""Operator commands, run on the server. There is no HTTP endpoint for any of them.

    python -m app.cli create-super-admin --email admin@example.com --name "Full Name"
    python -m app.cli reset-super-admin --email admin@example.com

Both ask for the password at a prompt and print the authenticator (`otpauth`) URI once. A
reset replaces the password and the authenticator secret and ends every session.
Needs `OPERATOR_DATABASE_URL` and `MFA_ENCRYPTION_KEY`, from the environment or `backend/.env`.
"""

import argparse
import getpass
import sys
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.secretbox import SecretBox
from app.core.security import hash_password
from app.db.audit import record_event
from app.db.envfile import load_env
from app.db.session import Database
from app.modules.identity import repository
from app.modules.identity.totp import new_secret, provisioning_uri


class CliError(RuntimeError):
    pass


def _normalise(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email or len(email) > 254 or not email.isprintable():
        raise CliError("That is not an email address")
    return email


def _hash(password: str) -> str:
    try:
        return hash_password(password)
    except ValueError as error:
        raise CliError(str(error)) from None


def _set_secrets(
    session: Session, box: SecretBox, user_id: UUID, email: str, password_hash: str, action: str
) -> str:
    secret = new_secret()
    repository.replace_admin_secrets(
        session,
        user_id,
        password_hash=password_hash,
        secret_encrypted=box.encrypt(secret, owner=str(user_id)),
    )
    record_event(session, action=action, entity_type="user", entity_id=user_id)
    return provisioning_uri(secret, email)


def create_super_admin(
    database: Database, box: SecretBox, *, email: str, name: str, password: str
) -> str:
    """Returns the `otpauth` URI. Super Admin accounts are dedicated: the email must be new."""
    email, name = _normalise(email), name.strip()
    if not 1 <= len(name) <= 120:
        raise CliError("The name needs 1 to 120 characters")
    password_hash = _hash(password)
    with database.transaction() as session:
        if repository.find_user_id(session, email):
            raise CliError(
                "An account with this email exists. Use reset-super-admin, or another "
                "email: a Super Admin account has no other role"
            )
        user_id = repository.add_admin_account(session, email=email, name=name)
        return _set_secrets(session, box, user_id, email, password_hash, "super_admin.create")


def reset_super_admin(database: Database, box: SecretBox, *, email: str, password: str) -> str:
    email = _normalise(email)
    password_hash = _hash(password)
    with database.transaction() as session:
        user_id = repository.find_user_id(session, email)
        if user_id is None or not repository.is_operator_listed_admin(session, user_id):
            raise CliError("No Super Admin account has this email")
        return _set_secrets(session, box, user_id, email, password_hash, "super_admin.reset")


def _ask_password() -> str:
    password = getpass.getpass("New password: ")
    if getpass.getpass("Repeat it: ") != password:
        raise CliError("The two passwords differ")
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Operator commands")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-super-admin", help="create a Super Admin")
    create.add_argument("--name", required=True)
    reset = commands.add_parser("reset-super-admin", help="new password and authenticator")
    for command in (create, reset):
        command.add_argument("--email", required=True)
    options = parser.parse_args(argv)

    env = load_env()
    database = None
    try:
        missing = [n for n in ("OPERATOR_DATABASE_URL", "MFA_ENCRYPTION_KEY") if not env.get(n)]
        if missing:
            raise CliError(f"Missing settings: {', '.join(missing)}")
        try:
            box = SecretBox(env["MFA_ENCRYPTION_KEY"])
        except ValueError as error:
            raise CliError(str(error)) from None
        database = Database(env["OPERATOR_DATABASE_URL"])
        password = _ask_password()
        if options.command == "create-super-admin":
            uri = create_super_admin(
                database, box, email=options.email, name=options.name, password=password
            )
        else:
            uri = reset_super_admin(database, box, email=options.email, password=password)
    except CliError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    finally:
        if database:
            database.dispose()
    print("Add this to an authenticator app now. It is not shown again:")
    print(uri)
    return 0


if __name__ == "__main__":
    sys.exit(main())
