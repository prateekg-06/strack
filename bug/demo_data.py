"""Parquet loading and TRAIN-only artifacts for the replay demo."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from bug.config import BugConfig
from bug.pipeline_inputs import _nearest_segment
from bug.schema import Ping


def _as_datetime(value: object) -> datetime:
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    if not isinstance(value, datetime):
        raise TypeError("replay timestamps must be datetimes")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("replay timestamps must be timezone-aware")
    return value.astimezone(UTC)


def _bus_route_id(bus_id: str) -> str:
    return "_".join(bus_id.split("_")[:2])


def _route_points(frame: pd.DataFrame, route_id: str) -> list[tuple[float, float]]:
    rows = frame[frame["route_id"] == route_id].sort_values("point_index")
    if rows.empty:
        raise ValueError(f"No route geometry for {route_id}")
    return [(float(row["lat"]), float(row["lon"])) for row in rows.to_dict(orient="records")]


def _train_days(arrivals: pd.DataFrame, cfg: BugConfig) -> set[date]:
    if "date" not in arrivals:
        raise ValueError("arrivals table must include service date")
    days = sorted(pd.to_datetime(arrivals["date"]).dt.date.unique())
    evaluation = cfg.raw.get("evaluation")
    if not isinstance(evaluation, dict):
        raise ValueError("evaluation config must provide train_fraction")
    train_fraction = float(evaluation["train_fraction"])
    return set(days[: math.floor(len(days) * train_fraction)])


def _train_segment_medians(
    pings: pd.DataFrame,
    arrivals: pd.DataFrame,
    routes: pd.DataFrame,
    cfg: BugConfig,
) -> dict[str, float]:
    """Build per-edge speed medians from the chronological TRAIN days only."""
    train_days = _train_days(arrivals, cfg)
    timezone = str(cfg.raw["simulation"]["timezone"])
    ping_days = pd.to_datetime(pings["ts"], utc=True).dt.tz_convert(timezone).dt.date
    train = pings.loc[ping_days.isin(train_days)]
    speeds: dict[str, list[float]] = defaultdict(list)
    route_cache: dict[str, list[tuple[float, float]]] = {}
    for row in train.to_dict(orient="records"):
        bus_id = str(row["bus_id"])
        route_id = _bus_route_id(bus_id)
        route = route_cache.get(route_id)
        if route is None:
            route = _route_points(routes, route_id)
            route_cache[route_id] = route
        segment_index = _nearest_segment((float(row["lat"]), float(row["lon"])), route)
        if segment_index is not None and float(row["speed_kmh"]) > 0:
            speeds[f"{route_id}:{segment_index}"].append(float(row["speed_kmh"]))
    return {key: float(statistics.median(values)) for key, values in speeds.items()}


def _train_baseline_errors(arrivals: pd.DataFrame, cfg: BugConfig) -> dict[int, list[int]]:
    """Build train-only current-delay baseline residual buckets by stops remaining."""
    train_days = _train_days(arrivals, cfg)
    frame = arrivals.copy()
    frame["_day"] = pd.to_datetime(frame["date"]).dt.date
    frame = frame[frame["_day"].isin(train_days)]
    buckets: dict[int, list[int]] = defaultdict(list)
    for _, run_rows in frame.groupby(["bus_id", "_day", "mode"], sort=True):
        ordered = run_rows.sort_values("scheduled_arrival").reset_index(drop=True)
        previous_delay_s = 0
        count = len(ordered)
        for index, row in ordered.iterrows():
            schedule = _as_datetime(row["scheduled_arrival"])
            actual = _as_datetime(row["actual_arrival"])
            baseline = schedule + timedelta(seconds=previous_delay_s)
            remaining = count - index
            buckets[remaining].append(int((actual - baseline).total_seconds()))
            previous_delay_s = int((actual - schedule).total_seconds())
    return dict(buckets)


def _ping_records(frame: pd.DataFrame) -> list[Ping]:
    return [
        Ping(
            bus_id=str(row["bus_id"]),
            ts=_as_datetime(row["ts"]),
            lat=float(row["lat"]),
            lon=float(row["lon"]),
            speed_kmh=float(row["speed_kmh"]),
            heading=float(row["heading"]),
            accuracy_m=float(row["accuracy_m"]),
        )
        for row in frame.sort_values("ts").to_dict(orient="records")
    ]


def _stop_rows(
    stops: pd.DataFrame,
    arrivals: pd.DataFrame,
    bus_id: str,
    run_date: date,
) -> list[dict[str, Any]]:
    run_arrivals = arrivals[
        (arrivals["bus_id"] == bus_id) & (pd.to_datetime(arrivals["date"]).dt.date == run_date)
    ]
    schedules = {str(row["stop_id"]): row for row in run_arrivals.to_dict(orient="records")}
    route_id = _bus_route_id(bus_id)
    route_stops = stops[stops["route_id"] == route_id].sort_values("stop_sequence")
    results: list[dict[str, Any]] = []
    for row in route_stops.to_dict(orient="records"):
        arrival = schedules.get(str(row["stop_id"]))
        if arrival is None:
            continue
        results.append(
            {
                "stop_id": str(row["stop_id"]),
                "lat": float(row["lat"]),
                "lon": float(row["lon"]),
                "stop_sequence": int(row["stop_sequence"]),
                "scheduled_arrival": _as_datetime(arrival["scheduled_arrival"]),
                "mode": str(arrival["mode"]),
            }
        )
    if not results:
        raise ValueError(f"No scheduled stops found for {bus_id} on {run_date}")
    return results


def _load_replay_inputs(
    replay_path: Path, cfg: BugConfig
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    dict[int, list[int]],
    dict[str, float],
]:
    directory = replay_path.parent
    replay = pd.read_parquet(replay_path)
    required = ("routes.parquet", "stops.parquet", "arrivals.parquet", "pings.parquet")
    paths = {name: directory / name for name in required}
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("Replay requires companion data files: " + ", ".join(missing))
    routes = pd.read_parquet(paths["routes.parquet"])
    stops = pd.read_parquet(paths["stops.parquet"])
    arrivals = pd.read_parquet(paths["arrivals.parquet"])
    training_pings = pd.read_parquet(paths["pings.parquet"])
    errors = _train_baseline_errors(arrivals, cfg)
    medians = _train_segment_medians(training_pings, arrivals, routes, cfg)
    weather_path = directory / "weather.parquet"
    weather = (
        pd.read_parquet(weather_path)
        if weather_path.is_file()
        else pd.DataFrame(columns=["date", "weather_code"])
    )
    return replay, routes, stops, arrivals, weather, errors, medians
