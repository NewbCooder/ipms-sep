"""Mock corporate IPMS. DUMMY data only."""

from .base import CorpIPLink, CorpRecord

_RECORDS = {
    r.irn: r
    for r in [
        CorpRecord("IRN-DUMMY-0001", "Dummy: Fast beam recovery signalling", ("XX-DUMMY-1001",), "subsequent_filing"),
        CorpRecord("IRN-DUMMY-0002", "Dummy: Low-power paging indication", (), "first_filing"),
        CorpRecord(
            "IRN-DUMMY-0003", "Dummy: Sidelink relay discovery", ("XX-DUMMY-1003", "XX-DUMMY-2003"), "granted"
        ),
        # Deliberately differs from the test title, to show mismatch flagging.
        CorpRecord("IRN-DUMMY-0006", "Dummy: NTN timing advance report enhancements", (), "subsequent_filing"),
        CorpRecord("IRN-DUMMY-0009", "Dummy: Small data transmission in inactive state", ("XX-DUMMY-1009",), "granted"),
    ]
}


class MockCorpIPLink(CorpIPLink):
    def lookup(self, irn: str) -> CorpRecord | None:
        return _RECORDS.get(irn)
