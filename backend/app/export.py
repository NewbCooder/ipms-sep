"""Excel export, built with openpyxl.

Every data sheet has the Internal Reference Number in column A (the placeholder
IRN-PENDING-xxxxx when none has been issued). Attachments are listed by file
name and never embedded. Text typed by users is always written as plain text,
so nothing in a cell can run as an Excel formula.
"""

from collections.abc import Iterable, Sequence
from datetime import date, datetime, timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .config import get_settings
from .models import Attachment, Invention, utcnow

LABELS = {
    "first_filing": "First filing",
    "subsequent_filing": "Subsequent filing",
    "under_review": "Under review",
    "granted": "Granted",
    "declined": "Declined",
    "abandoned": "Abandoned",
    "yes": "Yes",
    "under_evaluation": "Under evaluation",
    "not_essential": "Not essential",
    "not_yet_evaluated": "Not yet evaluated",
    "full": "Full",
    "partial": "Partial",
    "not_reported": "Not reported",
    "publication": "Publication",
    "grant": "Grant",
    "national_phase": "National phase",
    "pending": "Pending",
    "refused": "Refused",
    "lapsed": "Lapsed",
    "withdrawn": "Withdrawn",
    "completed": "Completed",
    "first": "First filing",
    "subsequent": "Subsequent filing",
    "ip_team": "IP team",
    "inventor": "Inventor",
    "open": "Open",
    "done": "Done",
    "ip_dbms": "IP DBMS",
    "wct_portfolio": "WCT portfolio",
    "manual": "Entered in this tool",
}

# A cell starting with one of these could be read by Excel as a formula.
FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")

HEADER_FONT = Font(bold=True)
HEADER_FILL = PatternFill("solid", fgColor="F2F2F2")


def label(value) -> str | None:
    if value is None:
        return None
    raw = getattr(value, "value", value)
    return LABELS.get(raw, str(raw))


def yes_no(value: bool) -> str:
    return "Yes" if value else "No"


def irn_status(inv: Invention) -> str:
    if not inv.irn_value:
        return "Pending"
    return "Verified" if inv.irn_verified else "Unverified"


def joined(values: Iterable[str | None]) -> str | None:
    items = [v for v in values if v]
    return "; ".join(dict.fromkeys(items)) or None


def to_excel(value):
    """Excel can't store time zones: datetimes become naive UTC."""
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class Sheet:
    def __init__(self, wb: Workbook, title: str, columns: Sequence[tuple[str, int]]):
        self.ws: Worksheet = wb.create_sheet(title)
        self.rows = 0
        for i, (name, width) in enumerate(columns, start=1):
            cell = self.ws.cell(row=1, column=i, value=name)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            self.ws.column_dimensions[get_column_letter(i)].width = width
        self.ws.freeze_panes = "B2"  # header row and the IRN column stay visible
        self.width = len(columns)

    def add(self, values: Sequence, links: dict[int, str] | None = None) -> None:
        self.rows += 1
        r = self.rows + 1
        for i, value in enumerate(values, start=1):
            cell: Cell = self.ws.cell(row=r, column=i)
            value = to_excel(value)
            cell.value = value
            if isinstance(value, str) and value.startswith(FORMULA_TRIGGERS):
                cell.data_type = "s"  # store as text, never as a formula
            elif isinstance(value, datetime):
                cell.number_format = "yyyy-mm-dd hh:mm"
            elif isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
            cell.alignment = Alignment(vertical="top", wrap_text=isinstance(value, str) and len(value) > 40)
        for col, url in (links or {}).items():
            cell = self.ws.cell(row=r, column=col)
            cell.hyperlink = url
            cell.style = "Hyperlink"

    def finish(self) -> None:
        self.ws.auto_filter.ref = f"A1:{get_column_letter(self.width)}{self.rows + 1}"


def _download_link(attachment: Attachment | None) -> str | None:
    base = get_settings().public_base_url
    if not base or attachment is None:
        return None
    return f"{base.rstrip('/')}/api/attachments/{attachment.id}/download"


def build_workbook(
    inventions: list[Invention],
    users: dict[int, str],
    exported_by: str,
    scope: str,
    filters: dict,
) -> bytes:
    def user(uid: int | None) -> str | None:
        return users.get(uid) if uid is not None else None

    wb = Workbook()
    about = wb.active
    about.title = "About"

    summary = Sheet(wb, "Summary", [
        ("Internal Reference Number", 24), ("IRN status", 12), ("Additional reference", 20), ("Title", 40),
        ("Decision status", 15), ("Owner", 18), ("Assignee", 18), ("Release", 10), ("Candidate SEP", 17), ("Mapping type", 12),
        ("TS", 10), ("Version", 10), ("Clause", 10), ("CR", 16), ("Claim chart", 28), ("ETSI declared", 12),
        ("Declaration numbers", 22), ("FRAND", 8), ("Declaration scope", 16), ("Application numbers", 24),
        ("Open corporate mismatches", 14),
    ])
    inv_sheet = Sheet(wb, "Inventions", [
        ("Internal Reference Number", 24), ("IRN status", 12), ("Additional reference", 20), ("Title", 40),
        ("Description", 50), ("Decision status", 15), ("Inventors", 36), ("Lead inventor", 20),
        ("CSI labels", 30), ("Tech cluster (1st level)", 30), ("Tech cluster (2nd level)", 24),
        ("Tech cluster (3rd level)", 30), ("Owner", 18), ("Assignee", 18), ("Related to existing disclosure", 14),
        ("Existing disclosure number", 22), ("Linked invention in this tool", 24), ("What is new", 50),
        ("Application numbers", 24), ("Publication numbers", 24), ("Grant numbers", 24),
        ("National-phase numbers", 24), ("Documents", 40), ("Open IP team actions", 12),
        ("Open inventor actions", 12), ("Created (UTC)", 17), ("Updated (UTC)", 17),
    ])
    families = Sheet(wb, "Patent Families", [
        ("Internal Reference Number", 24), ("Family", 8), ("Family number", 12), ("Priority date", 12),
        ("Disclosure numbers", 22), ("Application number (first filing)", 22), ("Family filing date", 14),
        ("Internal file number", 18), ("Filing", 16), ("Office", 8), ("Kind", 16), ("Application number", 20),
        ("Filed", 12), ("Title as filed", 40), ("Status", 12), ("Workflow status", 30),
        ("Additional reference", 20), ("Next annuity", 10), ("Next annuity due", 12), ("Portfolio category", 16),
        ("National phase entry", 12), ("Numbers", 40),
        ("Claim 1", 60),
    ])
    notes_sheet = Sheet(wb, "Notes & Action Items", [
        ("Internal Reference Number", 24), ("Internal file number", 18), ("Date", 12), ("Note", 40),
        ("Remark", 50), ("Action item", 10), ("Owner", 12), ("Status", 10), ("Closed by", 18),
        ("Closed (UTC)", 17), ("Source", 14),
    ])
    standardization = Sheet(wb, "Standardization", [
        ("Internal Reference Number", 24), ("Title", 40), ("Release", 10), ("TS", 10), ("Version", 10),
        ("Clause", 24), ("Claims map", 12), ("Claim chart", 30), ("CR", 16), ("SSO/SDO group", 12),
        ("Study / work item", 24),
    ])
    assessments = Sheet(wb, "Release Assessments", [
        ("Internal Reference Number", 24), ("Release", 10), ("Candidate SEP", 17), ("Mapping type", 12),
        ("TS", 10), ("CR", 16), ("Assessment notes", 50),
    ])
    declarations = Sheet(wb, "ETSI Declarations", [
        ("Internal Reference Number", 24), ("Declaration number", 22), ("Date", 12), ("FRAND", 8),
        ("Scope", 14), ("Relevant specs", 24), ("Documents", 40),
    ])
    contributions = Sheet(wb, "Contributions", [
        ("Internal Reference Number", 24), ("TDoc number", 18), ("Title", 40), ("Working group", 12),
        ("Meeting", 16), ("Status", 12), ("Resulting CRs", 30),
    ])

    for inv in inventions:
        irn = inv.irn_display
        files = {a.id: a for a in inv.attachments}
        app_numbers = joined(f.application_number for f in inv.families)
        numbers_of = lambda kind: joined(n.number for f in inv.families for n in f.numbers if n.kind.value == kind)  # noqa: E731
        mappings = sorted(inv.release_mappings, key=lambda m: (m.release.sort_order, m.id))

        def cr_text(m) -> str | None:
            return f"TS {m.change_request.spec_number} CR{m.change_request.cr_number}" if m.change_request else None

        def chart(m) -> tuple[str | None, str | None]:
            attachment = files.get(m.claim_chart_attachment_id) if m.claim_chart_attachment_id else None
            if attachment:
                return attachment.filename, _download_link(attachment)
            return m.claim_chart_ref, None

        decls = inv.etsi_declarations
        decl_cols = [
            yes_no(bool(decls)),
            joined(d.declaration_number for d in decls),
            yes_no(any(d.frand_commitment for d in decls)) if decls else None,
            joined(label(d.scope) for d in decls),
        ]
        head = [irn, irn_status(inv), inv.additional_reference, inv.title, label(inv.decision_status),
                user(inv.owner_id), user(inv.assignee_id)]

        # Summary: one row per release (one row even when no release is assessed yet).
        for m in mappings or [None]:
            if m is None:
                summary.add(head + [None] * 8 + decl_cols + [app_numbers, inv.open_mismatch_count])
                continue
            chart_name, chart_link = chart(m)
            summary.add(
                head
                + [m.release.code, label(m.candidate_sep), label(m.mapping_type), m.ts_number, m.ts_version,
                   m.clause, cr_text(m), chart_name]
                + decl_cols
                + [app_numbers, inv.open_mismatch_count],
                links={15: chart_link} if chart_link else None,
            )

        inv_sheet.add([
            irn, irn_status(inv), inv.additional_reference, inv.title, inv.description,
            label(inv.decision_status), joined(inv.inventors or []), inv.lead_inventor, inv.csi_labels,
            inv.tech_cluster_1, inv.tech_cluster_2, inv.tech_cluster_3, user(inv.owner_id),
            user(inv.assignee_id), yes_no(inv.related_to_existing), inv.related_disclosure_number,
            inv.related_invention.irn_display if inv.related_invention else None, inv.what_is_new,
            app_numbers, numbers_of("publication"), numbers_of("grant"), numbers_of("national_phase"),
            joined(a.filename for a in inv.attachments), inv.open_ip_team_actions, inv.open_inventor_actions,
            inv.created_at, inv.updated_at,
        ])

        for n, fam in enumerate(inv.families, start=1):
            def numbers_text(nums) -> str | None:
                return joined(f"{label(x.kind)}: {x.number}" for x in nums)

            fam_head = [irn, n, fam.family_number, fam.priority_date, fam.disclosure_numbers,
                        fam.application_number, fam.filing_date]
            # First filing first, then the subsequent filings in filing order.
            ordered = sorted(fam.patents, key=lambda p: (p.filing_role != "first", p.filing_date or date.max, p.id))
            for p in ordered:
                own = [x for x in fam.numbers if x.patent_id == p.id]
                families.add(fam_head + [
                    p.internal_file_number, label(p.filing_role), p.office, p.kind, p.application_number,
                    p.filing_date, p.title, label(p.status), p.workflow_status, p.additional_reference,
                    p.next_annuity, p.next_annuity_due, p.portfolio_category, p.national_phase_due,
                    numbers_text(own), fam.claim_1,
                ])
            loose = [x for x in fam.numbers if x.patent_id is None]
            if loose or not fam.patents:
                families.add(fam_head + [None] * 14 + [numbers_text(loose), fam.claim_1])

        for note in sorted(inv.notes, key=lambda x: (x.note_date or date.min, x.id)):
            notes_sheet.add([
                irn, note.patent.internal_file_number if note.patent else None, note.note_date, note.name,
                note.description, yes_no(note.is_action), label(note.action_owner), label(note.action_status),
                user(note.done_by_id), note.done_at, label(note.source),
            ])

        for m in mappings:
            if (m.ts_number or m.mapping_type or m.clause or m.claim_chart_attachment_id or m.claim_chart_ref
                    or m.sdo_group or m.work_item):
                chart_name, chart_link = chart(m)
                standardization.add(
                    [irn, inv.title, m.release.code, m.ts_number, m.ts_version, m.clause, label(m.mapping_type),
                     chart_name, cr_text(m), m.sdo_group, m.work_item],
                    links={8: chart_link} if chart_link else None,
                )
            assessments.add([irn, m.release.code, label(m.candidate_sep), label(m.mapping_type), m.ts_number,
                             cr_text(m), m.assessment_notes])

        for d in decls:
            docs = [a.filename for a in d.attachments] + list(d.documents or [])
            declarations.add([irn, d.declaration_number, d.declaration_date, yes_no(d.frand_commitment),
                              label(d.scope), joined(d.relevant_specs or []), joined(docs)])

        for c in inv.contributions:
            contributions.add([irn, c.tdoc_number, c.title, c.working_group, c.meeting, c.status,
                               joined(f"TS {cr.spec_number} CR{cr.cr_number}" for cr in c.change_requests)])

    sheets = [summary, inv_sheet, families, notes_sheet, standardization, assessments, declarations, contributions]
    for sheet in sheets:
        sheet.finish()

    # About sheet: what this file contains, for whoever it gets forwarded to.
    about.column_dimensions["A"].width = 30
    about.column_dimensions["B"].width = 70
    filter_text = "; ".join(f"{k} = {v}" for k, v in filters.items()) or "none"
    rows = [
        ("IPMS-SEP export", None),
        ("Exported (UTC)", to_excel(utcnow())),
        ("Exported by", exported_by),
        ("Scope", scope),
        ("Filters", filter_text),
        ("Inventions", len(inventions)),
        *[(f"Rows in '{s.ws.title}'", s.rows) for s in sheets],
        (None, None),
        ("Key", "Column A of every data sheet is the Internal Reference Number. "
                "IRN-PENDING-… means no number has been issued yet."),
        ("Attachments", "Listed by file name only; files are not included in this workbook."),
    ]
    for r, (key, value) in enumerate(rows, start=1):
        about.cell(row=r, column=1, value=key).font = HEADER_FONT
        cell = about.cell(row=r, column=2, value=value)
        if isinstance(value, str) and value.startswith(FORMULA_TRIGGERS):
            cell.data_type = "s"
        if isinstance(value, datetime):
            cell.number_format = "yyyy-mm-dd hh:mm"
        cell.alignment = Alignment(horizontal="left", wrap_text=True)
    about["A1"].font = Font(bold=True, size=14)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
