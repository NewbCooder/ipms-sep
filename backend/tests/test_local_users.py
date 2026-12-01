import json

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, make_engine
from app.local_users import sync_local_users
from app.models import User


def test_local_users_are_added_and_renamed_never_duplicated(tmp_path):
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    path = tmp_path / "users.local.json"

    path.write_text(json.dumps([{"username": "a.one", "display_name": "A One"}]))
    with Session() as db:
        assert sync_local_users(db, path) == 1
        assert sync_local_users(db, path) == 0  # running again adds nothing

    path.write_text(json.dumps([{"username": "a.one", "display_name": "A One Renamed"}]))
    with Session() as db:
        sync_local_users(db, path)
        users = db.scalars(select(User)).all()
        assert [(u.username, u.display_name) for u in users] == [("a.one", "A One Renamed")]


def test_missing_file_is_fine(tmp_path):
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        assert sync_local_users(db, tmp_path / "nope.json") == 0
