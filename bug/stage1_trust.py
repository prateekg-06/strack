"""Stage 1: assess the trustworthiness of GPS observations."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from bug.config import BugConfig
from bug.schema import DataState, Ping, require_utc

Coordinate = tuple[float, float]
EARTH_RADIUS_M = 6_371_000.0
METERS_PER_DEGREE = 111_320.0


@dataclass
class TrustResult:
    """Trusted location, data state, signals, and ping-age metadata."""

    location: Coordinate | None
    data_state: DataState
    signals: list[str]
    offline_s: int | None
    last_ping_ts: datetime | None


def _distance_m(first: Coordinate, second: Coordinate) -> float:
    """Return great-circle distance in meters between latitude/longitude pairs."""
    lat1, lon1 = map(math.radians, first)
    lat2, lon2 = map(math.radians, second)
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return EARTH_RADIUS_M * 2 * math.asin(math.sqrt(min(1.0, haversine)))


def _route_distance_m(point: Coordinate, route: Sequence[Coordinate]) -> float:
    """Return the closest local-planar distance from a point to a route polyline."""
    if not route:
        return math.inf
    if len(route) == 1:
        return _distance_m(point, route[0])

    latitude_scale = METERS_PER_DEGREE
    longitude_scale = METERS_PER_DEGREE * math.cos(math.radians(point[0]))
    nearest = math.inf
    for start, end in zip(route, route[1:], strict=False):
        ax = (start[1] - point[1]) * longitude_scale
        ay = (start[0] - point[0]) * latitude_scale
        bx = (end[1] - point[1]) * longitude_scale
        by = (end[0] - point[0]) * latitude_scale
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        fraction = 0.0 if length_squared == 0 else max(
            0.0, min(1.0, -(ax * dx + ay * dy) / length_squared)
        )
        distance = math.hypot(ax + fraction * dx, ay + fraction * dy)
        nearest = min(nearest, distance)
    return nearest


def _is_stationary_beyond_threshold(
    pings: Sequence[Ping],
    stops: Sequence[Coordinate],
    threshold_s: int,
    away_distance_m: float,
) -> bool:
    """Check whether the trailing zero-speed run is long and away from every stop."""
    last_moving_index = max(
        (index for index, ping in enumerate(pings) if ping.speed_kmh != 0),
        default=-1,
    )
    trailing = pings[last_moving_index + 1 :]
    if len(trailing) < 2:
        return False
    duration_s = (trailing[-1].ts - trailing[0].ts).total_seconds()
    if duration_s < threshold_s:
        return False
    location = (trailing[-1].lat, trailing[-1].lon)
    return all(_distance_m(location, stop) > away_distance_m for stop in stops)


def assess(
    pings: Iterable[Ping],
    route: Sequence[Coordinate],
    stops: Sequence[Coordinate],
    now: datetime,
    cfg: BugConfig,
) -> TrustResult:
    """Assess ordered or unordered pings against route and configured trust rules.

    Inputs are GPS pings, a route polyline and stop coordinates, a timezone-aware
    evaluation time, and loaded configuration. Returns the latest trusted location,
    state, signals, and elapsed time since the latest ping. Naive timestamps raise
    ``ValueError``; aware timestamps are normalized to UTC.
    """
    utc_now = require_utc(now, "now")
    if utc_now is None:
        raise ValueError("now must be timezone-aware (UTC)")

    deduped: dict[datetime, Ping] = {}
    for ping in pings:
        ping_ts = require_utc(ping.ts, "Ping.ts")
        if ping_ts is None:
            raise ValueError("Ping.ts must be timezone-aware (UTC)")
        if ping_ts > utc_now:
            continue
        normalized_ping = Ping(
            bus_id=ping.bus_id,
            ts=ping_ts,
            lat=ping.lat,
            lon=ping.lon,
            speed_kmh=ping.speed_kmh,
            heading=ping.heading,
            accuracy_m=ping.accuracy_m,
        )
        existing = deduped.get(ping_ts)
        if existing is None or normalized_ping.accuracy_m <= existing.accuracy_m:
            deduped[ping_ts] = normalized_ping
    ordered = [deduped[ts] for ts in sorted(deduped)]

    if not ordered:
        return TrustResult(
            location=None,
            data_state="offline",
            signals=["offline"],
            offline_s=None,
            last_ping_ts=None,
        )

    latest = ordered[-1]
    last_ping_ts = latest.ts
    offline_s = int((utc_now - last_ping_ts).total_seconds())
    age_s = (utc_now - last_ping_ts).total_seconds()
    signals: list[str] = []
    if age_s >= cfg.stage1.stale_after_s:
        signals.append("stale")

    if age_s >= cfg.stage1.offline_after_s:
        signals.append("offline")
        return TrustResult(None, "offline", signals, offline_s, last_ping_ts)

    previous = ordered[-2] if len(ordered) > 1 else None
    suspect = False
    if latest.speed_kmh > cfg.stage1.max_speed_kmh:
        signals.append("jump")
        suspect = True
    if previous is not None:
        elapsed_s = (latest.ts - previous.ts).total_seconds()
        if elapsed_s > 0:
            jump_distance_m = _distance_m(
                (previous.lat, previous.lon), (latest.lat, latest.lon)
            )
            implied_speed_kmh = jump_distance_m / elapsed_s * 3.6
            if (
                jump_distance_m > cfg.stage1.max_jump_m
                and implied_speed_kmh > cfg.stage1.max_speed_kmh
                and "jump" not in signals
            ):
                signals.append("jump")
                suspect = True

    if route and _route_distance_m((latest.lat, latest.lon), route) > cfg.stage1.off_route_m:
        signals.append("off_route")
        suspect = True

    if _is_stationary_beyond_threshold(
        ordered,
        stops,
        cfg.stage1.long_stop_s,
        cfg.stage1.off_route_m,
    ):
        signals.append("long_stop")

    if suspect:
        return TrustResult(None, "suspect", signals, offline_s, last_ping_ts)
    if age_s >= cfg.stage1.stale_after_s:
        return TrustResult((latest.lat, latest.lon), "stale", signals, offline_s, last_ping_ts)
    return TrustResult((latest.lat, latest.lon), "fresh", signals, offline_s, last_ping_ts)
