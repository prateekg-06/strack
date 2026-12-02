"""End-to-end Bug pipeline."""

from collections.abc import Iterable
from datetime import datetime

from bug.config import BugConfig
from bug.schema import ChildStatus, StatusRecord


def run(
    pings: Iterable[object],
    route: object,
    stops: object,
    child_status: ChildStatus,
    now: datetime,
    cfg: BugConfig,
) -> StatusRecord:
    """Run stages 1 through 5 and return a safe status record."""
    ...
