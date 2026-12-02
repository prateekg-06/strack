"""Stage 4: rule-based reason explanation."""

from bug.config import BugConfig
from bug.schema import ExternalContext, StatusRecord


def explain(
    record: StatusRecord,
    signals: list[str],
    external_context: ExternalContext,
    cfg: BugConfig,
) -> StatusRecord:
    """Return a record with an automatic or confirmed reason."""
    ...
