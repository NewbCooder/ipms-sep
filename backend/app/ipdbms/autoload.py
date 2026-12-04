"""Import the Excel files placed in the tool's data folder. Run by the desktop launcher at start:

    python -m app.ipdbms.autoload ../data ["C:/Users/.../Team - Documents/IPMS-SEP"]

The second folder is optional: a shared folder (e.g. Teams/SharePoint synced with OneDrive)
where the tool owner puts new exports for everyone.

Each file is recognised by its contents (not its name) and imported in this order:
IP DBMS export ("Property right" sheet), WCT portfolio workbook (essentiality mapping), then
specs & clauses sheets. A file already imported into this database (same contents) is skipped,
so a start without new files costs nothing. Same rules as the Import page: only what is new is
added, nothing is overwritten, differences are flagged for review.
"""

import hashlib
import json
import sys
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import select

from .. import audit  # noqa: F401  (registers the audit log hook)
from ..db import SessionLocal
from ..enums import AuditAction
from ..models import AuditLog, utcnow
from ..reference.releases import sync_releases
from . import ImportFileError, import_export, read_export
from .parse import SHEET
from .portfolio import import_portfolio
from .specs import SHEET as SPECS_SHEET
from .specs import import_specs

ORDER = {"ip_dbms": 0, "wct_portfolio": 1, "specs_and_clauses": 2}
LABELS = {"ip_dbms": "IP DBMS export", "wct_portfolio": "WCT portfolio workbook",
          "specs_and_clauses": "specs & clauses sheet"}


def kind_of(content: bytes) -> str | None:
    try:
        wb = load_workbook(BytesIO(content), read_only=True)
    except Exception:  # noqa: BLE001 - not an Excel file
        return None
    try:
        names = wb.sheetnames
        if SHEET in names:
            return "ip_dbms"
        if SPECS_SHEET in names:
            return "specs_and_clauses"
        for ws in wb.worksheets:
            header = " | ".join(" ".join(str(h or "").split()).casefold()
                                for h in next(ws.iter_rows(values_only=True, max_row=1), ()))
            if "family / internal file number" in header and "internal file number" in header:
                return "wct_portfolio"
        return None
    finally:
        wb.close()


def already_imported(db, digest: str) -> bool:
    return db.scalar(select(AuditLog.id).where(
        AuditLog.entity_type == "Import", AuditLog.new_value.contains(digest)).limit(1)) is not None


def run(*folders: Path, session_factory=None) -> int:
    files = [p for folder in folders if folder.is_dir()
             for p in sorted(folder.glob("*.xlsx")) if not p.name.startswith("~$")]
    todo = []
    seen: set[str] = set()
    failures = 0
    for path in files:
        try:
            content = path.read_bytes()
        except OSError as exc:  # e.g. a OneDrive file that can't be downloaded right now
            print(f"Skipped {path.name}: could not be read ({exc.strerror or exc}).")
            failures += 1
            continue
        digest = hashlib.sha256(content).hexdigest()
        if digest in seen:
            continue  # the same file in both folders
        seen.add(digest)
        kind = kind_of(content)
        if kind is None:
            print(f"Skipped {path.name}: not an IP DBMS export, WCT portfolio workbook or specs & clauses sheet.")
            continue
        todo.append((ORDER[kind], path.name, kind, content, digest))
    with (session_factory or SessionLocal)() as db:
        sync_releases(db)
        for _, name, kind, content, digest in sorted(todo, key=lambda t: (t[0], t[1])):
            if already_imported(db, digest):
                continue
            print(f"Importing {name} ({LABELS[kind]})...", flush=True)
            try:
                if kind == "ip_dbms":
                    report = import_export(db, read_export(content), user_id=None, commit=True)
                elif kind == "wct_portfolio":
                    report = import_portfolio(db, content, commit=True)
                else:
                    report = import_specs(db, content, commit=True)
            except ImportFileError as exc:
                db.rollback()
                print(f"  Not imported: {exc}")
                failures += 1
                continue
            data = report.as_dict()
            db.add(AuditLog(timestamp=utcnow(), user_id=None, entity_type="Import", entity_id=0,
                            action=AuditAction.CREATE, field=kind,
                            new_value=json.dumps({"file": name, "sha256": digest, "source": "data folder", **data})))
            db.commit()
            counts = {k: v for k, v in data.items() if isinstance(v, int) and not isinstance(v, bool) and v}
            print("  " + ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in counts.items()), flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(run(*(Path(a) for a in sys.argv[1:] or ["../data"])))
