"""Two PCs sharing changes through a shared folder (each with its own database)."""

import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.db import Base, make_engine
from app.enums import ActionStatus, MismatchSource
from app.ipdbms import import_export, read_export
from app.models import (
    Attachment,
    Contribution,
    CorpMismatch,
    FilingNote,
    Invention,
    Patent,
    SyncOutbox,
    User,
)
from app.reference.releases import sync_releases
from app.security import sync_roles
from app.sync import run_pass
from app.sync.capture import share_review
from app.sync.service import FOLDER_NAME
from tests.test_ipdbms import SECOND, row, workbook


@dataclass
class PC:
    name: str
    sessions: sessionmaker
    storage: Path
    user_id: int

    def session(self):
        db = self.sessions()
        db.info["user_id"] = self.user_id
        return db


@pytest.fixture
def shared(tmp_path):
    folder = tmp_path / "Teams folder"
    folder.mkdir()
    return folder


@pytest.fixture
def make_pc(tmp_path, monkeypatch):
    settings = get_settings()

    def make(name: str, username: str) -> PC:
        engine = make_engine("sqlite://", poolclass=StaticPool)
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with sessions() as db:
            sync_releases(db)
            sync_roles(db)
            user = User(username=username, display_name=username.title(), password_hash=None)
            db.add(user)
            db.commit()
            uid = user.id
        storage = tmp_path / f"storage-{name}"
        storage.mkdir()
        return PC(name, sessions, storage, uid)

    monkeypatch.setattr(settings, "attachments_dir", str(tmp_path / "unused"))
    return make


def sync(pc: PC, shared: Path, monkeypatch):
    monkeypatch.setattr(get_settings(), "attachments_dir", str(pc.storage))
    status = run_pass(pc.sessions, str(shared))
    assert status.last_error is None, status.last_error
    return status


def both(a, b, shared, monkeypatch):
    sync(a, shared, monkeypatch)
    sync(b, shared, monkeypatch)
    sync(a, shared, monkeypatch)


def imported(pc: PC, *rows):
    with pc.session() as db:
        import_export(db, read_export(workbook(*rows)), user_id=None, commit=True)


def invention(db) -> Invention:
    return db.scalar(select(Invention))


@pytest.fixture
def pcs(make_pc, shared, monkeypatch):
    a, b = make_pc("a", "alice"), make_pc("b", "bob")
    imported(a, row())
    imported(b, row())
    both(a, b, shared, monkeypatch)
    return a, b


def test_imported_records_get_the_same_global_id_on_every_pc_and_are_not_sent(pcs):
    a, b = pcs
    with a.session() as da, b.session() as db_:
        assert invention(da).uid == invention(db_).uid
        assert {n.uid for n in da.scalars(select(FilingNote))} == {n.uid for n in db_.scalars(select(FilingNote))}
        assert da.scalars(select(SyncOutbox)).all() == []  # imports are not changes


def test_edits_reach_the_other_pc_with_their_author(pcs, shared, monkeypatch):
    a, b = pcs
    with a.session() as db:
        inv = invention(db)
        inv.title = "Better title"
        inv.inventors = ["Doe, Jane", "Roe, Rick", "New, Nina"]
        action = db.scalar(select(FilingNote).where(FilingNote.is_action.is_(True)))
        action.action_status = ActionStatus.DONE
        db.add(FilingNote(invention=inv, name="Called the inventor", description="All fine"))
        db.commit()
        action_uid = action.uid
    both(a, b, shared, monkeypatch)
    with b.session() as db:
        inv = invention(db)
        assert inv.title == "Better title"
        assert inv.inventors == ["Doe, Jane", "Roe, Rick", "New, Nina"]
        assert db.scalar(select(FilingNote).where(FilingNote.uid == action_uid)).action_status == ActionStatus.DONE
        assert db.scalar(select(FilingNote).where(FilingNote.name == "Called the inventor")) is not None
        alice = db.scalar(select(User).where(User.username == "alice"))
        assert alice is not None and not alice.is_active and alice.password_hash is None  # can't sign in here
    # Nothing comes back to A as a change of its own.
    assert sync(a, shared, monkeypatch).received == 0


def test_different_changes_on_two_pcs_are_flagged_and_the_review_is_shared(pcs, shared, monkeypatch):
    a, b = pcs
    with a.session() as db:
        invention(db).title = "Title from A"
        db.commit()
    with b.session() as db:
        invention(db).title = "Title from B"
        db.commit()
    both(a, b, shared, monkeypatch)
    for pc, mine, theirs in ((a, "Title from A", "Title from B"), (b, "Title from B", "Title from A")):
        with pc.session() as db:
            assert invention(db).title == mine  # never overwritten
            flag = db.scalar(select(CorpMismatch).where(CorpMismatch.source == MismatchSource.SYNC))
            assert (flag.local_value, flag.corporate_value, flag.resolved) == (mine, theirs, False)

    # A reviews it and keeps its own title: B takes it over and its flag closes too.
    with a.session() as db:
        flag = db.scalar(select(CorpMismatch).where(CorpMismatch.source == MismatchSource.SYNC))
        flag.resolved = True
        share_review(db, flag, keep_local=True)
        db.commit()
    both(a, b, shared, monkeypatch)
    with b.session() as db:
        assert invention(db).title == "Title from A"
        assert db.scalar(select(CorpMismatch).where(CorpMismatch.source == MismatchSource.SYNC)).resolved


def test_documents_are_shared(pcs, shared, monkeypatch):
    a, b = pcs
    (a.storage / "abc123").write_bytes(b"made-up claim chart")
    with a.session() as db:
        db.add(Attachment(invention=invention(db), filename="chart.xlsx", stored_name="abc123",
                          content_type="application/octet-stream", size_bytes=19))
        db.commit()
    both(a, b, shared, monkeypatch)
    assert (shared / FOLDER_NAME / "files" / "abc123").exists()
    with b.session() as db:
        doc = db.scalar(select(Attachment))
        assert doc.filename == "chart.xlsx"
    assert (b.storage / "abc123").read_bytes() == b"made-up claim chart"

    with a.session() as db:
        db.delete(db.scalar(select(Attachment)))
        db.commit()
    both(a, b, shared, monkeypatch)
    with b.session() as db:
        assert db.scalar(select(Attachment)) is None
    assert not (b.storage / "abc123").exists()


def test_a_record_entered_on_two_pcs_becomes_one(pcs, shared, monkeypatch):
    a, b = pcs
    for pc, title in ((a, "TDoc title"), (b, None)):
        with pc.session() as db:
            inv = invention(db)
            inv.contributions.append(Contribution(tdoc_number="R2-2030001", title=title, meeting="RAN2#200"))
            db.commit()
    both(a, b, shared, monkeypatch)
    with b.session() as db:
        tdocs = db.scalars(select(Contribution)).all()
        assert [(t.tdoc_number, t.title) for t in tdocs] == [("R2-2030001", "TDoc title")]  # merged, blank filled
        assert len(invention(db).contributions) == 1


def test_changes_wait_for_records_this_pc_does_not_have_yet(make_pc, shared, monkeypatch):
    a, b = make_pc("a", "alice"), make_pc("b", "bob")
    imported(a, row(), row(**SECOND))
    imported(b, row())  # B hasn't imported the newer export yet
    with a.session() as db:
        pct = db.scalar(select(Patent).where(Patent.internal_file_number == "2030P00001WO"))
        assert pct is not None
        db.add(FilingNote(invention=invention(db), patent=pct, name="PCT remark"))
        db.commit()
    both(a, b, shared, monkeypatch)
    assert sync(b, shared, monkeypatch).waiting >= 1
    with b.session() as db:
        assert db.scalar(select(FilingNote).where(FilingNote.name == "PCT remark")) is None
    imported(b, row(), row(**SECOND))
    sync(b, shared, monkeypatch)
    with b.session() as db:
        assert db.scalar(select(FilingNote).where(FilingNote.name == "PCT remark")).patent is not None


def test_half_synced_change_files_are_read_up_to_the_last_complete_line(pcs, shared, monkeypatch):
    a, b = pcs
    with a.session() as db:
        invention(db).title = "Complete"
        db.commit()
    sync(a, shared, monkeypatch)
    change_file = next((shared / FOLDER_NAME / "changes").glob("*.jsonl"))
    with change_file.open("a", encoding="utf-8") as f:
        f.write('{"id": "half-written", "op": "upd')  # OneDrive still downloading
    sync(b, shared, monkeypatch)
    with b.session() as db:
        assert invention(db).title == "Complete"
    lines = change_file.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0])["author"]["username"] == "alice"


def test_without_a_shared_folder_changes_wait_in_the_outbox(make_pc, monkeypatch):
    a = make_pc("a", "alice")
    imported(a, row())
    with a.session() as db:
        invention(db).title = "Offline edit"
        db.commit()
    status = run_pass(a.sessions, None)
    assert (status.enabled, status.pending_out) == (False, 1)


def test_review_buttons_apply_and_share_a_clash(client, db_session):
    from tests.test_ipdbms import only_invention, upload
    upload(client, workbook(row()), commit=True)
    inv_id = only_invention(client)["id"]
    with db_session() as db:
        flag = CorpMismatch(invention_id=inv_id, source=MismatchSource.SYNC, entity_type="Invention",
                            entity_id=inv_id, attribute="inventors", field="Invention · inventors (changed by Bob)",
                            local_value='["Doe, Jane"]', corporate_value='["Doe, Jane", "New, Nina"]')
        db.add(flag)
        db.commit()
        flag_id = flag.id
    resp = client.post(f"/api/mismatches/{flag_id}/accept")
    assert resp.status_code == 200, resp.text
    assert only_invention(client)["inventors"] == ["Doe, Jane", "New, Nina"]
    with db_session() as db:
        ops = [json.loads(r.op) for r in db.scalars(select(SyncOutbox))]
    assert {o["op"] for o in ops} == {"update", "resolve"}
    assert next(o for o in ops if o["op"] == "update")["changes"]["inventors"][1] == ["Doe, Jane", "New, Nina"]
