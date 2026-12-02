"""End-to-end Bug pipeline."""

from datetime import datetime
from typing import Iterable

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
