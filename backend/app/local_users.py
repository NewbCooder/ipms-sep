"""Load real team members from backend/users.local.json (git-ignored).

Real names are kept out of the repository; only users.example.json is committed.
Users are added or renamed, never deleted. Runs at app start-up, or by hand:

    python -m app.local_users
"""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import User
from .security import default_role

LOCAL_USERS_FILE = Path(__file__).resolve().parent.parent / "users.local.json"


def sync_local_users(db: Session, path: Path = LOCAL_USERS_FILE) -> int:
    """Add or update the users listed in the file. Returns how many were added."""
    if not path.exists():
        return 0
    entries = json.loads(path.read_text(encoding="utf-8"))
    existing = {u.username: u for u in db.scalars(select(User))}
    role = default_role(db)  # Editor; the admin can change it
    added = 0
    for entry in entries:
        username = entry["username"].strip()
        display_name = entry["display_name"].strip()
        user = existing.get(username)
        if user is None:
            # No password yet: they can sign in once the admin sets one.
            db.add(User(username=username, display_name=display_name, role=role))
            added += 1
        elif user.display_name != display_name:
            user.display_name = display_name
    db.commit()
    return added


if __name__ == "__main__":
    from . import audit  # noqa: F401  (registers the audit log hook)
    from .db import SessionLocal

    with SessionLocal() as session:
        count = sync_local_users(session)
    print(f"Added {count} user(s) from {LOCAL_USERS_FILE.name}.")
