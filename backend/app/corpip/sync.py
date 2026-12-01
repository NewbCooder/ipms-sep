"""Compare an invention with corporate IPMS and flag differences.

Never writes corporate values into user-entered fields. Differences become
CorpMismatch rows for a person to review.
"""

from dataclasses import dataclass

from ..models import CorpMismatch, Invention, utcnow
from .base import CorpIPLink, CorpRecord

Diff = tuple[str, str | None, str | None]  # (field, local value, corporate value)


@dataclass
class CheckResult:
    found: bool
    differences: list[Diff]


def compare(invention: Invention, record: CorpRecord) -> list[Diff]:
    diffs: list[Diff] = []
    if invention.title.strip() != record.title.strip():
        diffs.append(("title", invention.title, record.title))

    local_apps = sorted(f.application_number for f in invention.families if f.application_number)
    corp_apps = sorted(record.application_numbers)
    if local_apps != corp_apps:
        diffs.append(("application_numbers", ", ".join(local_apps) or None, ", ".join(corp_apps) or None))

    if record.decision_status and invention.decision_status.value != record.decision_status:
        diffs.append(("decision_status", invention.decision_status.value, record.decision_status))
    return diffs


def check_invention(invention: Invention, link: CorpIPLink) -> CheckResult:
    """Refresh the invention's mismatch flags. The caller commits."""
    record = link.lookup(invention.irn_value) if invention.irn_value else None
    if record is None:
        diffs: list[Diff] = [("irn_value", invention.irn_value, None)]
    else:
        diffs = compare(invention, record)

    now = utcnow()
    current = {f: (local, corp) for f, local, corp in diffs}

    # Close flags that no longer apply (fixed since, or replaced by a newer difference).
    for m in invention.open_mismatches:
        if current.get(m.field) != (m.local_value, m.corporate_value):
            m.resolved = True
            m.resolved_at = now

    still_open = {(m.field, m.local_value, m.corporate_value) for m in invention.open_mismatches}
    for f, local, corp in diffs:
        if (f, local, corp) not in still_open:
            invention.mismatches.append(
                CorpMismatch(field=f, local_value=local, corporate_value=corp, detected_at=now)
            )

    invention.irn_verified = record is not None and not diffs
    return CheckResult(found=record is not None, differences=diffs)
