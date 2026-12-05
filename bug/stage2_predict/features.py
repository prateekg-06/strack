"""Leakage-aware feature preparation for Stage 2."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

import pandas as pd

from bug.schema import Ping, require_utc

_SUPPORTED_FEATURES = {
    "hour",
    "weekday",
    "speed_kmh",
    "stops_remaining",
    "segment_mean_tt",
    "weather_code",
    "current_delay_s",
}


def _value(row: object, name: str, default: Any = None) -> Any:
    if isinstance(row, Mapping):
        return row.get(name, default)
    return getattr(row, name, default)


def _timestamp(row: object, name: str) -> datetime | None:
    value = _value(row, name)
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime")
    normalized = require_utc(value, name)
    if normalized is None:
        raise ValueError(f"{name} must be timezone-aware")
    return normalized


def pings_as_of(pings: Sequence[Ping], prediction_time: datetime) -> list[Ping]:
    """Return pings available at prediction time, sorted chronologically.

    Naive prediction times fail explicitly; future pings are excluded.
    """
    utc_prediction = require_utc(prediction_time, "prediction_time")
    if utc_prediction is None:
        raise ValueError("prediction_time must be timezone-aware")
    return sorted(
        (ping for ping in pings if ping.ts <= utc_prediction),
        key=lambda ping: ping.ts,
    )


def _historical_segment_means(train_rows: list[object]) -> dict[Any, list[tuple[datetime, float]]]:
    """Collect per-segment travel-time observations from the training split."""
    observations: dict[Any, list[tuple[datetime, float]]] = defaultdict(list)
    for row in train_rows:
        segment = _value(row, "segment_id")
        travel_time = _value(row, "segment_travel_time_s")
        observed_at = _timestamp(row, "observed_at")
        if segment is None or travel_time is None or observed_at is None:
            continue
        observations[segment].append((observed_at, float(travel_time)))
    for values in observations.values():
        values.sort(key=lambda item: item[0])
    return observations


def build_features(
    rows: Iterable[object],
    feature_names: Iterable[str],
    train_rows: Iterable[object] | None = None,
) -> pd.DataFrame:
    """Build configured numeric features, using only fresh, available inputs.

    ``train_rows`` is the chronological training split used for
    ``segment_mean_tt``; each row only sees observations recorded by its
    prediction time. Rows with non-fresh state or future-dated feature inputs
    are rejected. Unknown features and missing required values fail explicitly.
    """
    records = list(rows)
    names = list(feature_names)
    unknown = set(names) - _SUPPORTED_FEATURES
    if unknown:
        raise ValueError(f"Unsupported Stage 2 features: {sorted(unknown)}")
    if len(names) != len(set(names)):
        raise ValueError("Feature names must be unique")
    history_rows = list(train_rows) if train_rows is not None else []
    history = _historical_segment_means(history_rows)
    result: dict[str, list[float]] = {name: [] for name in names}

    for row in records:
        state = _value(row, "data_state")
        if state is not None and state != "fresh":
            raise ValueError("Stage 2 features may only be built from fresh data")
        prediction_time = _timestamp(row, "prediction_time")
        if prediction_time is None:
            prediction_time = _timestamp(row, "ts")
        available_at = _timestamp(row, "available_at")
        if available_at is not None and prediction_time is not None:
            if available_at > prediction_time:
                raise ValueError("Feature data is available after prediction_time")

        for name in names:
            value: Any
            for timestamp_field in (f"{name}_available_at", f"{name}_ts"):
                feature_timestamp = _timestamp(row, timestamp_field)
                if (
                    feature_timestamp is not None
                    and prediction_time is not None
                    and feature_timestamp > prediction_time
                ):
                    raise ValueError(f"{name} is not available at prediction_time")
            if name == "hour" or name == "weekday":
                if prediction_time is None:
                    raise ValueError(f"{name} requires prediction_time or ts")
                value = prediction_time.hour if name == "hour" else prediction_time.weekday()
            elif name == "segment_mean_tt":
                if prediction_time is None:
                    raise ValueError("segment_mean_tt requires prediction_time or ts")
                segment = _value(row, "segment_id")
                past = [
                    duration
                    for observed_at, duration in history.get(segment, [])
                    if observed_at <= prediction_time
                ]
                value = sum(past) / len(past) if past else float("nan")
            else:
                value = _value(row, name)
                if value is None and name == "current_delay_s":
                    value = 0.0
                if value is None:
                    raise ValueError(f"Missing required feature value: {name}")
            result[name].append(float(value))

    return pd.DataFrame(result, columns=names, dtype=float)
