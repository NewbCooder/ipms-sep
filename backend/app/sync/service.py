"""Sharing changes through a shared folder (e.g. a Teams/SharePoint folder synced with OneDrive).

Layout, inside the shared folder:

    IPMS-SEP sync/
        changes/<device id>.jsonl   one file per PC, only ever appended to by that PC
        files/<stored name>         uploaded documents

Each PC writes only its own file, so OneDrive never has two PCs editing the same file.
A pass: write this PC's new changes, read everyone else's, apply what is new. Runs at
start and every minute while the server runs (see start_background).
"""

import json
import logging
import os
import shutil
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..models import SyncApplied, SyncOutbox, SyncState, utcnow
from ..storage import attachments_dir
from .apply import apply_all
from .uids import backfill

log = logging.getLogger("ipms.sync")

FOLDER_NAME = "IPMS-SEP sync"


@dataclass
class Status:
    enabled: bool = False
    folder: str | None = None
    device: str | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None
    sent: int = 0
    received: int = 0
    waiting: int = 0
    conflicts: int = 0
    pending_out: int = 0
    other_pcs: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def state(db: Session, key: str, default=None) -> str | None:
    row = db.get(SyncState, key)
    return row.value if row else default


def set_state(db: Session, key: str, value: str | None) -> None:
    row = db.get(SyncState, key)
    if row is None:
        db.add(SyncState(key=key, value=value))
    else:
        row.value = value


def device_id(db: Session) -> str:
    """This copy's id; also the name of its change file."""
    value = state(db, "device_id")
    if value is None:
        computer = "".join(c for c in os.environ.get("COMPUTERNAME", "PC") if c.isalnum())[:20] or "PC"
        value = f"{computer}-{uuid.uuid4().hex[:8]}"
        set_state(db, "device_id", value)
        db.commit()
    return value


class SharedFolder:
    def __init__(self, path: str | Path):
        self.root = Path(path) / FOLDER_NAME
        self.changes = self.root / "changes"
        self.files = self.root / "files"

    def check(self) -> None:
        if not self.root.parent.is_dir():
            raise FileNotFoundError(f"The shared folder is not reachable: {self.root.parent}")
        self.changes.mkdir(parents=True, exist_ok=True)
        self.files.mkdir(parents=True, exist_ok=True)

    # --- out ------------------------------------------------------------------------------

    def write_outbox(self, db: Session, device: str) -> int:
        rows = db.scalars(select(SyncOutbox).where(SyncOutbox.written.is_(False)).order_by(SyncOutbox.id)).all()
        if not rows:
            return 0
        lines = []
        for row in rows:
            op = json.loads(row.op)
            if op.get("op") == "create" and op.get("type") == "Attachment":
                stored = op["values"].get("stored_name")
                source = attachments_dir() / stored if stored else None
                if source is not None and source.exists() and not (self.files / stored).exists():
                    shutil.copyfile(source, self.files / stored)
            op["device"] = device
            op["seq"] = row.id
            lines.append(json.dumps(op, ensure_ascii=False) + "\n")
        with (self.changes / f"{device}.jsonl").open("a", encoding="utf-8", newline="\n") as out:
            out.write("".join(lines))
            out.flush()
            os.fsync(out.fileno())
        for row in rows:
            row.written = True
        db.commit()
        return len(rows)

    # --- in -------------------------------------------------------------------------------

    def read_others(self, device: str) -> tuple[list[dict], list[dict]]:
        """(changes, one summary per other PC). Half-synced last lines are left for next time."""
        ops, pcs = [], []
        for path in sorted(self.changes.glob("*.jsonl")):
            if path.stem == device:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                log.warning("Could not read %s: %s", path.name, exc)
                continue
            complete = text[: text.rfind("\n") + 1]
            count, last = 0, None
            for line in complete.splitlines():
                try:
                    op = json.loads(line)
                except ValueError:
                    continue
                if isinstance(op, dict) and op.get("id"):
                    ops.append(op)
                    count += 1
                    last = op.get("ts") or last
            pcs.append({"device": path.stem, "changes": count, "last_change_at": last})
        return ops, pcs


def import_shared_files(session_factory: sessionmaker, folder_path: str) -> None:
    """Imports Excel files in the shared folder not yet imported here (quiet; logged)."""
    import contextlib
    import io

    from ..ipdbms import autoload

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        autoload.run(Path(folder_path), session_factory=session_factory)
    if out.getvalue().strip():
        log.info("Shared folder: %s", out.getvalue().strip())


_lock = threading.Lock()
_status = Status()


def status() -> Status:
    return _status


def run_pass(session_factory: sessionmaker, folder_path: str | None) -> Status:
    """One exchange with the shared folder. Never raises: problems end up in the status."""
    global _status
    with _lock:
        st = Status(enabled=bool(folder_path), folder=folder_path)
        try:
            with session_factory() as db:
                st.device = device_id(db)
                if state(db, "uids_backfilled") != "1":
                    backfill(db)
                    set_state(db, "uids_backfilled", "1")
                    db.commit()
                if not folder_path:
                    st.pending_out = db.scalar(select(func.count()).where(SyncOutbox.written.is_(False)))
                    _status = st
                    return st
                folder = SharedFolder(folder_path)
                folder.check()
            # New Excel files the owner put in the shared folder (imports are not changes).
            import_shared_files(session_factory, folder_path)
            with session_factory() as db:
                st.sent = folder.write_outbox(db, st.device)
                ops, st.other_pcs = folder.read_others(st.device)
                done = set(db.scalars(select(SyncApplied.op_id)))
                new = [op for op in ops if op["id"] not in done]
                if new:
                    st.received, st.waiting, st.conflicts = apply_all(db, new, folder.files)
                st.pending_out = db.scalar(select(func.count()).where(SyncOutbox.written.is_(False)))
                st.last_sync_at = utcnow()
        except Exception as exc:  # noqa: BLE001 - shown in the app, logged in full
            log.exception("Sync failed")
            st.last_error = str(exc) or type(exc).__name__
        _status = st
        return st


def start_background(session_factory: sessionmaker, folder_path: str | None, interval: int) -> threading.Event:
    """Runs a pass now and then every `interval` seconds until the returned event is set."""
    stop = threading.Event()

    def loop():
        while True:
            run_pass(session_factory, folder_path)
            if stop.wait(interval):
                return

    threading.Thread(target=loop, name="ipms-sync", daemon=True).start()
    return stop


def publish_import_file(content: bytes, filename: str | None) -> str:
    """Puts a file imported on the Import page into the shared folder, so the other PCs
    import it too. Returns its SHA-256 (recorded with the import). Never fails the import."""
    import hashlib

    digest = hashlib.sha256(content).hexdigest()
    shared = configured_folder()
    if not shared:
        return digest
    try:
        folder = Path(shared)
        if not folder.is_dir():
            return digest
        for existing in folder.glob("*.xlsx"):
            if existing.stat().st_size == len(content) and hashlib.sha256(existing.read_bytes()).hexdigest() == digest:
                return digest  # already there
        name = Path(filename or "import.xlsx").name
        stem, suffix = Path(name).stem, Path(name).suffix or ".xlsx"
        target, n = folder / f"{stem}{suffix}", 2
        while target.exists():
            target, n = folder / f"{stem} ({n}){suffix}", n + 1
        target.write_bytes(content)
    except OSError:
        log.warning("Could not copy the imported file to the shared folder", exc_info=True)
    return digest


def configured_folder() -> str | None:
    """The shared folder: IPMS_SHARED_FOLDER, else the one this Windows user chose in the
    launcher (%LOCALAPPDATA%/IPMS-SEP/shared-folder.txt). None if none or not reachable."""
    from ..config import get_settings

    folder = get_settings().shared_folder
    if not folder:
        local = os.environ.get("LOCALAPPDATA")
        setting = Path(local) / "IPMS-SEP" / "shared-folder.txt" if local else None
        try:
            text = setting.read_text(encoding="utf-8-sig").strip() if setting and setting.exists() else ""
        except OSError:
            text = ""
        folder = text if text and text.lower() != "none" else None
    return folder
