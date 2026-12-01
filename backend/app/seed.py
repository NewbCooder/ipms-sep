"""Load DUMMY demo data. Run from backend/:  python -m app.seed

Every value here is made up. Never put real invention, patent or claim-chart data in this file.
"""

from datetime import date

from sqlalchemy import func, select

from . import audit  # noqa: F401  (registers the audit log hook)
from .db import SessionLocal
from .enums import (
    CandidateSEP as C,
    DeclarationScope,
    DecisionStatus as D,
    FamilyNumberKind,
    MappingType as M,
    PatentStatus,
)
from .models import (
    ChangeRequest,
    Contribution,
    ETSIDeclaration,
    FamilyNumber,
    Invention,
    Patent,
    PatentFamily,
    Release,
    ReleaseMapping,
    User,
)
from .local_users import sync_local_users
from .reference.releases import sync_releases
from .security import sync_roles

# (title, decision status, IRN, application numbers, [(release, candidate, type, TS, clause)], declaration scope)
INVENTIONS = [
    ("Dummy: Fast beam recovery signalling", D.FULL_FILING, "IRN-DUMMY-0001", ["XX-DUMMY-1001"],
     [("Rel-18", C.YES, M.FULL, "38.331", "5.3.10"), ("Rel-19", C.UNDER_EVALUATION, None, "38.331", None)],
     DeclarationScope.FULL),
    ("Dummy: Low-power paging indication", D.FIRST_FILING, "IRN-DUMMY-0002", [None],
     [("Rel-19", C.NOT_YET_EVALUATED, None, None, None)], None),
    ("Dummy: Sidelink relay discovery", D.GRANTED, "IRN-DUMMY-0003", ["XX-DUMMY-1003", "XX-DUMMY-2003"],
     [("Rel-17", C.YES, M.PARTIAL, "38.300", "16.12"), ("Rel-18", C.YES, M.FULL, "38.331", "5.8.15")],
     DeclarationScope.PARTIAL),
    ("Dummy: Conditional handover timer tuning", D.UNDER_REVIEW, None, [], [], None),
    ("Dummy: RedCap measurement relaxation", D.DECLINED, "IRN-DUMMY-0005", [],
     [("Rel-17", C.NOT_ESSENTIAL, None, "38.133", None)], None),
    ("Dummy: NTN timing advance reporting", D.FULL_FILING, "IRN-DUMMY-0006", [None],
     [("Rel-18", C.YES, M.FULL, "38.321", "5.4.7")], None),
    ("Dummy: Multi-SIM gap coordination", D.ABANDONED, "IRN-DUMMY-0007", [],
     [("Rel-17", C.NOT_ESSENTIAL, None, "38.331", None)], None),
    ("Dummy: Positioning assistance data compression", D.UNDER_REVIEW, None, [],
     [("Rel-19", C.UNDER_EVALUATION, None, "37.355", None), ("Rel-20", C.NOT_YET_EVALUATED, None, None, None)],
     None),
    ("Dummy: Small data transmission in inactive state", D.GRANTED, "IRN-DUMMY-0009", ["XX-DUMMY-1009"],
     [("Rel-17", C.YES, M.FULL, "38.331", "5.3.13")], DeclarationScope.FULL),
    ("Dummy: XR traffic-aware scheduling hints", D.FIRST_FILING, "IRN-DUMMY-0010", [],
     [("Rel-18", C.UNDER_EVALUATION, None, "38.321", None)], None),
]


def run() -> None:
    with SessionLocal() as db:
        sync_releases(db)
        if db.scalar(select(func.count(Invention.id))):
            print("Database already has inventions; seed skipped.")
            return

        # No made-up people: dummy records are spread across the team from the
        # git-ignored users.local.json, or left unassigned when there is none.
        sync_roles(db)
        sync_local_users(db)
        team = [u.id for u in db.scalars(select(User).where(User.username != "dev.user").order_by(User.id))]

        def member(i: int) -> int | None:
            return team[i % len(team)] if team else None

        releases = {r.code: r for r in db.scalars(select(Release))}

        contributions = [
            Contribution(
                tdoc_number=f"R2-DUMMY-{i:04d}",
                title=f"Dummy contribution {i}",
                working_group="RAN2",
                meeting="RAN2#DUMMY-1",
                status="agreed" if i % 2 else "noted",
                owner_id=member(i),
            )
            for i in range(1, 7)
        ]
        crs = [
            ChangeRequest(cr_number="0001", spec_number="38.331", release=releases["Rel-18"],
                          title="Dummy CR one", status="agreed", owner_id=member(0),
                          contributions=contributions[0:2]),
            ChangeRequest(cr_number="0002", spec_number="38.300", release=releases["Rel-17"],
                          title="Dummy CR two", status="agreed", owner_id=member(1),
                          contributions=[contributions[2]]),
        ]
        db.add_all(contributions + crs)

        for n, (title, status, irn, app_numbers, mappings, scope) in enumerate(INVENTIONS):
            inv = Invention(title=title, decision_status=status, irn_value=irn,
                            owner_id=member(n), assignee_id=member(n + 1))
            for k, app in enumerate(app_numbers):
                family = PatentFamily(application_number=app, filing_date=date(2024, 1 + n, 10) if app else None)
                if app:
                    ep = Patent(office="EP", kind="regional", filing_date=family.filing_date,
                                status=PatentStatus.GRANTED if status == D.GRANTED else PatentStatus.PENDING)
                    us = Patent(office="US", kind="national", filing_date=family.filing_date)
                    family.patents += [ep, us]
                    family.numbers.append(FamilyNumber(kind=FamilyNumberKind.PUBLICATION,
                                                       number=f"XX-DUMMY-PUB-{n}{k}", office="EP"))
                    if status == D.GRANTED:
                        family.numbers.append(FamilyNumber(kind=FamilyNumberKind.GRANT,
                                                           number=f"XX-DUMMY-GR-{n}{k}", office="EP"))
                inv.families.append(family)
            for release, candidate, mtype, ts, clause in mappings:
                inv.release_mappings.append(ReleaseMapping(
                    release=releases[release], candidate_sep=candidate, mapping_type=mtype,
                    ts_number=ts, ts_version="18.0.0" if ts else None, clause=clause,
                    claim_chart_ref=f"dummy_claim_chart_{n + 1}.xlsx" if candidate == C.YES else None,
                    change_request=crs[0] if (ts == "38.331" and release == "Rel-18") else None,
                ))
            if scope is not None:
                inv.etsi_declarations.append(ETSIDeclaration(
                    declaration_number=f"ISLD-DUMMY-{n + 1:03d}", declaration_date=date(2025, 3, 1),
                    frand_commitment=True, scope=scope,
                    relevant_specs=sorted({m[3] for m in mappings if m[1] == C.YES}),
                    documents=[f"dummy_declaration_{n + 1}.pdf"],
                ))
            inv.contributions = contributions[n % 6: n % 6 + 1]
            db.add(inv)

        db.commit()
        print(f"Seeded {len(INVENTIONS)} dummy inventions, {len(contributions)} contributions, {len(crs)} CRs.")


if __name__ == "__main__":
    run()
