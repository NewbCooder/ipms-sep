"""Business rules that must hold no matter which screen saves the data."""

from .enums import CandidateSEP
from .models import Invention


class RuleViolation(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def ensure_can_declare(invention: Invention) -> None:
    """No ETSI report unless at least one release is a candidate SEP."""
    if not invention.has_candidate_sep:
        raise RuleViolation(
            "An ETSI declaration needs at least one release mapping with candidate SEP = Yes."
        )


def ensure_declarations_stay_valid(invention: Invention, removed_mapping_id: int | None = None) -> None:
    """Block changes that would leave an existing declaration without a candidate SEP release."""
    if not invention.etsi_declarations:
        return
    still_candidate = any(
        m.candidate_sep == CandidateSEP.YES
        for m in invention.release_mappings
        if m.id != removed_mapping_id
    )
    if not still_candidate:
        raise RuleViolation(
            "This invention has an ETSI declaration, so at least one release mapping "
            "must stay candidate SEP = Yes."
        )
