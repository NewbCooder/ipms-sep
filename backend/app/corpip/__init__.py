from ..config import get_settings
from .base import CorpIPLink, CorpRecord
from .mock import MockCorpIPLink

__all__ = ["CorpIPLink", "CorpRecord", "get_corp_ip_link"]


def get_corp_ip_link() -> CorpIPLink:
    mode = get_settings().corp_ip_mode
    if mode == "mock":
        return MockCorpIPLink()
    raise NotImplementedError(f"Corporate IPMS mode '{mode}' is not available yet; use 'mock'.")
