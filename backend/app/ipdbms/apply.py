"""Bring an IP DBMS export into the tool: add what is new, never overwrite.

- Filings are matched on the internal file number, families on the family number,
  inventions on the family (if known) or else the invention disclosure number (= the
  Internal Reference Number).
- New inventions, families, filings, numbers, release links and remarks are added.
- An empty field in the tool is filled from the export.
- A field that already holds a different value is NOT changed: the difference is
  flagged on the invention for someone to review (accept the IP DBMS value or keep
  the tool's). A difference that was already reviewed is not flagged again.
- Remarks (tasks) are matched on name, date and text, so importing the same file
  twice adds nothing.
"""

from ..sync.capture import not_shared
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from enum import Enum

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..enums import (
    ActionOwner,
    ActionStatus,
    CandidateSEP,
    DecisionStatus,
    DeclarationScope,
    FamilyNumberKind,
    IRNSource,
    MismatchSource,
    NoteSource,
    PatentStatus,
)
from ..models import (
    CorpMismatch,
    ETSIDeclaration,
    FamilyNumber,
    FilingNote,
    Invention,
    Patent,
    PatentFamily,
    Release,
    ReleaseMapping,
    utcnow,
)
from ..reference.action_rules import OPEN_WINDOW_DAYS, classify
from .parse import Filing, ParsedExport

ENDED = {PatentStatus.WITHDRAWN, PatentStatus.REFUSED, PatentStatus.LAPSED}


@dataclass
class ImportReport:
    rows_read: int = 0
    inventions_added: int = 0
    families_added: int = 0
    filings_added: int = 0
    numbers_added: int = 0
    release_links_added: int = 0
    declarations_added: int = 0
    notes_added: int = 0
    action_items_opened: int = 0
    fields_filled: int = 0
    differences_flagged: int = 0
    unchanged_filings: int = 0
    warnings: list[str] = field(default_factory=list)
    committed: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


def _text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return "; ".join(value) or None
    text = str(value).strip()
    return text or None


def _same(a, b) -> bool:
    norm = lambda v: " ".join((_text(v) or "").split()).casefold()  # noqa: E731
    return norm(a) == norm(b)


def derive_decision_status(filings: list[Filing]) -> DecisionStatus:
    """A suggestion from the filings: granted > all ended > subsequent filings > first filing."""
    if any(f.status == PatentStatus.GRANTED for f in filings):
        return DecisionStatus.GRANTED
    if filings and all(f.status in ENDED for f in filings):
        return DecisionStatus.ABANDONED
    subsequent = any(
        f.filing_date and f.priority_date and f.filing_date != f.priority_date
        or f.kind not in (None, "national")
        for f in filings
    )
    return DecisionStatus.SUBSEQUENT_FILING if subsequent else DecisionStatus.FIRST_FILING


class Importer:
    def __init__(self, db: Session, user_id: int | None, today: date | None = None):
        self.db = db
        self.user_id = user_id
        self.today = today or date.today()
        self.report = ImportReport()
        self.releases = {r.code: r for r in db.scalars(select(Release))}
        self.open_after = self.today - timedelta(days=OPEN_WINDOW_DAYS)
        # Everything is loaded once up front: one export touches most of the portfolio.
        self.families = {
            f.family_number: f
            for f in db.scalars(select(PatentFamily).where(PatentFamily.family_number.is_not(None)))
        }
        self.patents = {
            p.internal_file_number: p
            for p in db.scalars(
                select(Patent).where(Patent.internal_file_number.is_not(None)).options(selectinload(Patent.notes))
            )
        }
        self.inventions = {i.irn_value: i for i in db.scalars(select(Invention).where(Invention.irn_value.is_not(None)))}
        self.created: set[int] = set()  # ids (Python object ids) of objects made in this run
        self.filings_of: dict[int, tuple[Invention, list[Filing]]] = {}

    # --- the "fill or flag" rule ---------------------------------------------------------

    def fill_or_flag(self, inv: Invention, obj, attr: str, incoming, label: str) -> None:
        if incoming is None or incoming == [] or id(obj) in self.created:
            return
        current = getattr(obj, attr)
        if current is None or current == [] or current == "":
            setattr(obj, attr, incoming)
            self.report.fields_filled += 1
            return
        if _same(current, incoming):
            return
        self.flag(inv, obj, attr, label, current, incoming)

    def flag(self, inv: Invention, obj, attr: str, label: str, current, incoming) -> None:
        entity_type, corp_value = type(obj).__name__, _text(incoming)
        if obj.id is None:
            self.db.flush()
        seen = [
            m for m in inv.mismatches
            if m.source == MismatchSource.IP_DBMS_IMPORT and m.entity_type == entity_type
            and m.entity_id == obj.id and m.attribute == attr
        ]
        if any(m.corporate_value == corp_value for m in seen):
            return  # already flagged, or already reviewed
        now = utcnow()
        for m in seen:
            if not m.resolved:  # superseded by the newer value
                m.resolved, m.resolved_at = True, now
        inv.mismatches.append(CorpMismatch(
            source=MismatchSource.IP_DBMS_IMPORT, entity_type=entity_type, entity_id=obj.id, attribute=attr,
            field=label[:200], local_value=_text(current), corporate_value=corp_value, detected_at=now,
        ))
        self.report.differences_flagged += 1

    def new(self, obj):
        self.created.add(id(obj))
        return obj

    # --- run ------------------------------------------------------------------------------

    def run(self, parsed: ParsedExport) -> ImportReport:
        self.report.rows_read = len(parsed.filings)
        self.report.warnings.extend(parsed.warnings)
        seen_numbers: set[str] = set()
        by_family: dict[str, list[Filing]] = defaultdict(list)
        for f in parsed.filings:
            if f.internal_file_number in seen_numbers:
                self.report.warnings.append(f"Row {f.row}: {f.internal_file_number} appears twice; second row skipped.")
                continue
            seen_numbers.add(f.internal_file_number)
            by_family[f.family_number].append(f)

        for family_number, filings in by_family.items():
            self.import_family(family_number, filings)

        # The decision status follows from all of an invention's filings in the export.
        for inv, filings in self.filings_of.values():
            suggested = derive_decision_status(filings)
            if id(inv) in self.created:
                inv.decision_status = suggested
            elif inv.decision_status != suggested:
                self.flag(inv, inv, "decision_status", "Decision status (suggested from IP DBMS filings)",
                          inv.decision_status, suggested)
        self.db.flush()
        return self.report

    def invention_for(self, family_number: str, filings: list[Filing]) -> Invention:
        family = self.families.get(family_number)
        if family is not None:
            return family.invention
        first = filings[0]
        irn = first.disclosure_numbers[0] if first.disclosure_numbers else None
        if irn and irn in self.inventions:
            return self.inventions[irn]

        inv = self.new(Invention(
            title=(first.disclosure_title or first.title or family_number)[:300],
            irn_value=irn,
            irn_source=IRNSource.SYNCED,
            irn_verified=bool(irn),
            decision_status=derive_decision_status(filings),
            owner_id=self.user_id,
        ))
        self.apply_invention_fields(inv, filings)
        self.db.add(inv)
        if irn:
            self.inventions[irn] = inv
        self.report.inventions_added += 1
        return inv

    def apply_invention_fields(self, inv: Invention, filings: list[Filing]) -> None:
        first = filings[0]
        refs = "; ".join(dict.fromkeys(f.additional_reference for f in filings if f.additional_reference))
        values = {
            "title": (first.disclosure_title or "")[:300] or None,
            "additional_reference": refs[:200] or None,
            "inventors": first.inventors or None,
            "lead_inventor": first.lead_inventor,
            "csi_labels": first.csi_labels,
            "tech_cluster_1": first.tech_cluster_1,
            "tech_cluster_2": first.tech_cluster_2,
            "tech_cluster_3": first.tech_cluster_3,
        }
        labels = {
            "title": "Title", "additional_reference": "Additional reference number", "inventors": "Inventors",
            "lead_inventor": "Lead inventor", "csi_labels": "CSI labels", "tech_cluster_1": "Tech cluster (1st level)",
            "tech_cluster_2": "Tech cluster (2nd level)", "tech_cluster_3": "Tech cluster (3rd level)",
        }
        for attr, value in values.items():
            if id(inv) in self.created:
                if value is not None and getattr(inv, attr) in (None, [], ""):
                    setattr(inv, attr, value)
            else:
                self.fill_or_flag(inv, inv, attr, value, labels[attr])

    def import_family(self, family_number: str, filings: list[Filing]) -> None:
        inv = self.invention_for(family_number, filings)
        if id(inv) in self.filings_of:
            # A further family of the same invention. Invention-level fields come from the
            # first family in the export only, so every import compares the same values.
            self.filings_of[id(inv)][1].extend(filings)
        else:
            self.filings_of[id(inv)] = (inv, list(filings))
            if id(inv) not in self.created:
                self.apply_invention_fields(inv, filings)

        family = self.families.get(family_number)
        head = filings[0]
        priority = head.priority_date
        first_filing = next((f for f in filings if f.filing_date and f.filing_date == priority), None)
        disclosures = "; ".join(dict.fromkeys(d for f in filings for d in f.disclosure_numbers)) or None
        if family is None:
            family = self.new(PatentFamily(
                family_number=family_number,
                priority_date=priority,
                disclosure_numbers=disclosures,
                claim_1=head.claim_1,
                application_number=first_filing.application_number if first_filing else None,
                filing_date=first_filing.filing_date if first_filing else None,
            ))
            inv.families.append(family)
            self.families[family_number] = family
            self.report.families_added += 1
        else:
            label = f"Family {family_number}"
            self.fill_or_flag(inv, family, "priority_date", priority, f"{label} · Priority date")
            self.fill_or_flag(inv, family, "disclosure_numbers", disclosures, f"{label} · Disclosure numbers")
            self.fill_or_flag(inv, family, "claim_1", head.claim_1, f"{label} · Claim 1")
            if first_filing:
                self.fill_or_flag(inv, family, "application_number", first_filing.application_number,
                                  f"{label} · Application number (first filing)")
                self.fill_or_flag(inv, family, "filing_date", first_filing.filing_date,
                                  f"{label} · Filing date (first filing)")

        for f in filings:
            self.import_filing(inv, family, f)
        self.import_standards(inv, filings)

    def import_filing(self, inv: Invention, family: PatentFamily, f: Filing) -> None:
        patent = self.patents.get(f.internal_file_number)
        values = {
            "office": f.office, "kind": f.kind, "title": f.title[:500] if f.title else None,
            "application_number": f.application_number, "filing_date": f.filing_date,
            "workflow_status": f.workflow_status, "additional_reference": f.additional_reference,
            "next_annuity": f.next_annuity, "next_annuity_due": f.next_annuity_due,
        }
        if patent is None:
            patent = self.new(Patent(internal_file_number=f.internal_file_number, status=f.status, **values))
            family.patents.append(patent)
            self.patents[f.internal_file_number] = patent
            self.report.filings_added += 1
            changed = True
        else:
            if patent.family is not family:
                self.report.warnings.append(
                    f"{f.internal_file_number}: in the tool it belongs to another family; left where it is."
                )
            before = (self.report.fields_filled, self.report.differences_flagged)
            labels = {
                "office": "Office", "kind": "Kind", "title": "Title as filed",
                "application_number": "Application number", "filing_date": "Filing date",
                "workflow_status": "Workflow status", "additional_reference": "Additional reference number",
                "next_annuity": "Next annuity", "next_annuity_due": "Next annuity due date",
            }
            for attr, value in values.items():
                self.fill_or_flag(inv, patent, attr, value, f"{f.internal_file_number} · {labels[attr]}")
            if patent.status != f.status:
                self.flag(inv, patent, "status", f"{f.internal_file_number} · Status", patent.status, f.status)
            changed = before != (self.report.fields_filled, self.report.differences_flagged)

        changed |= self.import_number(inv, family, patent, FamilyNumberKind.PUBLICATION, f.publication_number, None)
        changed |= self.import_number(inv, family, patent, FamilyNumberKind.GRANT, f.grant_number, f.grant_date)
        changed |= self.import_notes(inv, patent, f)
        if not changed:
            self.report.unchanged_filings += 1

    def import_number(self, inv, family, patent, kind, number, number_date) -> bool:
        if not number:
            return False
        mine = [n for n in family.numbers if n.kind == kind and n.patent is patent]
        match = next((n for n in mine if _same(n.number, number)), None)
        if match is not None:
            if number_date and match.number_date is None:
                match.number_date = number_date
                self.report.fields_filled += 1
                return True
            return False
        if mine:
            kind_label = "Grant number" if kind == FamilyNumberKind.GRANT else "Publication number"
            self.flag(inv, mine[0], "number", f"{patent.internal_file_number} · {kind_label}", mine[0].number, number)
            return True
        family.numbers.append(self.new(FamilyNumber(
            kind=kind, number=number[:50], office=patent.office, number_date=number_date, patent=patent,
        )))
        self.report.numbers_added += 1
        return True

    def import_notes(self, inv: Invention, patent: Patent, f: Filing) -> bool:
        known = {n.fingerprint for n in patent.notes if n.fingerprint}
        added = False
        for task in f.tasks:
            if task.fingerprint in known:
                continue
            known.add(task.fingerprint)
            is_action, owner = classify(task.name)
            is_open = is_action and task.created is not None and task.created >= self.open_after
            note = FilingNote(
                name=task.name[:500], note_date=task.created, description=task.description,
                source=NoteSource.IP_DBMS, fingerprint=task.fingerprint, is_action=is_action,
                action_owner=ActionOwner(owner) if owner else None,
                action_status=(ActionStatus.OPEN if is_open else ActionStatus.DONE) if is_action else None,
            )
            patent.notes.append(note)
            inv.notes.append(note)
            self.report.notes_added += 1
            self.report.action_items_opened += int(is_open)
            added = True
        return added

    def import_standards(self, inv: Invention, filings: list[Filing]) -> None:
        """Linked standard versions -> release mappings; 'Declared' -> an ETSI declaration record."""
        codes = list(dict.fromkeys(code for f in filings for code in f.releases))
        note = next((f.standard_note for f in filings if f.standard_note), None)
        declared = any(f.declared for f in filings)
        for code in codes:
            release = self.releases.get(code)
            if release is None:
                self.report.warnings.append(f"{inv.irn_display}: release {code} is not in the release list.")
                continue
            mapping = next((m for m in inv.release_mappings if m.release_id == release.id or m.release is release), None)
            if mapping is None:
                inv.release_mappings.append(self.new(ReleaseMapping(
                    release=release,
                    candidate_sep=CandidateSEP.YES if declared else CandidateSEP.UNDER_EVALUATION,
                    assessment_notes=note,
                )))
                self.report.release_links_added += 1
            elif declared and mapping.candidate_sep != CandidateSEP.YES:
                self.flag(inv, mapping, "candidate_sep", f"{code} · Candidate SEP (declared in IP DBMS)",
                          mapping.candidate_sep, CandidateSEP.YES)
        if declared and codes and not inv.etsi_declarations:
            inv.etsi_declarations.append(self.new(ETSIDeclaration(
                scope=DeclarationScope.NOT_REPORTED,
                relevant_specs=[],
                documents=[note] if note else [],
            )))
            self.report.declarations_added += 1


def import_export(db: Session, parsed: ParsedExport, *, user_id: int | None, commit: bool,
                  today: date | None = None) -> ImportReport:
    """Apply the export. With commit=False nothing is saved (a preview)."""
    with not_shared(db):
        report = Importer(db, user_id, today).run(parsed)
        if commit:
            db.commit()
            report.committed = True
        else:
            db.rollback()
    return report
