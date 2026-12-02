"""Stage 2 baseline ETA prediction."""

from datetime import datetime
from typing import Iterable


def split_by_day(
    records: Iterable[object],
) -> tuple[list[object], list[object], list[object]]:
    """Split chronologically by day into train, validation, and test sets."""
    ...


def predict_baseline(
    scheduled_arrival: datetime,
    current_delay_s: int | None,
    stops_remaining: int,
    train_errors: Iterable[int],
) -> tuple[datetime, datetime, datetime]:
    """Return baseline p10, p50, and p90 ETA datetimes."""
    ...
