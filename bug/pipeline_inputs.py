"""Input normalization and Stage 4 context preparation for the pipeline."""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

from bug.schema import DataState, ExternalContext, Ping, require_utc

Coordinate = tuple[float, float]
StopRow = tuple[float, float, int, datetime]


def _value(row: object, key: str, default: Any = None) -> Any:
    if isinstance(row, Mapping):
        return row.get(key, default)
    return getattr(row, key, default)


def _utc_datetime(value: object, label: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{label} must be a datetime")
    result = require_utc(value, label)
    if result is None:
        raise ValueError(f"{label} must be timezone-aware")
    return result


def _coordinates(values: Sequence[object]) -> list[Coordinate]:
    result: list[Coordinate] = []
    for point in values:
        if not isinstance(point, Sequence) or len(point) != 2:
            raise ValueError("route points must be (latitude, longitude) pairs")
        result.append((float(point[0]), float(point[1])))
    return result


def _normalize_stops(stops: Sequence[object]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, stop in enumerate(stops):
        if isinstance(stop, Sequence) and not isinstance(stop, (str, bytes, Mapping)):
            if len(stop) < 4:
                raise ValueError("stop tuples require latitude, longitude, index, schedule")
            lat, lon, sequence, scheduled = stop[:4]
            row = {
                "stop_id": str(sequence),
                "lat": lat,
                "lon": lon,
                "stop_sequence": sequence,
                "scheduled_arrival": scheduled,
                "mode": "morning_pickup",
            }
        else:
            row = {
                "stop_id": _value(stop, "stop_id", str(index)),
                "lat": _value(stop, "lat"),
                "lon": _value(stop, "lon"),
                "stop_sequence": _value(stop, "stop_sequence", index + 1),
                "scheduled_arrival": _value(stop, "scheduled_arrival", _value(stop, "scheduled")),
                "mode": _value(stop, "mode", "morning_pickup"),
            }
        if row["lat"] is None or row["lon"] is None:
            raise ValueError(f"stop {row['stop_id']} requires latitude and longitude")
        row["lat"] = float(row["lat"])
        row["lon"] = float(row["lon"])
        row["stop_sequence"] = int(row["stop_sequence"])
        row["scheduled_arrival"] = _utc_datetime(
            row["scheduled_arrival"], f"stop {row['stop_id']} scheduled_arrival"
        )
        if row["mode"] not in {"morning_pickup", "afternoon_dropoff"}:
            raise ValueError(f"stop {row['stop_id']} has an unsupported mode")
        normalized.append(row)
    if len({str(row["stop_id"]) for row in normalized}) != len(normalized):
        raise ValueError("stop identifiers must be unique")
    return sorted(normalized, key=lambda row: row["stop_sequence"])


def _normalize_pings(pings: Iterable[Ping], now: datetime) -> list[Ping]:
    available: list[Ping] = []
    for ping in pings:
        timestamp = _utc_datetime(ping.ts, "ping.ts")
        if timestamp <= now:
            available.append(
                Ping(
                    bus_id=ping.bus_id,
                    ts=timestamp,
                    lat=float(ping.lat),
                    lon=float(ping.lon),
                    speed_kmh=float(ping.speed_kmh),
                    heading=float(ping.heading),
                    accuracy_m=float(ping.accuracy_m),
                )
            )
    if len({ping.bus_id for ping in available}) > 1:
        raise ValueError("one pipeline invocation may contain pings for only one bus")
    return sorted(available, key=lambda ping: ping.ts)


def _route_id(bus_id: str) -> str:
    parts = bus_id.split("_")
    return "_".join(parts[:2]) if len(parts) >= 2 else bus_id


def _distance_to_segment_m(point: Coordinate, start: Coordinate, end: Coordinate) -> float:
    scale_y = 111_320.0
    scale_x = scale_y * math.cos(math.radians(point[0]))
    ax, ay = (start[1] - point[1]) * scale_x, (start[0] - point[0]) * scale_y
    bx, by = (end[1] - point[1]) * scale_x, (end[0] - point[0]) * scale_y
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    fraction = (
        0.0 if length_squared == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_squared))
    )
    return math.hypot(ax + fraction * dx, ay + fraction * dy)


def _nearest_segment(point: Coordinate, route: Sequence[Coordinate]) -> int | None:
    if len(route) < 2:
        return None
    return min(
        range(len(route) - 1),
        key=lambda index: _distance_to_segment_m(point, route[index], route[index + 1]),
    )


def _last_passed_stop_index(
    pings: Sequence[Ping], stops: Sequence[dict[str, Any]], radius_m: float
) -> int:
    passed = [
        index
        for index, stop in enumerate(stops)
        if any(
            _distance_to_segment_m(
                (ping.lat, ping.lon),
                (stop["lat"], stop["lon"]),
                (stop["lat"], stop["lon"]),
            )
            <= radius_m
            for ping in pings
        )
    ]
    return max(passed, default=0)


def _stage4_context(
    pings: Sequence[Ping],
    route: Sequence[Coordinate],
    bus_id: str,
    data_state: DataState,
    external_context: ExternalContext,
    train_segment_medians_kmh: Mapping[str, float] | None,
) -> ExternalContext:
    latest = pings[-1] if pings else None
    segment_index = (
        _nearest_segment((latest.lat, latest.lon), route) if latest is not None else None
    )
    segment_key = f"{_route_id(bus_id)}:{segment_index}" if segment_index is not None else ""
    median_speed = (
        train_segment_medians_kmh.get(segment_key)
        if train_segment_medians_kmh is not None
        else external_context.train_median_segment_speed_kmh
    )
    observed_speed: float | None = None
    if data_state in {"fresh", "stale"} and segment_index is not None:
        segment_speeds = [
            ping.speed_kmh
            for ping in pings
            if _nearest_segment((ping.lat, ping.lon), route) == segment_index and ping.speed_kmh > 0
        ]
        if segment_speeds:
            observed_speed = statistics.median(segment_speeds)
    return ExternalContext(
        weather_code=external_context.weather_code,
        traffic_flag=external_context.traffic_flag,
        human_note=external_context.human_note,
        observed_segment_speed_kmh=observed_speed,
        train_median_segment_speed_kmh=median_speed,
        recent_speeds_kmh=tuple(ping.speed_kmh for ping in pings[-3:]),
    )
