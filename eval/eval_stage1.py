"""Evaluate Stage 1 on simulated pings with independent held-out fault injections."""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

from bug.config import load_config
from bug.schema import Ping
from bug.stage1_trust import assess
from sim.simulator import generate_data

FAULT_OFFSET_M = 2_500.0
EARTH_RADIUS_M = 6_371_000.0
METERS_PER_DEGREE = 111_320.0


def _make_pings(rows: Sequence[dict[str, object]]) -> list[Ping]:
    """Convert simulator rows to the shared ping contract."""
    pings: list[Ping] = []
    for row in rows:
        timestamp = row["ts"]
        if not isinstance(timestamp, datetime):
            raise ValueError("Simulated ping timestamp must be a datetime")
        pings.append(
            Ping(
                bus_id=str(row["bus_id"]),
                ts=timestamp,
                lat=_number(row, "lat"),
                lon=_number(row, "lon"),
                speed_kmh=_number(row, "speed_kmh"),
                heading=_number(row, "heading"),
                accuracy_m=_number(row, "accuracy_m"),
            )
        )
    return pings


def _number(row: dict[str, object], key: str) -> float:
    """Read a numeric simulator field and fail clearly for malformed data."""
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Simulated ping field {key!r} must be numeric")
    return float(value)


def _offset(
    point: tuple[float, float], route: Sequence[tuple[float, float]]
) -> tuple[float, float]:
    """Move a point perpendicular to its local route direction by the eval fault distance."""
    point_index = min(
        range(len(route)),
        key=lambda index: (route[index][0] - point[0]) ** 2 + (route[index][1] - point[1]) ** 2,
    )
    start = route[max(0, point_index - 1)]
    end = route[min(len(route) - 1, point_index + 1)]
    latitude_scale = METERS_PER_DEGREE
    longitude_scale = METERS_PER_DEGREE * math.cos(math.radians(point[0]))
    dx = (end[1] - start[1]) * longitude_scale
    dy = (end[0] - start[0]) * latitude_scale
    magnitude = math.hypot(dx, dy)
    if magnitude == 0:
        normal_x, normal_y = 1.0, 0.0
    else:
        normal_x, normal_y = -dy / magnitude, dx / magnitude
    return (
        point[0] + normal_y * FAULT_OFFSET_M / latitude_scale,
        point[1] + normal_x * FAULT_OFFSET_M / longitude_scale,
    )


def _jump_point(point: tuple[float, float]) -> tuple[float, float]:
    """Move a point by the fixed held-out jump distance."""
    return point[0] + math.degrees(FAULT_OFFSET_M / EARTH_RADIUS_M), point[1]


def _metrics(true_positives: int, false_positives: int, positives: int) -> tuple[float, float]:
    """Return precision and recall, using zero when a metric denominator is empty."""
    precision_denominator = true_positives + false_positives
    precision = true_positives / precision_denominator if precision_denominator else 0.0
    recall = true_positives / positives if positives else 0.0
    return precision, recall


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
) -> None:
    """Print per-fault precision and recall on simulated, independently faulted pings."""
    cfg = load_config(config_path)
    simulated = generate_data(routes=routes, days=1, seed=seed, config_path=config_path)
    rows_by_bus = simulated["sample_day"].groupby("bus_id", sort=True)
    totals = {
        fault: {"tp": 0, "fp": 0, "positives": 0}
        for fault in ("stale_gap", "jump", "off_route")
    }

    for _, frame in rows_by_bus:
        rows = frame.sort_values("ts").to_dict(orient="records")
        base_pings = _make_pings(rows)
        if len(base_pings) < 3:
            continue
        route = [(ping.lat, ping.lon) for ping in base_pings]
        stops = [route[0], route[-1]]
        candidate = next(
            (
                index
                for index in range(1, len(base_pings))
                if base_pings[index].speed_kmh <= cfg.stage1.max_speed_kmh
                and base_pings[index].ts > base_pings[index - 1].ts
            ),
            None,
        )
        if candidate is None:
            continue
        clean_prefix = base_pings[: candidate + 1]
        clean_now = clean_prefix[-1].ts + timedelta(seconds=1)
        clean_result = assess(clean_prefix, route, stops, clean_now, cfg)

        gap_s = (cfg.stage1.stale_after_s + cfg.stage1.offline_after_s) // 2
        stale_now = clean_prefix[-1].ts + timedelta(seconds=gap_s)
        stale_result = assess(clean_prefix, route, stops, stale_now, cfg)
        totals["stale_gap"]["positives"] += 1
        totals["stale_gap"]["tp"] += stale_result.data_state == "stale"
        totals["stale_gap"]["fp"] += clean_result.data_state == "stale"

        jump_pings = list(clean_prefix)
        jump_lat, jump_lon = _jump_point((jump_pings[-1].lat, jump_pings[-1].lon))
        last = jump_pings[-1]
        jump_pings[-1] = Ping(
            last.bus_id, last.ts, jump_lat, jump_lon, last.speed_kmh, last.heading, last.accuracy_m
        )
        jump_result = assess(jump_pings, route, stops, clean_now, cfg)
        totals["jump"]["positives"] += 1
        totals["jump"]["tp"] += "jump" in jump_result.signals
        totals["jump"]["fp"] += "jump" in clean_result.signals

        off_route_pings = list(clean_prefix)
        off_lat, off_lon = _offset(
            (off_route_pings[-1].lat, off_route_pings[-1].lon), route
        )
        last = off_route_pings[-1]
        off_route_pings[-1] = Ping(
            last.bus_id, last.ts, off_lat, off_lon, last.speed_kmh, last.heading, last.accuracy_m
        )
        off_route_result = assess(off_route_pings, route, stops, clean_now, cfg)
        totals["off_route"]["positives"] += 1
        totals["off_route"]["tp"] += "off_route" in off_route_result.signals
        totals["off_route"]["fp"] += "off_route" in clean_result.signals

    for fault, counts in totals.items():
        precision, recall = _metrics(counts["tp"], counts["fp"], counts["positives"])
        print(
            f"[simulated] {fault}: precision={precision:.3f} "
            f"recall={recall:.3f} (TP={counts['tp']}, FP={counts['fp']}, "
            f"positive={counts['positives']})"
        )


def main() -> None:
    """Run the Stage 1 evaluation from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    run(args.config, args.routes, args.seed)


if __name__ == "__main__":
    main()
