"""Read the IP DBMS Excel export ("Property right" sheet) into plain records.

One row of the export is one filing (property right). Rows share a family number
("Family / Internal file number") and an invention disclosure number. Columns are
found by their header text, so their order may change between exports.
"""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from io import BytesIO

from openpyxl import load_workbook

from ..enums import PatentStatus

SHEET = "Property right"

# Our name -> header text in the export.
COLUMNS = {
    "internal_file_number": "Internal file number",
    "family_number": "Family / Internal file number",
    "disclosure_numbers": "Internal file number (invention disclosure)",
    "additional_reference": "Additional file reference",
    "country": "Country code",
    "grant_date": "Grant date",
    "title": "Title",
    "disclosure_title": "Invention disclosures / Title",
    "inventors": "Inventor (invention disclosure)",
    "lead_inventor": "Lead inventor",
    "filing_date": "Effective filing date",
    "priority_date": "Priority date",
    "application_number": "Application number",
    "grant_number": "Grant number (including web link)",
    "publication_number": "Publication number (including web link)",
    "claim_1": "Family / Claim 1",
    "workflow_status": "Workflow status",
    "csi_labels": "Classification / Company Structure Identifier - CSI / All labels / Label name",
    "tech_cluster_1": "Classification / Tech Cluster / All labels / Label name first level",
    "tech_cluster_2": "Classification / Tech Cluster / All labels / Label name second level",
    "tech_cluster_3": "Classification / Tech Cluster / All labels / Label name third level",
    "next_annuity": "Next annuity",
    "next_annuity_due": "Next annuity due date",
    "tasks": "Tasks / Time limits / Time limit name / Creation date / Description",
    "standard": "Family / Linked standard versions / Standard version / Standard",
    "standard_version": "Family / Linked standard versions / Standard version / Standard version",
    "standard_version_status": "Family / Linked standard versions / Standard version / Status of version",
    "declaration_status": "Family / Linked standard versions / Declaration status",
}
REQUIRED = ("internal_file_number", "family_number")


class ImportFileError(ValueError):
    """The file isn't an IP DBMS export we can read."""


@dataclass
class Task:
    name: str
    created: date | None
    description: str | None

    @property
    def fingerprint(self) -> str:
        text = "\x1f".join([" ".join(self.name.split()), self.created.isoformat() if self.created else "",
                            " ".join((self.description or "").split())])
        return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Filing:
    """One row of the export."""

    row: int
    internal_file_number: str
    family_number: str
    disclosure_numbers: list[str]
    additional_reference: str | None
    office: str
    kind: str | None
    title: str | None
    disclosure_title: str | None
    inventors: list[str]
    lead_inventor: str | None
    filing_date: date | None
    priority_date: date | None
    application_number: str | None
    publication_number: str | None
    grant_number: str | None
    grant_date: date | None
    claim_1: str | None
    workflow_status: str | None
    status: PatentStatus
    csi_labels: str | None
    tech_cluster_1: str | None
    tech_cluster_2: str | None
    tech_cluster_3: str | None
    next_annuity: str | None
    next_annuity_due: date | None
    tasks: list[Task]
    releases: list[str]  # our release codes, e.g. "Rel-19"
    standard_note: str | None
    declared: bool


@dataclass
class ParsedExport:
    filings: list[Filing]
    warnings: list[str] = field(default_factory=list)
    export_time: datetime | None = None


# --- Cleaning -------------------------------------------------------------------


def clean_text(value) -> str | None:
    """Excel line-break escapes removed, surrounding blanks trimmed; empty -> None."""
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).replace("_x000D_\n", "\n").replace("_x000D_", "\n").replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n")).strip()
    return text or None


def norm_number(value) -> str | None:
    """Reference numbers with runs of blanks collapsed: '2030P00001  DE' -> '2030P00001 DE'."""
    text = clean_text(value)
    return " ".join(text.split()) if text else None


def to_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def split_list(value) -> list[str]:
    text = clean_text(value)
    if not text:
        return []
    return list(dict.fromkeys(" ".join(p.split()) for p in text.split(";") if p.strip()))


def joined_unique(value) -> str | None:
    """'A; A' -> 'A'. Label columns repeat a value once per label."""
    items = split_list(value)
    return "; ".join(i.lstrip("'") for i in items) or None


# --- Interpreting -------------------------------------------------------------------

_FILE_NUMBER = re.compile(r"^\d{4}P\d{5}\s*(WO|WE|EP)?\s*([A-Z]{2})?\s*\d*$")


def office_and_kind(internal_file_number: str, country: str | None) -> tuple[str, str | None]:
    """From the internal file number's suffix: WO = PCT, WE/EP = European, WOxx = national phase."""
    m = _FILE_NUMBER.match(internal_file_number.replace(" ", ""))
    route, cc = (m.group(1), m.group(2)) if m else (None, None)
    country = (country or cc or "").upper() or None
    if route == "WO":
        return (country, "PCT national phase") if country else ("WO", "PCT")
    if route in ("WE", "EP"):
        if country and country not in ("EP", "EU"):
            return country, "EP validation"
        return "EP", "European"
    return country or "??", "national" if country else None


def patent_status(workflow: str | None, grant_number: str | None) -> PatentStatus:
    w = (workflow or "").casefold()
    if "refused" in w or "revoked" in w:
        return PatentStatus.REFUSED
    if "abandoned" in w or "no national phase" in w:
        return PatentStatus.WITHDRAWN
    if "granted" in w or "maintained" in w or grant_number:
        return PatentStatus.GRANTED
    if "completed" in w:
        return PatentStatus.COMPLETED
    return PatentStatus.PENDING


_TASK = re.compile(r"^(.*?) / (\d{2}\.\d{2}\.\d{4}) /\s?(.*)$", re.S)


def parse_tasks(value) -> list[Task]:
    """'name / 17.09.2026 / remark ; name / ...'. A piece without a date continues the previous remark."""
    text = clean_text(value)
    if not text:
        return []
    tasks: list[Task] = []
    for piece in text.split(" ; "):
        m = _TASK.match(piece.strip())
        if m:
            tasks.append(Task(" ".join(m.group(1).split()), to_date(m.group(2)), clean_text(m.group(3))))
        elif tasks:
            last = tasks[-1]
            last.description = clean_text(f"{last.description or ''} ; {piece}")
        elif piece.strip():
            tasks.append(Task(" ".join(piece.split())[:500], None, None))
    unique: dict[str, Task] = {}
    for t in tasks:
        unique.setdefault(t.fingerprint, t)
    return list(unique.values())


_RELEASE = re.compile(r"release\s*(\d+)", re.I)


def releases_of(value) -> list[str]:
    return list(dict.fromkeys(f"Rel-{m.group(1)}" for m in _RELEASE.finditer(clean_text(value) or "")))


# --- Reading ------------------------------------------------------------------------


def read_export(content: bytes) -> ParsedExport:
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - openpyxl raises many kinds for bad files
        raise ImportFileError("This is not an Excel (.xlsx) file.") from exc
    try:
        if SHEET not in wb.sheetnames:
            raise ImportFileError(f'No "{SHEET}" sheet found. Export from the IP DBMS without renaming the sheet.')
        rows = wb[SHEET].iter_rows(values_only=True)
        header = [clean_text(h) for h in next(rows, ())]
        index = {name: header.index(text) for name, text in COLUMNS.items() if text in header}
        missing = [COLUMNS[c] for c in REQUIRED if c not in index]
        if missing:
            raise ImportFileError(f"Columns missing from the export: {', '.join(missing)}.")

        parsed = ParsedExport(filings=[])
        absent = [text for name, text in COLUMNS.items() if name not in index]
        if absent:
            parsed.warnings.append(f"Columns not in this export (left empty): {', '.join(absent)}.")

        for n, values in enumerate(rows, start=2):
            def get(name):
                i = index.get(name)
                return values[i] if i is not None and i < len(values) else None

            file_number = norm_number(get("internal_file_number"))
            family_number = norm_number(get("family_number"))
            if not file_number and not family_number:
                continue  # blank row
            if not file_number or not family_number:
                parsed.warnings.append(f"Row {n}: skipped, internal file number or family number missing.")
                continue
            office, kind = office_and_kind(file_number, norm_number(get("country")))
            grant_number = norm_number(get("grant_number"))
            workflow = clean_text(get("workflow_status"))
            standards = [s for s in (joined_unique(get("standard")), joined_unique(get("standard_version")),
                                     joined_unique(get("standard_version_status"))) if s]
            declaration = joined_unique(get("declaration_status"))
            parsed.filings.append(Filing(
                row=n,
                internal_file_number=file_number,
                family_number=family_number,
                disclosure_numbers=[" ".join(d.split()) for d in split_list(get("disclosure_numbers"))],
                additional_reference=clean_text(get("additional_reference")),
                office=office,
                kind=kind,
                title=clean_text(get("title")),
                disclosure_title=" ".join((clean_text(get("disclosure_title")) or "").split()) or None,
                inventors=split_list(get("inventors")),
                lead_inventor=clean_text(get("lead_inventor")),
                filing_date=to_date(get("filing_date")),
                priority_date=to_date(get("priority_date")),
                application_number=norm_number(get("application_number")),
                publication_number=norm_number(get("publication_number")),
                grant_number=grant_number,
                grant_date=to_date(get("grant_date")),
                claim_1=clean_text(get("claim_1")),
                workflow_status=workflow,
                status=patent_status(workflow, grant_number),
                csi_labels=joined_unique(get("csi_labels")),
                tech_cluster_1=joined_unique(get("tech_cluster_1")),
                tech_cluster_2=joined_unique(get("tech_cluster_2")),
                tech_cluster_3=joined_unique(get("tech_cluster_3")),
                next_annuity=clean_text(get("next_annuity")),
                next_annuity_due=to_date(get("next_annuity_due")),
                tasks=parse_tasks(get("tasks")),
                releases=releases_of(get("standard_version")),
                standard_note=("IP DBMS: " + ", ".join(standards + ([declaration] if declaration else [])))
                if standards or declaration else None,
                declared=bool(declaration and "declared" in declaration.casefold()
                              and "not declared" not in declaration.casefold()),
            ))

        if "Search criteria" in wb.sheetnames:
            for key, value, *_ in wb["Search criteria"].iter_rows(values_only=True, max_col=2):
                if key == "Export time" and isinstance(value, datetime):
                    parsed.export_time = value
        return parsed
    finally:
        wb.close()
