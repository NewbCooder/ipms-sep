"""Which IP DBMS tasks are action items, and who has to act on them.

The IP DBMS export lists every task / time limit of a filing ("name / created / remark")
without saying whether it is still open. The rules below decide, by task name:

- INFORMATIONAL: a record of something that happened. Kept as a note, never an action item.
- INVENTOR: the inventor has to do something (sign, review, reply).
- everything else: an action item for the IP team.

An action item starts open when its task was created within OPEN_WINDOW_DAYS of the
import; older ones are kept as already closed. The owner of any item can be changed
in the tool. Matching is case-insensitive on the start of the task name (prefix) or
anywhere in it (contains).
"""

OPEN_WINDOW_DAYS = 90

INFORMATIONAL_PREFIXES = (
    "invention filed",
    "invention granted",
    "incoming",
    "translation received",
    "formalities report",
    "receipt of notification",
    "double-check data entry",
    "re-enter data for incoming document",
    "confirmation letter to",
    "confirmation translation order",
    "report of examination (another one)",
)

INVENTOR_CONTAINS = (
    "inventors' | applicants' signatures",
    "supplement of inventors'",
    "report of examination to inventor",
    "copy of application to inventor",
    "file oath or declaration",
)

INVENTOR_PREFIXES = (
    "us - declaration",
    "us - assignment",
)


def classify(task_name: str) -> tuple[bool, str | None]:
    """(is_action, owner) for a task name; owner is "inventor", "ip_team" or None."""
    name = " ".join(task_name.split()).casefold()
    if name.startswith(INFORMATIONAL_PREFIXES):
        return False, None
    if name.startswith(INVENTOR_PREFIXES) or any(text in name for text in INVENTOR_CONTAINS):
        return True, "inventor"
    return True, "ip_team"
