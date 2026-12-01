from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CorpRecord:
    """What corporate IPMS knows about one Internal Reference Number."""

    irn: str
    title: str
    application_numbers: tuple[str, ...] = field(default_factory=tuple)
    decision_status: str | None = None


class CorpIPLink(ABC):
    """The single swap point for the corporate IPMS API.

    Today: MockCorpIPLink. Later: a real client implementing the same methods.
    """

    @abstractmethod
    def lookup(self, irn: str) -> CorpRecord | None:
        """Return the corporate record for this IRN, or None if it doesn't exist."""
