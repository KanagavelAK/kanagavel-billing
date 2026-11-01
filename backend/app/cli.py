"""Command-line tools run on the office computer (see reset-password.bat).

python -m app.cli reset-password
"""

import argparse
import sys
from getpass import getpass

from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth import service as auth
from app.auth.passwords import MIN_PASSWORD_LENGTH
from app.core.db import get_engine


def reset_password() -> int:
    with Session(get_engine()) as db:
        user = auth.get_user(db)
        if user is None:
            print("Setup is not done yet. Open the app in the browser to set it up.")
            return 1
        print(f"Resetting the password for user: {user.username}")
        while True:
            password = getpass("New password: ")
            if len(password) < MIN_PASSWORD_LENGTH:
                print(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
                continue
            if auth.is_current_password(user, password):
                print("That is the current password. Choose a different one.")
                continue
            if getpass("Type it again: ") != password:
                print("The two passwords don't match. Try again.")
                continue
            break
        auth.set_password(db, user, password)
        auth.end_other_sessions(db, user)
        audit.record(db, "auth.password_reset_cli")
        db.commit()
    print("Password changed. Log in with the new password.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("reset-password", help="set a new login password")
    args = parser.parse_args()
    if args.command == "reset-password":
        return reset_password()
    return 2


if __name__ == "__main__":
    sys.exit(main())
