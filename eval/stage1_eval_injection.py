"""Generate and score one Stage 1 fault-injection case."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

import numpy as np

from bug.config import BugConfig
from bug.schema import DataState, Ping
from bug.stage1_trust import assess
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
class FaultOutcome:
    """Actual injected magnitude and detector response for one labeled case."""

    positive: bool
    detected: bool
    magnitude_ratio: float
    predicted_state: DataState
    reason: str | None = None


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
    """Offset a point away from the local route tangent by the requested distance."""
    nearest_index = min(
        range(len(route)),
        key=lambda index: (route[index][0] - point[0]) ** 2 + (route[index][1] - point[1]) ** 2,
    )
    start = route[max(0, nearest_index - 1)]
    end = route[min(len(route) - 1, nearest_index + 1)]
    longitude_scale = METERS_PER_DEGREE * math.cos(math.radians(point[0]))
    dx = (end[1] - start[1]) * longitude_scale
    dy = (end[0] - start[0]) * METERS_PER_DEGREE
    bearing = math.atan2(dx, dy) + side * math.pi / 2
    return _distance_offset(point, distance_m, bearing)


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
    measured_distance_m: float | None = None
    if fault in ("stale_gap", "offline"):
        threshold = (
            cfg.stage1.stale_after_s if fault == "stale_gap" else cfg.stage1.offline_after_s
        )
        true_elapsed_s = max(0.0, threshold * multiplier)
        clock_skew_s = float(rng.normal(0.0, threshold * CLOCK_NOISE_RATIO))
        prefix = _clock_skew_prefix(prefix, clock_skew_s)
        now = latest.ts + timedelta(seconds=true_elapsed_s)
    else:
        now = latest.ts + timedelta(seconds=1)
        if fault == "jump":
            distance_m = cfg.stage1.max_jump_m * multiplier
            bearing = float(rng.uniform(0, math.tau))
            location = _distance_offset((prefix[-2].lat, prefix[-2].lon), distance_m, bearing)
            location = _location_noise(location, cfg.stage1.max_jump_m, rng)
        else:
            distance_m = cfg.stage1.off_route_m * multiplier
            side = float(rng.choice((-1.0, 1.0)))
            location = _off_route_point((latest.lat, latest.lon), run.route, distance_m, side)
            location = _location_noise(location, cfg.stage1.off_route_m, rng)
            measured_distance_m = _distance_to_route_m(location, run.route)
        prefix[-1] = _perturb_ping(latest, location)

    result = assess(prefix, run.route, run.stops, now, cfg)
    detected = _fault_signal(fault, result.data_state, result.signals)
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
    )
