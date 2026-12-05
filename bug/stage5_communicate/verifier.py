"""Verification of parent-facing alert text."""

import re
import unicodedata
from datetime import datetime

from bug.schema import StatusRecord
from bug.stage5_communicate.templates import _format_time, _minutes_late, _stale_minutes

_TIME_PATTERN = re.compile(
    r"(?<!\d)\d{1,2}:\d{2}(?:\s?(?:AM|PM))?(?!\w)",
    re.IGNORECASE,
)
_NUMBER_PATTERN = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?", re.UNICODE)


def _normalize_time(value: str) -> str | None:
    normalized = "".join(
        str(unicodedata.digit(char)) if char.isdigit() else char for char in value
    ).upper()
    compact = normalized.replace(" ", "")
    try:
        if compact.endswith(("AM", "PM")):
            parsed = datetime.strptime(compact, "%I:%M%p")
        else:
            parsed = datetime.strptime(compact, "%H:%M")
    except ValueError:
        return None
    return parsed.strftime("%I:%M %p").lstrip("0")


def _record_times(record: StatusRecord) -> set[str]:
    values = (
        record.ts,
        record.scheduled_arrival,
        record.last_ping_ts,
        record.eta_p10,
        record.eta_p50,
        record.eta_p90,
        record.window_start,
        record.window_end,
        record.next_update_ts,
    )
    return {_format_time(value) for value in values if value is not None}


def _record_numbers(record: StatusRecord) -> set[str]:
    values: set[str] = set()
    minutes_late = _minutes_late(record)
    if minutes_late is not None:
        values.add(str(minutes_late))
    if record.current_delay_s is not None:
        values.add(str(max(0, round(record.current_delay_s / 60))))
    if record.data_state == "stale":
        try:
            values.add(str(_stale_minutes(record)))
        except ValueError:
            return set()
    return values


def _ascii_number(value: str) -> str:
    normalized = "".join(str(unicodedata.digit(char)) if char.isdigit() else char for char in value)
    return normalized.replace(",", ".")


def verify(message: str, record: StatusRecord) -> bool:
    """Verify every numeric/time claim against displayed values derived from the record."""
    extracted_times = _TIME_PATTERN.findall(message)
    allowed_times = _record_times(record)
    if any(
        (normalized := _normalize_time(value)) is None or normalized not in allowed_times
        for value in extracted_times
    ):
        return False

    text_without_times = _TIME_PATTERN.sub(" ", message)
    allowed_numbers = _record_numbers(record)
    for token in _NUMBER_PATTERN.findall(text_without_times):
        if _ascii_number(token) not in allowed_numbers:
            return False
    return True
