"""The one maintained list of 3GPP releases.

Every screen and endpoint reads releases from the database, which is filled
from this list. To add a release, add it here and restart.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Release

RELEASES: list[tuple[str, str]] = [
    ("Rel-8", "Release 8 (LTE)"),
    ("Rel-9", "Release 9"),
    ("Rel-10", "Release 10 (LTE-Advanced)"),
    ("Rel-11", "Release 11"),
    ("Rel-12", "Release 12"),
    ("Rel-13", "Release 13 (LTE-Advanced Pro)"),
    ("Rel-14", "Release 14"),
    ("Rel-15", "Release 15 (5G NR phase 1)"),
    ("Rel-16", "Release 16 (5G NR phase 2)"),
    ("Rel-17", "Release 17"),
    ("Rel-18", "Release 18 (5G-Advanced)"),
    ("Rel-19", "Release 19"),
    ("Rel-20", "Release 20 (6G studies)"),
    ("Rel-21", "Release 21 (6G)"),
]


def sync_releases(db: Session) -> None:
    """Make the releases table match RELEASES. Releases removed from the list are deactivated, not deleted."""
    existing = {r.code: r for r in db.scalars(select(Release))}
    wanted = set()
    for order, (code, name) in enumerate(RELEASES):
        wanted.add(code)
        release = existing.get(code)
        if release is None:
            db.add(Release(code=code, name=name, sort_order=order, is_active=True))
        else:
            release.name, release.sort_order, release.is_active = name, order, True
    for code, release in existing.items():
        if code not in wanted:
            release.is_active = False
    db.commit()
