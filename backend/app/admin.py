"""Server command line for the admin account. Admin can only be granted here, never from the screens.

Run from backend/:
    python -m app.admin grant <username>         make <username> the admin (asks for a password if none set)
    python -m app.admin revoke <username>        remove admin rights
    python -m app.admin set-password <username>  set a new password (asks for it)
    python -m app.admin list                     show who is admin
"""

import getpass
import sys

from sqlalchemy import select

from . import audit  # noqa: F401  (registers the audit log hook)
from .db import SessionLocal
from .models import User
from .security import default_role, end_all_sessions, set_password, sync_roles


def _ask_password() -> str:
    while True:
        first = getpass.getpass("  New password (min 12 characters): ")
        second = getpass.getpass("  Repeat it: ")
        if first != second:
            print("  The two entries differ. Try again.")
        elif len(first) < 12:
            print("  Too short. Try again.")
        else:
            return first


def main(argv: list[str]) -> int:
    if len(argv) < 1 or argv[0] not in {"grant", "revoke", "set-password", "list"}:
        print(__doc__)
        return 2
    command = argv[0]
    with SessionLocal() as db:
        sync_roles(db)
        if command == "list":
            admins = db.scalars(select(User).where(User.is_admin)).all()
            print("\n".join(f"  {u.username} ({u.display_name})" for u in admins) or "  No admin yet.")
            return 0
        if len(argv) != 2:
            print(__doc__)
            return 2
        user = db.scalar(select(User).where(User.username == argv[1]))
        if user is None:
            if command != "grant":
                print(f"  No user called {argv[1]}.")
                return 1
            display = input("  New account. Display name: ").strip() or argv[1]
            user = User(username=argv[1], display_name=display, role=default_role(db))
            db.add(user)
        if command == "grant":
            if not user.password_hash:
                set_password(user, _ask_password(), must_change=False)
            user.is_admin = True
            user.is_active = True
            print(f"  {user.username} is now the admin.")
        elif command == "revoke":
            user.is_admin = False
            end_all_sessions(db, user)
            print(f"  {user.username} is no longer admin.")
        elif command == "set-password":
            set_password(user, _ask_password(), must_change=False)
            end_all_sessions(db, user)
            print(f"  Password set for {user.username}.")
        db.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
