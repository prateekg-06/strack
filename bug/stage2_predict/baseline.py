"""Stage 2 baseline ETA prediction using only simulated observations."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np

from bug.schema import DataState, require_utc


@dataclass(frozen=True)
class BaselinePrediction:
    """A baseline ETA range and provenance.

    Inputs are the target schedule, known delay, state, and train-only errors.
    Failure behavior: suspect, offline, stale without usable data, or no usable
    delay context returns no ETA.
    """

    p10: datetime | None
    p50: datetime | None
    p90: datetime | None
    eta_source: str
    current_delay_s: int | None

    def __iter__(self) -> Iterable[datetime | None]:
        """Allow unpacking the three ETA values for the original tuple-style API."""
        yield self.p10
        yield self.p50
        yield self.p90


def _record_day(record: Any) -> Any:
    """Extract a sortable day/date value from a mapping or object."""
    if isinstance(record, Mapping):
        for key in ("date", "day", "ts"):
            if key in record:
                value = record[key]
                return value.date() if isinstance(value, datetime) else value
    for name in ("date", "day", "ts"):
        if hasattr(record, name):
            value = getattr(record, name)
            return value.date() if isinstance(value, datetime) else value
    raise ValueError("record has no date, day, or timestamp field")


def split_by_day(
    records: Iterable[object],
    seed: int = 42,
) -> tuple[list[object], list[object], list[object]]:
    """Split records chronologically into 60% train, 20% validation, 20% test.

    The split is chronological and never shuffled; seed is retained for API
    compatibility and all input rows with the same day stay in the same split.
    """
    del seed
    rows = list(records)
    if not rows:
        return [], [], []
    grouped: dict[Any, list[object]] = {}
    for record in rows:
        day = _record_day(record)
        grouped.setdefault(day, []).append(record)
    days = sorted(grouped)
    train_end = int(math.floor(len(days) * 0.60))
    validation_end = int(math.floor(len(days) * 0.80))
    train_end = min(train_end, len(days))
    validation_end = max(train_end, min(validation_end, len(days)))

    def selected(start: int, end: int) -> list[object]:
        result: list[object] = []
        for day in days[start:end]:
            result.extend(grouped[day])
        return result

    return (
        selected(0, train_end),
        selected(train_end, validation_end),
        selected(validation_end, len(days)),
    )


def _bucket_errors(
    train_errors: Iterable[int] | Mapping[int, Iterable[int]],
    stops_remaining: int,
) -> list[int]:
    """Select bucketed train errors, with a small fallback to all train errors."""
    if isinstance(train_errors, Mapping):
        exact = list(train_errors.get(stops_remaining, []))
        if exact:
            return exact
        all_errors = [value for values in train_errors.values() for value in values]
        return all_errors
    return list(train_errors)


def predict_baseline(
    scheduled_arrival: datetime,
    current_delay_s: int | None,
    stops_remaining: int,
    train_errors: Iterable[int] | Mapping[int, Iterable[int]],
    data_state: DataState = "fresh",
    stale_s: int = 0,
    stale_after_s: int = 120,
) -> BaselinePrediction:
    """Return p10/p50/p90 for a baseline ETA or no ETA for unusable data.

    Quantiles come only from the supplied TRAIN bucket. Naive timestamps raise
    ``ValueError``; UTC timestamps are returned in UTC.
    """
    utc_schedule = require_utc(scheduled_arrival, "scheduled_arrival")
    if utc_schedule is None:
        raise ValueError("scheduled_arrival must be timezone-aware")

    if data_state in {"suspect", "offline"}:
        return BaselinePrediction(None, None, None, "none", current_delay_s)
    if data_state == "stale" and current_delay_s is None:
        return BaselinePrediction(None, None, None, "none", None)

    delay = 0 if current_delay_s is None else current_delay_s
    p50 = utc_schedule + timedelta(seconds=delay)
    errors = _bucket_errors(train_errors, stops_remaining)

    if errors:
        low_error = float(np.quantile(np.asarray(errors), 0.10))
        high_error = float(np.quantile(np.asarray(errors), 0.90))
        p10 = p50 + timedelta(seconds=min(low_error, 0.0))
        p90 = p50 + timedelta(seconds=max(high_error, 0.0))
    else:
        p10 = p50
        p90 = p50

    if data_state == "stale":
        excess_s = max(0, stale_s - stale_after_s)
        factor = 1.0 + excess_s / max(stale_after_s, 1)
        p10 = p50 - (p50 - p10) * factor
        p90 = p50 + (p90 - p50) * factor

    if p10 > p50:
        p10 = p50
    if p90 < p50:
        p90 = p50
    return BaselinePrediction(p10, p50, p90, "baseline", delay)


def distance_m(first: tuple[float, float], second: tuple[float, float]) -> float:
    """Return the great-circle distance between two latitude/longitude points."""
    lat1, lon1 = map(math.radians, first)
    lat2, lon2 = map(math.radians, second)
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 6_371_000.0 * 2 * math.asin(math.sqrt(min(1.0, haversine)))


def observed_current_delay(
    pings: Sequence[Any],
    stops: Sequence[tuple[float, float, int, datetime]],
    prediction_time: datetime,
    stop_radius_m: float,
) -> tuple[int | None, datetime | None]:
    """Detect the last passed stop from the first ping inside its radius.

    Pings at or after ``prediction_time`` are excluded. The first matching ping
    for each stop establishes observed arrival; only timestamps in UTC are used.
    """
    utc_prediction = require_utc(prediction_time, "prediction_time")
    if utc_prediction is None:
        raise ValueError("prediction_time must be timezone-aware")
    last_observed: datetime | None = None
    last_scheduled: datetime | None = None
    for stop_index, (lat, lon, _, scheduled) in enumerate(stops):
        del stop_index
        matches = []
        for ping in pings:
            ping_ts = require_utc(ping.ts, "ping.ts")
            if ping_ts is not None and ping_ts <= utc_prediction:
                if distance_m((ping.lat, ping.lon), (lat, lon)) <= stop_radius_m:
                    matches.append(ping_ts)
        if matches:
            last_observed = min(matches)
            last_scheduled = require_utc(scheduled, "scheduled stop arrival")
    if last_observed is None or last_scheduled is None:
        return None, None
    return int((last_observed - last_scheduled).total_seconds()), last_observed
