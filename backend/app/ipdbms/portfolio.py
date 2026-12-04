"""WCT portfolio workbook: essentiality mapping and portfolio status of IPs already in the tool.

Every sheet with an "Internal file number" column is read; the sheet name is the filing's
portfolio category (e.g. Granted, Priorities, Nationalization, Rest). Per row:

- The filing is matched on its internal file number; a filing not yet in the tool (typically
  the PCT application itself) is added to its family when the family is (matched on family
  number). A PCT publication listed on a national phase row goes to the family's PCT filing. Rows whose family isn't in
  the tool are listed and skipped: this sheet never creates inventions or families.
- Portfolio category, national phase entry date, filing date and numbers: empty fields are
  filled, different values flagged for review (never overwritten).
- Essentiality mapping (SSO/SDO group, release, study/work item or standard numbers,
  part/section, relevance): one release mapping per release and specification, holding
  its clauses. "Rel19/20" means Rel-19 and Rel-20; "TS38.331: 5.5.1, 6.3.2" lines give the
  clauses per specification. New mappings start as candidate SEP "Under evaluation".
  Relevance text is added to the assessment notes (appended, never replacing them); for a
  row without a release it becomes a note on the filing.
"""

import hashlib
import re
from dataclasses import asdict, dataclass, field
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..enums import CandidateSEP, FamilyNumberKind, NoteSource, PatentStatus
from ..models import FilingNote, Patent, PatentFamily, Release, ReleaseMapping
from ..sync.capture import not_shared
from .apply import Importer, _same
from .parse import SHEET, ImportFileError, clean_text, norm_number, office_and_kind, to_date

COLUMNS = {  # our name -> header text the column starts with (case-insensitive)
    "file_number": ("internal file number",),
    "disclosure": ("invention disclosures / internal file number", "internal file number (invention disclosure)"),
    "family_number": ("family / internal file number",),
    "sdo_group": ("sso/sdo",),
    "release": ("release",),
    "specs": ("study/work item or standard no",),
    "sections": ("part/section",),
    "relevance": ("relevance",),
    "priority_date": ("priority date",),
    "filing_date": ("effective filing date",),
    "national_phase_due": ("national phase entry",),
    "title": ("title",),
    "publication_number": ("publication number",),
    "grant_number": ("grant number",),
    "lead_inventor": ("lead inventor",),
    "claim_1": ("family / claim 1",),
}
EXACT = {"file_number"}  # "Internal file number" must not match "Internal file number (invention disclosure)"

_SPEC = re.compile(r"\b(T[SR])\s*(\d{2}\.\d{3})\b", re.I)
_PREFIXED = re.compile(r"^\s*(T[SR])\s*(\d{2}\.\d{3})\s*:\s*(.*)$", re.I | re.S)


@dataclass
class PortfolioReport:
    rows_read: int = 0
    rows_matched: int = 0
    filings_added: int = 0
    numbers_added: int = 0
    mappings_added: int = 0
    notes_added: int = 0
    fields_filled: int = 0
    differences_flagged: int = 0
    unchanged_rows: int = 0
    by_sheet: dict[str, int] = field(default_factory=dict)
    not_in_portal: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    committed: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


# --- Parsing the mapping cells --------------------------------------------------------------


def parse_releases(value) -> list[str]:
    """'Rel19/20' -> Rel-19, Rel-20; 'Rel 21+' -> Rel-21."""
    text = clean_text(value) or ""
    return list(dict.fromkeys(f"Rel-{n}" for n in re.findall(r"\d+", text) if 8 <= int(n) <= 40))


def spec_name(prefix: str, number: str) -> str:
    """TS numbers are stored bare (38.331), as everywhere in the tool; TRs keep their prefix."""
    return number if prefix.upper() == "TS" else f"TR {number}"


def parse_specs(value) -> tuple[list[str], str | None]:
    """(specifications, work items) from 'TS38.331 / TS38.300' or 'NR_AIML_air; TR 38.843'."""
    text = clean_text(value) or ""
    specs = [spec_name(p, n) for p, n in _SPEC.findall(text)]
    rest = _SPEC.sub(" ", text)
    items = [t.strip() for t in re.split(r"[\n;,/]+", rest) if t.strip()]
    return list(dict.fromkeys(specs)), "; ".join(items) or None


def tidy_clauses(text: str) -> str | None:
    parts = [p.strip() for p in re.split(r"\s*,\s*", text.strip()) if p.strip()]
    return ", ".join(parts) or None


def parse_sections(value, specs: list[str]) -> tuple[dict[str | None, str], list[str]]:
    """'TS38.331: 5.5.1,6.3.2' lines -> {spec: clauses}. Unprefixed clauses belong to the only spec."""
    out: dict[str | None, list[str]] = {}
    warnings: list[str] = []
    for line in (clean_text(value) or "").split("\n"):
        if not line.strip():
            continue
        m = _PREFIXED.match(line)
        if m:
            key: str | None = spec_name(m.group(1), m.group(2))
            clauses = m.group(3)
        else:
            key = specs[0] if len(specs) == 1 else None
            clauses = line
            if len(specs) > 1:
                warnings.append(f"clauses '{line.strip()}' don't say which specification they belong to")
        tidy = tidy_clauses(clauses)
        if tidy:
            out.setdefault(key, []).append(tidy)
    return {k: ", ".join(v) for k, v in out.items()}, warnings


# --- Import ----------------------------------------------------------------------------------


def _header_index(header: list[str]) -> dict[str, int]:
    index: dict[str, int] = {}
    for name, starts in COLUMNS.items():
        for i, h in enumerate(header):
            if (h in starts) if name in EXACT else h.startswith(starts):
                index.setdefault(name, i)
                break
    return index


class PortfolioImporter(Importer):
    def __init__(self, db: Session, report: PortfolioReport):  # noqa: D107 - only what the helpers need
        self.db = db
        self.report = report
        self.created: set[int] = set()
        self.releases = {r.code: r for r in db.scalars(select(Release))}
        self.patents = {p.internal_file_number: p for p in db.scalars(
            select(Patent).where(Patent.internal_file_number.is_not(None)).options(selectinload(Patent.notes)))}
        self.families = {f.family_number: f for f in db.scalars(
            select(PatentFamily).where(PatentFamily.family_number.is_not(None)))}

    def run(self, content: bytes) -> PortfolioReport:
        try:
            wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001
            raise ImportFileError("This is not an Excel (.xlsx) file.") from exc
        try:
            if SHEET in wb.sheetnames:
                raise ImportFileError("This is the IP DBMS export: import it under the IP DBMS export tab.")
            sheets = 0
            for ws in wb.worksheets:
                rows = ws.iter_rows(values_only=True)
                header = [" ".join(str(h or "").split()).casefold() for h in next(rows, ())]
                index = _header_index(header)
                if "file_number" not in index or "family_number" not in index:
                    continue
                sheets += 1
                category = ws.title.strip()
                for n, values in enumerate(rows, start=2):
                    row = {k: (values[i] if i < len(values) else None) for k, i in index.items()}
                    if not norm_number(row["file_number"]):
                        continue
                    self.report.rows_read += 1
                    self.import_row(category, n, row)
            if not sheets:
                raise ImportFileError(
                    "No sheet with 'Internal file number' and 'Family / Internal file number' columns found."
                )
        finally:
            wb.close()
        self.db.flush()
        return self.report

    def import_row(self, category: str, n: int, row: dict) -> None:
        r = self.report
        file_number = norm_number(row["file_number"])
        where = f"{category} row {n}: {file_number}"
        patent = self.patents.get(file_number)
        family = patent.family if patent else self.families.get(norm_number(row["family_number"]))
        if family is None:
            r.not_in_portal.append(where)
            return
        r.rows_matched += 1
        r.by_sheet[category] = r.by_sheet.get(category, 0) + 1
        inv = family.invention
        before = (r.fields_filled, r.differences_flagged, r.filings_added, r.mappings_added, r.notes_added,
                  r.numbers_added)

        values = {
            "portfolio_category": category[:40],
            "national_phase_due": to_date(row.get("national_phase_due")),
            "filing_date": to_date(row.get("filing_date")),
        }
        title = clean_text(row.get("title"))
        if patent is None:
            office, kind = office_and_kind(file_number, None)
            # A PCT application whose national phases are already in the tool is done.
            done = office == "WO" and any(p.kind == "PCT national phase" for p in family.patents)
            patent = self.new(Patent(internal_file_number=file_number, office=office, kind=kind,
                                     title=title[:500] if title else None,
                                     status=PatentStatus.COMPLETED if done else PatentStatus.PENDING, **values))
            family.patents.append(patent)
            self.patents[file_number] = patent
            r.filings_added += 1
        else:
            labels = {"portfolio_category": "Portfolio category", "national_phase_due": "National phase entry",
                      "filing_date": "Filing date"}
            for attr, value in values.items():
                self.fill_or_flag(inv, patent, attr, value, f"{file_number} · {labels[attr]}")
            if title and not patent.title:  # titles differ in wording between lists: fill only
                patent.title = title[:500]
                r.fields_filled += 1

        self.fill_or_flag(inv, family, "priority_date", to_date(row.get("priority_date")),
                          f"Family {family.family_number} · Priority date")
        claim = clean_text(row.get("claim_1"))
        if claim and not family.claim_1:
            family.claim_1 = claim
            r.fields_filled += 1
        lead = clean_text(row.get("lead_inventor"))
        if lead and not inv.lead_inventor:
            inv.lead_inventor = lead
            r.fields_filled += 1
        publication = norm_number(row.get("publication_number"))
        if publication and publication.upper().startswith("WO") and patent.office != "WO":
            # National phase rows list the PCT publication: it belongs to the family's PCT filing.
            pct = next((p for p in family.patents if p.office == "WO"), None)
            if pct is not None:
                self.import_number(inv, family, pct, FamilyNumberKind.PUBLICATION, publication, None)
        else:
            self.import_number(inv, family, patent, FamilyNumberKind.PUBLICATION, publication, None)
        self.import_number(inv, family, patent, FamilyNumberKind.GRANT, norm_number(row.get("grant_number")), None)

        self.import_mapping(inv, patent, where, row)
        after = (r.fields_filled, r.differences_flagged, r.filings_added, r.mappings_added, r.notes_added,
                 r.numbers_added)
        if before == after:
            r.unchanged_rows += 1

    def import_mapping(self, inv, patent: Patent, where: str, row: dict) -> None:
        sdo = clean_text(row.get("sdo_group"))
        releases = parse_releases(row.get("release"))
        specs, work_item = parse_specs(row.get("specs"))
        sections, warnings = parse_sections(row.get("sections"), specs)
        relevance = clean_text(row.get("relevance"))
        for w in warnings:
            self.report.warnings.append(f"{where}: {w}.")
        for spec in sections:
            if spec and spec not in specs:
                specs.append(spec)  # named only in the part/section column
                if specs != [spec]:
                    self.report.warnings.append(
                        f"{where}: clauses given for {spec}, which isn't in the standard number column; "
                        "imported as written, please check.")
        if not (sdo or releases or specs or sections or relevance):
            return
        if not releases:
            if specs or sections:
                self.report.warnings.append(f"{where}: specifications given without a release; kept as a note.")
            self.add_note(inv, patent, "Essentiality mapping (WCT portfolio)", "\n".join(filter(None, [
                f"SSO/SDO: {sdo}" if sdo else None,
                f"Standard / work item: {', '.join(specs + ([work_item] if work_item else []))}"
                if specs or work_item else None,
                "Part/section: " + "; ".join(f"{k + ': ' if k else ''}{v}" for k, v in sections.items())
                if sections else None,
                relevance,
            ])))
            return

        for code in releases:
            release = self.releases.get(code)
            if release is None:
                self.report.warnings.append(f"{where}: release {code} is not in the release list; skipped.")
                continue
            for spec in specs or [None]:
                # Clauses without a specification go with the first one (a warning was given).
                first = specs[0] if specs else None
                clause = sections.get(spec) or (sections.get(None) if spec == first else None)
                self.upsert_mapping(inv, release, spec, clause, sdo, work_item, relevance)

    def upsert_mapping(self, inv, release, spec, clause, sdo, work_item, relevance) -> None:
        same_release = [m for m in inv.release_mappings if m.release is release or m.release_id == release.id]
        mapping = (next((m for m in same_release if spec and _same(m.ts_number, spec)), None)
                   or next((m for m in same_release if not m.ts_number), None)
                   or (same_release[0] if same_release and not spec else None))
        if mapping is None:
            inv.release_mappings.append(self.new(ReleaseMapping(
                release=release, ts_number=spec, clause=clause, sdo_group=sdo, work_item=work_item,
                candidate_sep=CandidateSEP.UNDER_EVALUATION, assessment_notes=relevance,
            )))
            self.report.mappings_added += 1
            return
        if id(mapping) in self.created:
            return  # made from an earlier row of the same family in this file
        label = f"{release.code}{' · TS ' + spec if spec else ''} · "
        for attr, value, name in (("ts_number", spec, "TS number"), ("clause", clause, "Clause"),
                                  ("sdo_group", sdo, "SSO/SDO group"), ("work_item", work_item, "Work item")):
            self.fill_or_flag(inv, mapping, attr, value, label + name)
        if mapping.candidate_sep == CandidateSEP.NOT_YET_EVALUATED:
            mapping.candidate_sep = CandidateSEP.UNDER_EVALUATION
            self.report.fields_filled += 1
        if relevance and relevance not in (mapping.assessment_notes or ""):
            mapping.assessment_notes = "\n".join(filter(None, [mapping.assessment_notes, relevance]))
            self.report.fields_filled += 1

    def add_note(self, inv, patent: Patent, name: str, text: str) -> None:
        fingerprint = hashlib.sha256(f"wct\x1f{name}\x1f{' '.join(text.split())}".encode()).hexdigest()
        if any(n.fingerprint == fingerprint for n in patent.notes):
            return
        note = FilingNote(name=name, description=text, source=NoteSource.WCT_PORTFOLIO, fingerprint=fingerprint,
                          is_action=False)
        patent.notes.append(note)
        inv.notes.append(note)
        self.report.notes_added += 1


def import_portfolio(db: Session, content: bytes, *, commit: bool) -> PortfolioReport:
    with not_shared(db):
        report = PortfolioImporter(db, PortfolioReport()).run(content)
        if commit:
            db.commit()
            report.committed = True
        else:
            db.rollback()
    return report
