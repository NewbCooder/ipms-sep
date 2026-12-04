"""Import an IP DBMS export from the command line. Run from backend/:

    python -m app.ipdbms "path/to/export.xlsx"            # preview: shows what would change
    python -m app.ipdbms "path/to/export.xlsx" --commit   # import it
"""

import argparse
import json
from pathlib import Path

from .. import audit  # noqa: F401  (registers the audit log hook)
from ..db import SessionLocal
from ..models import AuditLog, utcnow
from ..enums import AuditAction
from ..reference.releases import sync_releases
from . import import_export, read_export


def main() -> None:
    parser = argparse.ArgumentParser(description="Import the IP DBMS Excel export (adds what is new only).")
    parser.add_argument("file", type=Path)
    parser.add_argument("--commit", action="store_true", help="save the changes (default: preview only)")
    args = parser.parse_args()

    parsed = read_export(args.file.read_bytes())
    with SessionLocal() as db:
        sync_releases(db)
        report = import_export(db, parsed, user_id=None, commit=args.commit)
        if args.commit:
            db.add(AuditLog(timestamp=utcnow(), user_id=None, entity_type="Import", entity_id=0,
                            action=AuditAction.CREATE, field="ip_dbms",
                            new_value=json.dumps({"file": args.file.name, **report.as_dict()})))
            db.commit()
    print(json.dumps(report.as_dict(), indent=2))
    if not args.commit:
        print("Preview only. Run again with --commit to import.")


if __name__ == "__main__":
    main()
