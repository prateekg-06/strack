"""Verification of parent-facing alert text."""

import re
import unicodedata
from datetime import datetime

from bug.schema import StatusRecord
from bug.stage5_communicate.templates import (
    _REASONS,
    _format_time,
    _minutes_late,
    _stale_minutes,
)

_TIME_PATTERN = re.compile(
    r"(?<!\d)\d{1,2}:\d{2}(?:\s?(?:AM|PM))?(?!\w)",
    re.IGNORECASE,
)
_NUMBER_PATTERN = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?", re.UNICODE)
_DELAY_PATTERNS = (
    re.compile(r"\babout\s+(\d+)\s+minutes?\s+late\b", re.IGNORECASE),
    re.compile(r"लगभग\s*(\d+)\s*मिनट\s*देर"),
)
_STALE_AGE_PATTERNS = (
    re.compile(r"\blast updated\s+(\d+)\s+min(?:utes?)?\s+ago\b", re.IGNORECASE),
    re.compile(r"\bas of the last update,\s*(\d+)\s+min(?:utes?)?\s+ago\b", re.IGNORECASE),
    re.compile(r"आखिरी अपडेट\s*\(?\s*(\d+)\s*मिनट\s*पहले"),
)
_CAUSE_CLAUSE_PATTERNS = (
    re.compile(r"\bCause:\s*([^.!?]+)", re.IGNORECASE),
    re.compile(r"\bReason:\s*([^.!?]+)", re.IGNORECASE),
    re.compile(r"\b(?:because of|due to|caused by)\s+([^.!?]+)", re.IGNORECASE),
    re.compile(r"\bthe cause (?:is|was)\s+([^.!?]+)", re.IGNORECASE),
    re.compile(r"कारण:\s*([^।.!?]+)"),
    re.compile(r"कारण\s+(?:है|था)\s*([^।.!?]+)"),
    re.compile(r"की वजह से\s*([^।.!?]+)"),
)


def _ascii_digits(value: str) -> str:
    return "".join(
        str(unicodedata.digit(char)) if char.isdigit() else char for char in value
    )


def _normalize_time(value: str) -> str | None:
    compact = _ascii_digits(value).upper().replace(" ", "")
    try:
        if compact.endswith(("AM", "PM")):
            parsed = datetime.strptime(compact, "%I:%M%p")
        else:
            parsed = datetime.strptime(compact, "%H:%M")
    except ValueError:
        return None
    return parsed.strftime("%I:%M %p").lstrip("0")


def _expected_time_for_claim(
    match: re.Match[str],
    message: str,
    record: StatusRecord,
) -> datetime | None:
    prefix = message[: match.start()]
    suffix = message[match.end() :]
    if re.search(r"\bnext update at\s*$", prefix, re.IGNORECASE) or re.search(
        r"अगला अपडेट\s*$", prefix
    ):
        return record.next_update_ts
    if re.search(r"\bexpected around\s*$", prefix, re.IGNORECASE) or re.match(
        r"\s*के आसपास पहुंचने की उम्मीद", suffix
    ):
        return record.eta_p50 or record.scheduled_arrival
    return None


def _verify_times(message: str, record: StatusRecord) -> bool:
    for match in _TIME_PATTERN.finditer(message):
        expected = _expected_time_for_claim(match, message, record)
        actual_time = _normalize_time(match.group())
        if expected is None or actual_time != _format_time(expected):
            return False
    return True


def _number_claims(message: str, record: StatusRecord) -> dict[tuple[int, int], str]:
    claims: dict[tuple[int, int], str] = {}
    delay = _minutes_late(record)
    if delay is not None:
        for pattern in _DELAY_PATTERNS:
            for match in pattern.finditer(message):
                claims[match.span(1)] = str(delay)

    try:
        stale_age = str(_stale_minutes(record))
    except ValueError:
        stale_age = ""
    if record.data_state == "stale" and stale_age:
        for pattern in _STALE_AGE_PATTERNS:
            for match in pattern.finditer(message):
                claims[match.span(1)] = stale_age
    return claims


def _verify_numbers(message: str, record: StatusRecord) -> bool:
    claims = _number_claims(message, record)
    time_spans = [match.span() for match in _TIME_PATTERN.finditer(message)]
    for token in _NUMBER_PATTERN.finditer(message):
        if any(start <= token.start() and token.end() <= end for start, end in time_spans):
            continue
        expected = claims.get(token.span())
        if expected is None or _ascii_digits(token.group()).replace(",", ".") != expected:
            return False
    return True


def _allowed_cause_labels(record: StatusRecord) -> set[str]:
    codes = set(record.signals)
    if record.reason_source == "confirmed" and record.reason_code is not None:
        codes.add(record.reason_code)
    return {
        label.casefold()
        for code, labels in _REASONS.items()
        if code in codes
        for label in labels
    }


def _verify_causes(message: str, record: StatusRecord) -> bool:
    allowed = _allowed_cause_labels(record)
    for pattern in _CAUSE_CLAUSE_PATTERNS:
        for match in pattern.finditer(message):
            if match.group(1).strip().casefold() not in allowed:
                return False
    for labels in _REASONS.values():
        for label in labels:
            if label.casefold() in message.casefold() and label.casefold() not in allowed:
                return False
    return True


def _verify_data_state_claims(message: str, record: StatusRecord) -> bool:
    if record.data_state not in {"offline", "suspect"}:
        return True
    return not re.search(
        r"\b(?:late|delayed|on time|expected around|running about)\b"
        r"|(?:देरी|देर से|समय पर|के आसपास पहुंचने|पहुंचने की उम्मीद)",
        message,
        re.IGNORECASE,
    )


def verify(message: str, record: StatusRecord) -> bool:
    """Verify that each number, time, and named cause matches its described record field."""
    return (
        _verify_times(message, record)
        and _verify_numbers(message, record)
        and _verify_causes(message, record)
        and _verify_data_state_claims(message, record)
    )
