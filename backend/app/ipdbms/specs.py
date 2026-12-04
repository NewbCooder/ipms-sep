"""Specs & clauses sheet: the standardization (claims -> TS, version, clause) of IPs already in the tool.

The template (build_template) lists every invention in the tool with its current release
mappings, one row each, plus an empty row for inventions without any. People fill in the
release, TS, version and clause and upload it again. The upload:

- only touches inventions that already exist (matched on Internal Reference Number, or
  else family number or internal file number); other rows are reported, never created;
- adds a release mapping that isn't there yet (matched on release + TS number);
- fills empty fields of an existing mapping; a different value is flagged for review,
  never overwritten (same rules as the IP DBMS import).

Columns are found by header text, with common alternatives, so a sheet made by hand works too.
"""

import re
from ..sync.capture import not_shared
from dataclasses import asdict, dataclass, field
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..enums import CandidateSEP, MappingType
from ..models import Invention, Patent, PatentFamily, Release, ReleaseMapping
from .apply import _same
from .apply import Importer as _FlagHelper
from .parse import ImportFileError, clean_text, norm_number

SHEET = "Specs and clauses"

# Our name -> accepted header texts (compared case-insensitively, blanks ignored).
HEADERS = {
    "irn": ("internal reference number", "irn", "internal file number (invention disclosure)", "invention disclosure"),
    "family_number": ("family number", "family / internal file number", "family"),
    "file_number": ("internal file number", "filing"),
    "title": ("title",),
    "release": ("release", "3gpp release", "standard version", "family / linked standard versions / standard version / standard version"),
    "ts_number": ("ts", "ts number", "specification", "spec", "specifications / name",
                  "family / linked standard versions / relevant chapters / specifications / name"),
    "ts_version": ("version", "ts version", "version/release number",
                   "family / linked standard versions / relevant chapters / specifications / version/release number"),
    "clause": ("clause", "clauses", "section", "relevant chapters",
               "family / linked standard versions / relevant chapters / relevant chapters"),
    "mapping_type": ("mapping type", "claims map", "full/partial"),
    "candidate_sep": ("candidate sep",),
    "claim_chart_ref": ("claim chart", "claim chart reference"),
    "assessment_notes": ("assessment notes", "notes", "remarks"),
}

TEMPLATE_COLUMNS = [
    ("irn", "Internal Reference Number", 22), ("family_number", "Family number", 14),
    ("title", "Title (for reference, not imported)", 50), ("release", "Release", 10),
    ("ts_number", "TS number", 12), ("ts_version", "Version", 10), ("clause", "Clause", 16),
    ("mapping_type", "Mapping type", 12), ("candidate_sep", "Candidate SEP", 16),
    ("claim_chart_ref", "Claim chart reference", 30), ("assessment_notes", "Assessment notes", 40),
]

CANDIDATE_WORDS = {
    "yes": CandidateSEP.YES, "y": CandidateSEP.YES, "candidate": CandidateSEP.YES,
    "under evaluation": CandidateSEP.UNDER_EVALUATION, "under_evaluation": CandidateSEP.UNDER_EVALUATION,
    "not essential": CandidateSEP.NOT_ESSENTIAL, "no": CandidateSEP.NOT_ESSENTIAL, "not_essential": CandidateSEP.NOT_ESSENTIAL,
    "not yet evaluated": CandidateSEP.NOT_YET_EVALUATED, "not_yet_evaluated": CandidateSEP.NOT_YET_EVALUATED,
}
CANDIDATE_LABELS = {CandidateSEP.YES: "Yes", CandidateSEP.UNDER_EVALUATION: "Under evaluation",
                    CandidateSEP.NOT_ESSENTIAL: "Not essential", CandidateSEP.NOT_YET_EVALUATED: "Not yet evaluated"}
FORMULA_TRIGGERS = ("=", "+", "-", "@")


@dataclass
class SpecsReport:
    rows_read: int = 0
    rows_matched: int = 0
    mappings_added: int = 0
    fields_filled: int = 0
    differences_flagged: int = 0
    unchanged_rows: int = 0
    not_in_portal: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    committed: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


def _key(text) -> str:
    return " ".join(str(text or "").split()).casefold()


def release_code(value) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    m = re.search(r"(\d+)", text)
    return f"Rel-{m.group(1)}" if m else None


# --- Template -------------------------------------------------------------------------------


def build_template(db: Session) -> bytes:
    inventions = db.scalars(
        select(Invention)
        .options(selectinload(Invention.release_mappings).selectinload(ReleaseMapping.release),
                 selectinload(Invention.families))
        .order_by(Invention.irn_value.is_(None), Invention.irn_value, Invention.id)
    ).all()
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    for i, (_, header, width) in enumerate(TEMPLATE_COLUMNS, start=1):
        cell = ws.cell(row=1, column=i, value=header)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="F2F2F2")
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "D2"

    def put(values: dict) -> None:
        r = ws.max_row + 1
        for i, (name, _, _) in enumerate(TEMPLATE_COLUMNS, start=1):
            value = values.get(name)
            cell = ws.cell(row=r, column=i, value=value)
            if isinstance(value, str) and value.startswith(FORMULA_TRIGGERS):
                cell.data_type = "s"
            cell.alignment = Alignment(vertical="top")

    for inv in inventions:
        base = {
            "irn": inv.irn_display,
            "family_number": "; ".join(f.family_number for f in inv.families if f.family_number) or None,
            "title": inv.title,
        }
        mappings = sorted(inv.release_mappings, key=lambda m: (m.release.sort_order, m.id))
        for m in mappings or [None]:
            if m is None:
                put(base)
                continue
            put({**base, "release": m.release.code, "ts_number": m.ts_number, "ts_version": m.ts_version,
                 "clause": m.clause, "mapping_type": m.mapping_type.value.title() if m.mapping_type else None,
                 "candidate_sep": CANDIDATE_LABELS[m.candidate_sep], "claim_chart_ref": m.claim_chart_ref,
                 "assessment_notes": m.assessment_notes})
    ws.auto_filter.ref = f"A1:{get_column_letter(len(TEMPLATE_COLUMNS))}{ws.max_row}"

    help_ws = wb.create_sheet("How to fill in")
    help_ws.column_dimensions["A"].width = 110
    for line in [
        "One row per invention and release (add rows for further releases or specs).",
        "Internal Reference Number identifies the invention; only inventions already in IPMS-SEP are updated.",
        "Release: e.g. Rel-18 or 18. TS number: e.g. 38.331. Version: e.g. 18.2.0. Clause: e.g. 5.3.10.",
        "Mapping type: Full or Partial. Candidate SEP: Yes, Under evaluation, Not essential or Not yet evaluated.",
        "Nothing already in the tool is overwritten: different values are flagged on the invention for review.",
        "The Title column is only there to help you; it is not imported.",
    ]:
        help_ws.append([line])
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# --- Import --------------------------------------------------------------------------------


def _read_rows(content: bytes) -> tuple[list[tuple[int, dict]], list[str]]:
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ImportFileError("This is not an Excel (.xlsx) file.") from exc
    try:
        ws = wb[SHEET] if SHEET in wb.sheetnames else wb.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        header = [_key(h) for h in next(rows, ())]
        index: dict[str, int] = {}
        for name, accepted in HEADERS.items():
            for text in accepted:
                if text in header:
                    index[name] = header.index(text)
                    break
        if not {"irn", "family_number", "file_number"} & index.keys():
            raise ImportFileError(
                "No column identifies the IP. Add an 'Internal Reference Number' column "
                "(or 'Family number' / 'Internal file number')."
            )
        if not {"release", "ts_number", "clause"} & index.keys():
            raise ImportFileError("No 'Release', 'TS number' or 'Clause' column found.")
        warnings = []
        if "release" not in index:
            warnings.append("No 'Release' column: rows are matched to the invention's only release mapping, if it has one.")
        out = []
        for n, values in enumerate(rows, start=2):
            row = {name: (values[i] if i < len(values) else None) for name, i in index.items()}
            if all(clean_text(v) is None for v in row.values()):
                continue
            out.append((n, row))
        return out, warnings
    finally:
        wb.close()


class _Flagger(_FlagHelper):
    """Re-uses the IP DBMS import's 'fill or flag' rule and report counters."""

    def __init__(self, db: Session, report: SpecsReport):  # noqa: D107 - no Importer setup needed
        self.db = db
        self.report = report
        self.created: set[int] = set()


def import_specs(db: Session, content: bytes, *, commit: bool) -> SpecsReport:
    with not_shared(db):
        return _import_specs(db, content, commit=commit)


def _import_specs(db: Session, content: bytes, *, commit: bool) -> SpecsReport:
    rows, warnings = _read_rows(content)
    report = SpecsReport(rows_read=len(rows), warnings=warnings)
    flagger = _Flagger(db, report)
    releases = {r.code: r for r in db.scalars(select(Release))}
    by_irn = {_key(i.irn_value): i for i in db.scalars(select(Invention).where(Invention.irn_value.is_not(None)))}
    by_family = {_key(f.family_number): f.invention
                 for f in db.scalars(select(PatentFamily).where(PatentFamily.family_number.is_not(None)))}
    by_file = {_key(p.internal_file_number): p.family.invention
               for p in db.scalars(select(Patent).where(Patent.internal_file_number.is_not(None)))}
    by_pending = {_key(i.irn_display): i for i in db.scalars(select(Invention).where(Invention.irn_value.is_(None)))}

    for n, row in rows:
        refs = [norm_number(row.get("irn")), norm_number(row.get("family_number")), norm_number(row.get("file_number"))]
        inv = None
        for ref in refs[0].split(";") if refs[0] else []:
            inv = inv or by_irn.get(_key(ref)) or by_pending.get(_key(ref))
        for ref in (refs[1] or "").split(";"):
            inv = inv or by_family.get(_key(ref))
        inv = inv or by_file.get(_key(refs[2]))
        if inv is None:
            label = next((r for r in refs if r), f"row {n}")
            report.not_in_portal.append(f"Row {n}: {label}")
            continue
        report.rows_matched += 1

        code = release_code(row.get("release"))
        ts = clean_text(row.get("ts_number"))
        values = {
            "ts_number": ts,
            "ts_version": clean_text(row.get("ts_version")),
            "clause": clean_text(row.get("clause")),
            "claim_chart_ref": clean_text(row.get("claim_chart_ref")),
            "assessment_notes": clean_text(row.get("assessment_notes")),
        }
        mtype = _key(row.get("mapping_type"))
        values["mapping_type"] = MappingType(mtype) if mtype in ("full", "partial") else None
        if mtype and values["mapping_type"] is None:
            report.warnings.append(f"Row {n}: mapping type '{row.get('mapping_type')}' not understood (use Full or Partial).")
        cand = _key(row.get("candidate_sep"))
        candidate = CANDIDATE_WORDS.get(cand)
        if cand and candidate is None:
            report.warnings.append(f"Row {n}: candidate SEP '{row.get('candidate_sep')}' not understood.")

        if code is None and candidate is None and not any(values.values()):
            report.unchanged_rows += 1  # a template row nobody filled in
            continue
        if code is None:
            if len(inv.release_mappings) == 1:
                mapping = inv.release_mappings[0]
            else:
                report.warnings.append(f"Row {n} ({inv.irn_display}): no release given; skipped.")
                continue
        else:
            release = releases.get(code)
            if release is None:
                report.warnings.append(f"Row {n}: release {code} is not in the release list; skipped.")
                continue
            same_release = [m for m in inv.release_mappings if m.release is release or m.release_id == release.id]
            mapping = (next((m for m in same_release if ts and _same(m.ts_number, ts)), None)
                       or next((m for m in same_release if not m.ts_number), None)
                       or (same_release[0] if same_release and not ts else None))
            if mapping is None:
                if not any(v for v in values.values()) and candidate is None:
                    report.unchanged_rows += 1
                    continue
                inv.release_mappings.append(ReleaseMapping(
                    release=release, candidate_sep=candidate or CandidateSEP.NOT_YET_EVALUATED, **values))
                report.mappings_added += 1
                continue

        before = (report.fields_filled, report.differences_flagged)
        label = f"{mapping.release.code} · "
        names = {"ts_number": "TS number", "ts_version": "Version", "clause": "Clause", "mapping_type": "Mapping type",
                 "claim_chart_ref": "Claim chart reference", "assessment_notes": "Assessment notes"}
        for attr, value in values.items():
            flagger.fill_or_flag(inv, mapping, attr, value, label + names[attr])
        if candidate is not None and mapping.candidate_sep != candidate:
            if mapping.candidate_sep == CandidateSEP.NOT_YET_EVALUATED:
                mapping.candidate_sep = candidate  # "not yet evaluated" counts as empty
                report.fields_filled += 1
            else:
                flagger.flag(inv, mapping, "candidate_sep", label + "Candidate SEP", mapping.candidate_sep, candidate)
        if before == (report.fields_filled, report.differences_flagged):
            report.unchanged_rows += 1

    db.flush()
    if commit:
        db.commit()
        report.committed = True
    else:
        db.rollback()
    return report
