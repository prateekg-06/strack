"""Generate and score one Stage 1 fault-injection case."""

from __future__ import annotations

import math
from collections.abc import Sequence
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


def nominal_positive(magnitude: float) -> bool:
    """Label magnitudes above the configured boundary as faults; below are controls."""
    return magnitude > 1.0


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


def _positive_state(fault: FaultName) -> DataState:
    """Return the expected data state for a nominally positive fault."""
    if fault in ("jump", "off_route"):
        return "suspect"
    return "stale" if fault == "stale_gap" else "offline"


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
) -> tuple[DataState, DataState, bool]:
    """Inject and assess one randomized fault/control case."""
    prefix = list(run.pings[: position + 1])
    latest = prefix[-1]
    multiplier = nominal_magnitude * float(
        rng.uniform(1 - MAGNITUDE_JITTER, 1 + MAGNITUDE_JITTER)
    )
    expected_positive = nominal_positive(nominal_magnitude)

    if fault in ("stale_gap", "offline"):
        threshold = (
            cfg.stage1.stale_after_s if fault == "stale_gap" else cfg.stage1.offline_after_s
        )
        now = latest.ts + timedelta(seconds=max(0.0, threshold * multiplier))
    else:
        now = latest.ts + timedelta(seconds=1)
        if fault == "jump":
            distance_m = cfg.stage1.max_jump_m * multiplier
            bearing = float(rng.uniform(0, math.tau))
            location = _distance_offset((prefix[-2].lat, prefix[-2].lon), distance_m, bearing)
        else:
            distance_m = cfg.stage1.off_route_m * multiplier
            side = float(rng.choice((-1.0, 1.0)))
            location = _off_route_point((latest.lat, latest.lon), run.route, distance_m, side)
        prefix[-1] = _perturb_ping(latest, location)

    result = assess(prefix, run.route, run.stops, now, cfg)
    detected = _fault_signal(fault, result.data_state, result.signals)
    true_state = _positive_state(fault) if expected_positive else "fresh"
    return true_state, result.data_state, detected
