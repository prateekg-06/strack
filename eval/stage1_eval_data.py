"""Simulation loading and held-out sample preparation for Stage 1 evaluation."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import pandas as pd

from bug.schema import DataState, Ping
from sim.simulator import generate_data

SIMULATED_DAYS = 60
TRIALS_PER_FAULT = 400
CLEAN_SAMPLE_COUNT = 2_000
MAGNITUDES = (1.5, 1.1, 0.9, 0.5)
MAGNITUDE_JITTER = 0.15
STATE_ORDER: tuple[DataState, ...] = ("fresh", "stale", "suspect", "offline")
FaultName = Literal["stale_gap", "jump", "off_route", "offline"]
FAULT_NAMES: tuple[FaultName, ...] = ("stale_gap", "jump", "off_route", "offline")


@dataclass(frozen=True)
class RunData:
    """One simulated bus run from one calendar day."""

    pings: list[Ping]
    route: list[tuple[float, float]]
    stops: list[tuple[float, float]]


def _number(row: dict[str, object], key: str) -> float:
    """Read a numeric simulator field and fail clearly for malformed data."""
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Simulated ping field {key!r} must be numeric")
    return float(value)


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


def select_test_days(days: Sequence[date], test_fraction: float = 0.2) -> list[date]:
    """Return the chronological final fraction of unique simulation dates."""
    ordered = sorted(set(days))
    if not ordered:
        raise ValueError("Simulation contains no days")
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be between zero and one")
    count = max(1, math.ceil(len(ordered) * test_fraction))
    return ordered[-count:]


def load_test_runs(
    config_path: str | Path, routes: int, seed: int
) -> tuple[list[RunData], list[date]]:
    """Generate 60 days and retain only their chronological held-out test split."""
    tables = generate_data(routes=routes, days=SIMULATED_DAYS, seed=seed, config_path=config_path)
    frame = tables["pings"].copy()
    frame["_day"] = pd.to_datetime(frame["ts"], utc=True).dt.date
    test_dates = select_test_days(sorted(set(frame["_day"].tolist())))
    test_frame = frame[frame["_day"].isin(test_dates)]
    runs: list[RunData] = []
    for _, daily_run in test_frame.groupby(["bus_id", "_day"], sort=True):
        rows = daily_run.sort_values("ts").to_dict(orient="records")
        pings = _make_pings(rows)
        if len(pings) >= 2:
            route = [(ping.lat, ping.lon) for ping in pings]
            runs.append(RunData(pings, route, [route[0], route[-1]]))
    if not runs:
        raise ValueError("No usable bus runs in the held-out test days")
    return runs, test_dates


def candidate_positions(runs: Sequence[RunData]) -> list[tuple[int, int]]:
    """List run/position pairs eligible for randomized fault injection."""
    return [
        (run_index, position)
        for run_index, run in enumerate(runs)
        for position in range(1, len(run.pings))
    ]
