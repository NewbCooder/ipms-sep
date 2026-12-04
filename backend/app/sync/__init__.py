"""Sharing changes between the PCs that use IPMS-SEP, through a shared folder.

Importing this package registers the change recorder (capture.py).
"""

from . import capture  # noqa: F401  (registers the change recorder)
from .capture import emit
from .service import run_pass, start_background, status

__all__ = ["emit", "run_pass", "start_background", "status"]
