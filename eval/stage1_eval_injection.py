"""Generate and score one Stage 1 fault-injection case."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from bug.config import BugConfig
from bug.schema import DataState, Ping
from bug.stage1_trust import _distance_m, _route_distance_m, assess
from eval.stage1_eval_data import (
    MAGNITUDE_JITTER,
    FaultName,
    RunData,
)

EARTH_RADIUS_M = 6_371_000.0
METERS_PER_DEGREE = 111_320.0
LOCATION_NOISE_RATIO = 0.20
CLOCK_NOISE_RATIO = 0.25


@dataclass(frozen=True)
class Stage1Observation:
    """Captured Stage 1 output and the exact pings relevant to its rules."""

    data_state: DataState
    signals: tuple[str, ...]
    pings: tuple[Ping, ...]
    now: datetime
    trace: tuple[str, ...]


@dataclass(frozen=True)
class FaultOutcome:
    """Actual injected magnitude and detector response for one labeled case."""

    positive: bool
    detected: bool
    magnitude_ratio: float
    predicted_state: DataState
    reason: str | None = None
    magnitude: float = 0.0
    threshold: float = 1.0
    signals: tuple[str, ...] = ()
    diagnostic_pings: tuple[Ping, ...] = ()
    now: datetime | None = None
    trace: tuple[str, ...] = ()
    expected_state: DataState | None = None
    measured_route_distance_m: float | None = None
    route_geometry_distance_m: float | None = None


def is_positive_magnitude(magnitude_ratio: float) -> bool:
    """Label a case positive when its actual magnitude meets the threshold."""
    return magnitude_ratio >= 1.0


def _distance_to_route_m(
    point: tuple[float, float], route: Sequence[tuple[float, float]]
) -> float:
    """Measure closest local-planar distance from an injected point to the route."""
    longitude_scale = METERS_PER_DEGREE * math.cos(math.radians(point[0]))
    nearest = math.inf
    for start, end in zip(route, route[1:], strict=False):
        ax = (start[1] - point[1]) * longitude_scale
        ay = (start[0] - point[0]) * METERS_PER_DEGREE
        bx = (end[1] - point[1]) * longitude_scale
        by = (end[0] - point[0]) * METERS_PER_DEGREE
        dx, dy = bx - ax, by - ay
        squared_length = dx * dx + dy * dy
        fraction = 0.0 if squared_length == 0 else max(
            0.0, min(1.0, -(ax * dx + ay * dy) / squared_length)
        )
        nearest = min(nearest, math.hypot(ax + fraction * dx, ay + fraction * dy))
    return nearest


def _distance_offset(
    point: tuple[float, float], distance_m: float, bearing_rad: float
) -> tuple[float, float]:
    """Return a coordinate displaced by a distance and bearing from a point."""
    latitude = point[0] + math.degrees(distance_m * math.cos(bearing_rad) / EARTH_RADIUS_M)
    longitude_scale = EARTH_RADIUS_M * math.cos(math.radians(point[0]))
    longitude = point[1] + math.degrees(
        distance_m * math.sin(bearing_rad) / longitude_scale
    )
    return latitude, longitude


def _location_noise(
    point: tuple[float, float], threshold_m: float, rng: np.random.Generator
) -> tuple[float, float]:
    """Apply independent planar GPS measurement noise to an injected position."""
    east_m, north_m = rng.normal(0.0, threshold_m * LOCATION_NOISE_RATIO, size=2)
    bearing = math.atan2(east_m, north_m)
    distance_m = math.hypot(east_m, north_m)
    return _distance_offset(point, distance_m, bearing)


def _clock_skew_prefix(pings: list[Ping], skew_s: float) -> list[Ping]:
    """Apply one bus-clock offset to a prefix without changing ping order."""
    return [
        Ping(
            ping.bus_id,
            ping.ts + timedelta(seconds=skew_s),
            ping.lat,
            ping.lon,
            ping.speed_kmh,
            ping.heading,
            ping.accuracy_m,
        )
        for ping in pings
    ]


def _off_route_point(
    point: tuple[float, float],
    route: Sequence[tuple[float, float]],
    distance_m: float,
    side: float,
) -> tuple[float, float]:
    """Offset a point perpendicular to its nearest local route segment."""
    longitude_scale = METERS_PER_DEGREE * math.cos(math.radians(point[0]))
    nearest_distance = math.inf
    dx = 0.0
    dy = 0.0
    for start, end in zip(route, route[1:], strict=False):
        ax = (start[1] - point[1]) * longitude_scale
        ay = (start[0] - point[0]) * METERS_PER_DEGREE
        bx = (end[1] - point[1]) * longitude_scale
        by = (end[0] - point[0]) * METERS_PER_DEGREE
        segment_dx, segment_dy = bx - ax, by - ay
        length_squared = segment_dx * segment_dx + segment_dy * segment_dy
        fraction = 0.0 if length_squared == 0 else max(
            0.0,
            min(1.0, -(ax * segment_dx + ay * segment_dy) / length_squared),
        )
        distance = math.hypot(ax + fraction * segment_dx, ay + fraction * segment_dy)
        if distance < nearest_distance:
            nearest_distance = distance
            dx, dy = segment_dx, segment_dy
    bearing = math.atan2(dx, dy) + side * math.pi / 2
    return _distance_offset(point, distance_m, bearing)


def _expected_state(
    fault: FaultName,
    magnitude: float,
    elapsed_s: float,
    cfg: BugConfig,
) -> DataState:
    """Return the state implied by the injected quantity before measurement noise."""
    if fault in ("stale_gap", "offline"):
        if magnitude >= cfg.stage1.offline_after_s:
            return "offline"
        if magnitude >= cfg.stage1.stale_after_s:
            return "stale"
        return "fresh"
    if fault == "jump":
        if elapsed_s <= 0:
            return "fresh"
        implied_speed_kmh = magnitude / elapsed_s * 3.6
        if (
            magnitude > cfg.stage1.max_jump_m
            and implied_speed_kmh > cfg.stage1.max_speed_kmh
        ):
            return "suspect"
        return "fresh"
    return "suspect" if magnitude > cfg.stage1.off_route_m else "fresh"


def _fault_signal(fault: FaultName, state: DataState, signals: list[str]) -> bool:
    """Check the Stage 1 output corresponding to a single fault type."""
    if fault == "offline":
        return state == "offline"
    signal = {"stale_gap": "stale", "jump": "jump", "off_route": "off_route"}[fault]
    return signal in signals


def _perturb_ping(ping: Ping, location: tuple[float, float]) -> Ping:
    """Copy a ping with an injected location while preserving other measurements."""
    return Ping(
        ping.bus_id,
        ping.ts,
        location[0],
        location[1],
        ping.speed_kmh,
        ping.heading,
        ping.accuracy_m,
    )


def capture_observation(
    pings: Sequence[Ping],
    route: Sequence[tuple[float, float]],
    now: datetime,
    cfg: BugConfig,
    state: DataState,
    signals: Sequence[str],
) -> Stage1Observation:
    """Capture Stage 1 measurements and the pings needed to explain its output."""
    ordered = sorted(pings, key=lambda ping: ping.ts)
    latest = ordered[-1]
    previous = ordered[-2] if len(ordered) > 1 else None
    age_s = (now - latest.ts).total_seconds()
    speed_fired = latest.speed_kmh > cfg.stage1.max_speed_kmh
    elapsed_s = (latest.ts - previous.ts).total_seconds() if previous is not None else None
    jump_distance_m = (
        _distance_m((previous.lat, previous.lon), (latest.lat, latest.lon))
        if previous is not None
        else None
    )
    implied_speed_kmh = (
        jump_distance_m / elapsed_s * 3.6
        if jump_distance_m is not None and elapsed_s is not None and elapsed_s > 0
        else None
    )
    route_distance_m = _route_distance_m((latest.lat, latest.lon), route) if route else None
    trace = [
        f"age={age_s:.3f}s; stale if >= {cfg.stage1.stale_after_s}s: "
        f"{age_s >= cfg.stage1.stale_after_s}; offline if >= "
        f"{cfg.stage1.offline_after_s}s: {age_s >= cfg.stage1.offline_after_s}",
        f"speed={latest.speed_kmh:.3f}km/h > {cfg.stage1.max_speed_kmh}km/h: "
        f"{speed_fired} (sets suspect without adding a signal)",
    ]
    if jump_distance_m is not None:
        implied_speed = (
            f"{implied_speed_kmh:.3f}km/h"
            if implied_speed_kmh is not None
            else "undefined"
        )
        trace.append(
            f"previous-to-latest distance={jump_distance_m:.3f}m > "
            f"{cfg.stage1.max_jump_m}m: {jump_distance_m > cfg.stage1.max_jump_m}; "
            f"elapsed={elapsed_s:.3f}s; implied speed={implied_speed} > "
            f"{cfg.stage1.max_speed_kmh}km/h: "
            f"{implied_speed_kmh is not None and implied_speed_kmh > cfg.stage1.max_speed_kmh}"
        )
    if route_distance_m is not None:
        trace.append(
            f"latest-to-route distance={route_distance_m:.3f}m > "
            f"{cfg.stage1.off_route_m}m: {route_distance_m > cfg.stage1.off_route_m}"
        )
    trace.append(f"long_stop signal: {'long_stop' in signals}")

    relevant_indices = set(range(max(0, len(ordered) - 2), len(ordered)))
    last_moving_index = max(
        (index for index, ping in enumerate(ordered) if ping.speed_kmh != 0),
        default=-1,
    )
    relevant_indices.update(range(last_moving_index + 1, len(ordered)))
    diagnostic_pings = tuple(ordered[index] for index in sorted(relevant_indices))
    return Stage1Observation(
        state,
        tuple(signals),
        diagnostic_pings,
        now,
        tuple(trace),
    )


def evaluate_fault_case(
    fault: FaultName,
    run: RunData,
    position: int,
    nominal_magnitude: float,
    cfg: BugConfig,
    rng: np.random.Generator,
) -> FaultOutcome:
    """Inject and assess one randomized fault/control case."""
    prefix = list(run.pings[: position + 1])
    latest = prefix[-1]
    multiplier = nominal_magnitude * float(
        rng.uniform(1 - MAGNITUDE_JITTER, 1 + MAGNITUDE_JITTER)
    )
    threshold = {
        "stale_gap": cfg.stage1.stale_after_s,
        "jump": cfg.stage1.max_jump_m,
        "off_route": cfg.stage1.off_route_m,
        "offline": cfg.stage1.offline_after_s,
    }[fault]
    magnitude = threshold * multiplier
    measured_distance_m: float | None = None
    route_geometry_distance_m: float | None = None
    if fault in ("stale_gap", "offline"):
        true_elapsed_s = max(0.0, magnitude)
        clock_skew_s = float(rng.normal(0.0, threshold * CLOCK_NOISE_RATIO))
        prefix = _clock_skew_prefix(prefix, clock_skew_s)
        now = latest.ts + timedelta(seconds=true_elapsed_s)
    else:
        now = latest.ts + timedelta(seconds=1)
        if fault == "jump":
            distance_m = magnitude
            bearing = float(rng.uniform(0, math.tau))
            location = _distance_offset((prefix[-2].lat, prefix[-2].lon), distance_m, bearing)
            location = _location_noise(location, cfg.stage1.max_jump_m, rng)
        else:
            distance_m = magnitude
            side = float(rng.choice((-1.0, 1.0)))
            location = _off_route_point((latest.lat, latest.lon), run.route, distance_m, side)
            route_geometry_distance_m = _distance_to_route_m(location, run.route)
            location = _location_noise(location, cfg.stage1.off_route_m, rng)
            measured_distance_m = _distance_to_route_m(location, run.route)
        prefix[-1] = _perturb_ping(latest, location)

    elapsed_s = (
        (prefix[-1].ts - prefix[-2].ts).total_seconds()
        if len(prefix) > 1
        else 0.0
    )
    expected_state = _expected_state(fault, magnitude, elapsed_s, cfg)
    result = assess(prefix, run.route, run.stops, now, cfg)
    detected = _fault_signal(fault, result.data_state, result.signals)
    observation = capture_observation(
        prefix, run.route, now, cfg, result.data_state, result.signals
    )
    reason = None
    if fault == "off_route" and not detected:
        assert measured_distance_m is not None
        reason = (
            f"measured distance to route was {measured_distance_m:.1f} m; "
            f"required > {cfg.stage1.off_route_m:.1f} m"
        )
    return FaultOutcome(
        positive=is_positive_magnitude(multiplier),
        detected=detected,
        magnitude_ratio=multiplier,
        predicted_state=result.data_state,
        reason=reason,
        magnitude=magnitude,
        threshold=float(threshold),
        signals=observation.signals,
        diagnostic_pings=observation.pings,
        now=observation.now,
        trace=observation.trace,
        expected_state=expected_state,
        measured_route_distance_m=measured_distance_m,
        route_geometry_distance_m=route_geometry_distance_m,
    )
