"""Stage 3: fixed-rule alert decisions."""

from bug.config import BugConfig
from bug.schema import AlertHistory, StatusRecord


def decide(
    record_in: StatusRecord,
    alert_history: AlertHistory,
    cfg: BugConfig,
) -> StatusRecord:
    """Calculate p_late and return the next alert action and update time."""
    ...
