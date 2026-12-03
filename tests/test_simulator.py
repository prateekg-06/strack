"""Tests for deterministic simulated data generation."""

from __future__ import annotations

import math
from datetime import UTC
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import yaml

from sim.simulator import generate_data

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "bug_config.yaml"


def _config_copy(tmp_path: Path, name: str, updates: dict[str, Any]) -> Path:
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))

    def merge(target: dict[str, Any], values: dict[str, Any]) -> None:
        for key, value in values.items():
            if isinstance(value, dict):
                merge(target[key], value)
            else:
                target[key] = value

    merge(config, updates)
    path = tmp_path / f"{name}.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def _distance_m(first: pd.Series, second: pd.Series) -> float:
    latitude = (first["lat"] + second["lat"]) / 2
    lat_delta = (second["lat"] - first["lat"]) * 111_320
    lon_delta = (second["lon"] - first["lon"]) * 111_320 * math.cos(math.radians(latitude))
    return (lat_delta**2 + lon_delta**2) ** 0.5


def test_generation_is_deterministic_for_same_seed() -> None:
    first = generate_data(routes=2, days=3, seed=42, config_path=CONFIG_PATH)
    second = generate_data(routes=2, days=3, seed=42, config_path=CONFIG_PATH)

    assert first.keys() == second.keys()
    for table_name in first:
        pd.testing.assert_frame_equal(first[table_name], second[table_name])


def test_output_has_dropout_jumps_and_both_run_modes(tmp_path: Path) -> None:
    config_path = _config_copy(
        tmp_path,
        "dropouts_jumps",
        {
            "simulation": {
                "dropouts": {"probability_per_run": 1.0},
                "gps_jumps": {"probability_per_run": 1.0},
            }
        },
    )
    tables = generate_data(routes=1, days=1, seed=4, config_path=config_path)
    pings = tables["pings"]
    grouped = [
        group.sort_values("ts").reset_index(drop=True) for _, group in pings.groupby("bus_id")
    ]
    gaps = [group["ts"].diff().dt.total_seconds().max() for group in grouped]
    jumps = [
        _distance_m(group.iloc[index - 1], group.iloc[index])
        for group in grouped
        for index in range(1, len(group))
        if (group.iloc[index]["ts"] - group.iloc[index - 1]["ts"]).total_seconds() <= 20
    ]

    assert any(gap > 300 for gap in gaps)
    assert max(jumps) > 1_500
    assert set(tables["arrivals"]["mode"]) == {
        "morning_pickup",
        "afternoon_dropoff",
    }


def test_all_timestamp_columns_are_timezone_aware_utc() -> None:
    tables = generate_data(routes=1, days=1, seed=11, config_path=CONFIG_PATH)
    timestamp_columns = {
        "pings": ["ts"],
        "arrivals": ["scheduled_arrival", "actual_arrival"],
        "incidents": ["start_ts", "end_ts"],
    }

    for table_name, columns in timestamp_columns.items():
        for column in columns:
            for value in tables[table_name][column].dropna():
                assert value.tzinfo is not None
                assert value.utcoffset() == UTC.utcoffset(value)


def test_incident_selection_is_independent_of_speed_features(tmp_path: Path) -> None:
    slow_config = _config_copy(
        tmp_path,
        "slow",
        {
            "simulation": {
                "incidents": {"probability_per_run": 1.0},
                "dropouts": {"probability_per_run": 0.0},
                "gps_jumps": {"probability_per_run": 0.0},
            }
        },
    )
    fast_config = _config_copy(
        tmp_path,
        "fast",
        {
            "simulation": {
                "incidents": {"probability_per_run": 1.0},
                "dropouts": {"probability_per_run": 0.0},
                "gps_jumps": {"probability_per_run": 0.0},
                "base_speed_kmh": 36,
            },
        },
    )
    slow = generate_data(routes=2, days=2, seed=19, config_path=slow_config)["incidents"]
    fast = generate_data(routes=2, days=2, seed=19, config_path=fast_config)["incidents"]
    selection = ["bus_id", "date", "type"]

    pd.testing.assert_frame_equal(
        slow[selection].sort_values(selection).reset_index(drop=True),
        fast[selection].sort_values(selection).reset_index(drop=True),
    )


def test_stop_counts_and_parquet_schemas_match_contract() -> None:
    tables = generate_data(routes=2, days=1, seed=73, config_path=CONFIG_PATH)

    assert list(tables["pings"].columns) == [
        "bus_id",
        "ts",
        "lat",
        "lon",
        "speed_kmh",
        "heading",
        "accuracy_m",
    ]
    assert list(tables["arrivals"].columns) == [
        "bus_id",
        "stop_id",
        "date",
        "scheduled_arrival",
        "actual_arrival",
        "mode",
    ]
    assert list(tables["incidents"].columns) == [
        "bus_id",
        "date",
        "type",
        "start_ts",
        "end_ts",
    ]
    stop_counts = tables["arrivals"].groupby("bus_id")["stop_id"].nunique()
    assert stop_counts.between(8, 15).all()


@pytest.mark.parametrize(("routes", "days"), [(0, 1), (1, 0)])
def test_nonpositive_generation_counts_are_rejected(routes: int, days: int) -> None:
    with pytest.raises(ValueError, match="positive"):
        generate_data(routes, days, seed=1, config_path=CONFIG_PATH)
