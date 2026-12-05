"""Tune and evaluate the Stage 2 quantile model on simulated chronological days."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd

from bug.config import load_config
from bug.schema import Ping
from bug.stage1_trust import assess
from bug.stage2_predict.baseline import (
    distance_m,
    observed_current_delay,
    predict_baseline,
    split_by_day,
)
from bug.stage2_predict.features import build_features
from bug.stage2_predict.model import QuantileModel, predict_model, train_model
from sim.simulator import generate_data

_PARAMETER_GRID = (
    {"n_estimators": 80, "learning_rate": 0.05, "num_leaves": 7, "min_child_samples": 20},
    {"n_estimators": 160, "learning_rate": 0.05, "num_leaves": 15, "min_child_samples": 20},
    {"n_estimators": 160, "learning_rate": 0.1, "num_leaves": 15, "min_child_samples": 20},
)


def _metric(rows: list[dict[str, Any]]) -> tuple[float, float, float]:
    if not rows:
        return float("nan"), float("nan"), float("nan")
    errors = np.asarray(
        [abs((row["actual"] - row["p50"]).total_seconds()) for row in rows],
        dtype=float,
    )
    coverage = np.mean(
        [
            row["p10"] <= row["actual"] <= row["p90"]
            for row in rows
        ]
    )
    return float(errors.mean() / 60), float(np.median(errors) / 60), float(coverage)


def _metric_line(rows: list[dict[str, Any]]) -> str:
    mae, median, coverage = _metric(rows)
    return f"{mae:.2f} | {median:.2f} | {coverage:.3f}"


def _sample_rows(
    config_path: str | Path, routes_count: int, seed: int
) -> list[dict[str, Any]]:
    cfg = load_config(config_path)
    tables = generate_data(routes=routes_count, days=60, seed=seed, config_path=config_path)
    arrivals = tables["arrivals"]
    pings_frame = tables["pings"].copy()
    pings_frame["_day"] = pd.to_datetime(pings_frame["ts"], utc=True).dt.date
    ping_lookup: dict[tuple[str, date], list[Ping]] = {}
    for (bus_id, run_date), frame in pings_frame.groupby(["bus_id", "_day"], sort=False):
        ping_lookup[(str(bus_id), run_date)] = [
            Ping(
                str(row["bus_id"]),
                row["ts"],
                float(row["lat"]),
                float(row["lon"]),
                float(row["speed_kmh"]),
                float(row["heading"]),
                float(row["accuracy_m"]),
            )
            for row in frame.sort_values("ts").to_dict(orient="records")
        ]
    stops_by_route = {
        str(route_id): frame.sort_values("stop_sequence").reset_index(drop=True)
        for route_id, frame in tables["stops"].groupby("route_id")
    }
    routes_by_route = {
        str(route_id): list(zip(frame.sort_values("point_index")["lat"],
                                frame.sort_values("point_index")["lon"], strict=False))
        for route_id, frame in tables["routes"].groupby("route_id")
    }
    weather_by_day = dict(
        zip(tables["weather"]["date"], tables["weather"]["weather_code"], strict=False)
    )
    samples: list[dict[str, Any]] = []

    for _, run in arrivals.groupby(["bus_id", "date", "mode"], sort=True):
        run = run.sort_values("scheduled_arrival").reset_index(drop=True)
        bus_id = str(run.iloc[0]["bus_id"])
        run_date = run.iloc[0]["date"]
        route_id = "_".join(bus_id.split("_")[:2])
        route_stops = stops_by_route[route_id]
        route = routes_by_route[route_id]
        stop_coords = list(zip(route_stops["lat"], route_stops["lon"], strict=False))
        pings = ping_lookup.get((bus_id, run_date), [])
        scheduled = [
            run.iloc[0]["scheduled_arrival"]
            + timedelta(seconds=int(offset))
            for offset in route_stops["scheduled_offset_s"]
        ]
        stop_context = [
            (lat, lon, int(stop_row["stop_sequence"]), scheduled[index])
            for index, (lat, lon) in enumerate(stop_coords)
            for stop_row in [route_stops.iloc[index]]
        ]

        for origin_index in range(len(stop_coords) - 1):
            arrival_ping = next(
                (
                    ping for ping in pings
                    if ping.ts <= run.iloc[origin_index]["actual_arrival"]
                    and distance_m((ping.lat, ping.lon), stop_coords[origin_index])
                    <= cfg.stage2.stop_radius_m
                ),
                None,
            )
            if arrival_ping is None:
                continue
            departure = next(
                (
                    ping.ts for ping in pings
                    if ping.ts >= arrival_ping.ts and ping.speed_kmh > 0
                ),
                None,
            )
            if departure is None:
                continue
            available = [ping for ping in pings if ping.ts <= departure]
            trust = assess(available, route, stop_coords, departure, cfg)
            current_delay, _ = observed_current_delay(
                available, stop_context, departure, cfg.stage2.stop_radius_m
            )
            last_ping = next((ping for ping in reversed(available) if ping.ts <= departure), None)
            for target_index in range(origin_index + 1, len(stop_coords)):
                actual = run.iloc[target_index]["actual_arrival"]
                target_schedule = scheduled[target_index]
                segment_id = f"{route_id}:{origin_index}:{target_index}"
                origin_actual = run.iloc[origin_index]["actual_arrival"]
                samples.append(
                    {
                        "date": run_date,
                        "bus_id": bus_id,
                        "mode": str(run.iloc[0]["mode"]),
                        "prediction_time": departure,
                        "available_at": departure,
                        "observed_at": actual,
                        "data_state": trust.data_state,
                        "scheduled_arrival": target_schedule,
                        "actual_arrival": actual,
                        "current_delay_s": current_delay,
                        "stops_remaining": len(stop_coords) - target_index,
                        "speed_kmh": last_ping.speed_kmh if last_ping else 0.0,
                        "weather_code": int(weather_by_day[run_date]),
                        "segment_id": segment_id,
                        "segment_travel_time_s": (actual - origin_actual).total_seconds(),
                        "segment_origin": origin_index,
                        "segment_target": target_index,
                        "stale_s": (
                            (departure - trust.last_ping_ts).total_seconds()
                            if trust.last_ping_ts is not None
                            else 0.0
                        ),
                        "last_ping_ts": trust.last_ping_ts,
                    }
                )
    return samples


def _error_buckets(
    training: list[dict[str, Any]],
) -> tuple[dict[int, list[int]], dict[int, list[int]]]:
    current: dict[int, list[int]] = defaultdict(list)
    schedule: dict[int, list[int]] = defaultdict(list)
    for row in training:
        remaining = int(row["stops_remaining"])
        schedule[remaining].append(
            int((row["actual_arrival"] - row["scheduled_arrival"]).total_seconds())
        )
        if row["data_state"] == "fresh":
            predicted = row["scheduled_arrival"] + timedelta(
                seconds=int(row["current_delay_s"] or 0)
            )
            current[remaining].append(
                int((row["actual_arrival"] - predicted).total_seconds())
            )
    return current, schedule


def _baseline_rows(
    samples: list[dict[str, Any]],
    current_errors: dict[int, list[int]],
    schedule_errors: dict[int, list[int]],
    stale_after_s: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    current_rows: list[dict[str, Any]] = []
    schedule_rows: list[dict[str, Any]] = []
    for row in samples:
        remaining = int(row["stops_remaining"])
        current = predict_baseline(
            row["scheduled_arrival"],
            row["current_delay_s"],
            remaining,
            current_errors,
            row["data_state"],
            int(row["stale_s"]),
            stale_after_s,
        )
        if current.p10 is not None and current.p50 is not None and current.p90 is not None:
            current_rows.append(
                {
                    "remaining": remaining,
                    "actual": row["actual_arrival"],
                    "p10": current.p10,
                    "p50": current.p50,
                    "p90": current.p90,
                }
            )
        errors = schedule_errors.get(remaining) or [
            value for values in schedule_errors.values() for value in values
        ]
        p50 = row["scheduled_arrival"]
        if errors:
            p10 = p50 + timedelta(seconds=min(float(np.quantile(errors, 0.1)), 0.0))
            p90 = p50 + timedelta(seconds=max(float(np.quantile(errors, 0.9)), 0.0))
        else:
            p10 = p90 = p50
        schedule_rows.append(
            {
                "remaining": remaining,
                "actual": row["actual_arrival"],
                "p10": p10,
                "p50": p50,
                "p90": p90,
            }
        )
    return current_rows, schedule_rows


def _feature_matrices(
    train: list[dict[str, Any]],
    validation: list[dict[str, Any]],
    test: list[dict[str, Any]],
    names: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    history = [row for row in train if row["data_state"] == "fresh"]
    training_fresh = history
    validation_fresh = [row for row in validation if row["data_state"] == "fresh"]
    test_fresh = [row for row in test if row["data_state"] == "fresh"]
    return (
        build_features(training_fresh, names, history),
        build_features(validation_fresh, names, history),
        build_features(test_fresh, names, history),
    )


def _fit_candidates(
    train: list[dict[str, Any]],
    validation: list[dict[str, Any]],
    feature_names: list[str],
) -> tuple[QuantileModel, dict[str, Any], float, int]:
    matrices = _feature_matrices(train, validation, [], feature_names)
    train_matrix, validation_matrix, _ = matrices
    train_fresh = [row for row in train if row["data_state"] == "fresh"]
    validation_fresh = [row for row in validation if row["data_state"] == "fresh"]
    targets = [
        (row["actual_arrival"] - row["scheduled_arrival"]).total_seconds()
        for row in train_fresh
    ]
    best: tuple[float, QuantileModel, dict[str, Any]] | None = None
    for parameters in _PARAMETER_GRID:
        candidate = train_model(
            train_matrix,
            targets,
            (0.1, 0.5, 0.9),
            parameters,
        )
        low, median, high = predict_model(candidate, validation_matrix)
        model_rows = [
            {
                "remaining": row["stops_remaining"],
                "actual": row["actual_arrival"],
                "p10": row["scheduled_arrival"] + timedelta(seconds=float(low[index])),
                "p50": row["scheduled_arrival"] + timedelta(seconds=float(median[index])),
                "p90": row["scheduled_arrival"] + timedelta(seconds=float(high[index])),
            }
            for index, row in enumerate(validation_fresh)
        ]
        candidate_mae = _metric(model_rows)[0]
        if best is None or candidate_mae < best[0]:
            best = (candidate_mae, candidate, parameters)
    if best is None:
        raise ValueError("No validation model could be trained")
    _, selected, selected_parameters = best
    return selected, selected_parameters, best[0], len(validation_fresh)


def _model_rows(
    model: QuantileModel,
    samples: list[dict[str, Any]],
    features: pd.DataFrame,
) -> list[dict[str, Any]]:
    low, median, high = predict_model(model, features)
    return [
        {
            "remaining": int(row["stops_remaining"]),
            "actual": row["actual_arrival"],
            "p10": row["scheduled_arrival"] + timedelta(seconds=float(low[index])),
            "p50": row["scheduled_arrival"] + timedelta(seconds=float(median[index])),
            "p90": row["scheduled_arrival"] + timedelta(seconds=float(high[index])),
        }
        for index, row in enumerate(samples)
    ]


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
    report_path: str | Path = "eval/stage2_model_report.md",
) -> dict[str, float | bool]:
    """Tune on validation, then report a single final chronological test."""
    cfg = load_config(config_path)
    samples = _sample_rows(config_path, routes, seed)
    day_records = [{"date": day} for day in sorted({row["date"] for row in samples})]
    train_days_raw, validation_days_raw, test_days_raw = split_by_day(day_records, seed)
    train_days = cast(list[dict[str, date]], train_days_raw)
    validation_days = cast(list[dict[str, date]], validation_days_raw)
    test_days = cast(list[dict[str, date]], test_days_raw)
    train_set = {row["date"] for row in train_days}
    validation_set = {row["date"] for row in validation_days}
    test_set = {row["date"] for row in test_days}
    train = [row for row in samples if row["date"] in train_set]
    validation = [row for row in samples if row["date"] in validation_set]
    test = [row for row in samples if row["date"] in test_set]
    if not train or not validation or not test:
        raise ValueError("Chronological split produced an empty partition")

    _, parameters, validation_mae, val_points = _fit_candidates(
        train, validation, cfg.stage2.features
    )
    current_errors, schedule_errors = _error_buckets(train)
    baseline_validation_rows, _ = _baseline_rows(
        [row for row in validation if row["data_state"] == "fresh"],
        current_errors,
        schedule_errors,
        cfg.stage1.stale_after_s,
    )
    baseline_validation_mae = _metric(baseline_validation_rows)[0]
    use_model = (
        len({row["date"] for row in train if row["data_state"] == "fresh"})
        >= cfg.stage2.min_history_days
        and validation_mae < baseline_validation_mae
    )

    ablation_features = [
        name for name in cfg.stage2.features if name not in {"hour", "weather_code"}
    ]
    _, ablation_parameters, _, _ = _fit_candidates(
        train, validation, ablation_features
    )

    train_fresh = [row for row in train if row["data_state"] == "fresh"]
    train_matrix = build_features(train_fresh, cfg.stage2.features, train_fresh)
    train_targets = [
        (row["actual_arrival"] - row["scheduled_arrival"]).total_seconds()
        for row in train_fresh
    ]
    final_model = train_model(train_matrix, train_targets, (0.1, 0.5, 0.9), parameters)
    ablation_matrix = build_features(train_fresh, ablation_features, train_fresh)
    final_ablation = train_model(
        ablation_matrix, train_targets, (0.1, 0.5, 0.9), ablation_parameters
    )

    current_rows, schedule_rows = _baseline_rows(
        test, current_errors, schedule_errors, cfg.stage1.stale_after_s
    )
    test_fresh = [row for row in test if row["data_state"] == "fresh"]
    test_features = build_features(test_fresh, cfg.stage2.features, train_fresh)
    model_rows = _model_rows(final_model, test_fresh, test_features)
    ablation_test_features = build_features(test_fresh, ablation_features, train_fresh)
    ablation_rows = _model_rows(final_ablation, test_fresh, ablation_test_features)

    overall_model = _metric(model_rows)[0]
    overall_baseline = _metric(current_rows)[0]
    overall_schedule = _metric(schedule_rows)[0]
    full_gain = overall_baseline - overall_model
    ablation_gain = overall_baseline - _metric(ablation_rows)[0]
    gain_remaining = 100.0 * ablation_gain / full_gain if abs(full_gain) > 1e-9 else float("nan")
    bucket_values = sorted(
        {int(row["remaining"]) for row in model_rows + current_rows + schedule_rows}
    )
    importance = np.mean(
        [estimator.feature_importances_ for estimator in final_model.estimators], axis=0
    )
    importance_rows = sorted(
        zip(final_model.feature_names, importance, strict=True),
        key=lambda item: (-float(item[1]), item[0]),
    )
    mae, median, coverage = _metric(model_rows)
    model_coverage = coverage
    baseline_coverage = _metric(current_rows)[2]
    lines = [
        "# Stage 2 Model Evaluation",
        "",
        "[simulated] Chronological day split: 60% train / 20% validation / 20% test; "
        f"seed `{seed}`.",
        f"[simulated] Test dates: `{min(test_set)}` through `{max(test_set)}`.",
        f"[simulated] Training days: **{len(train_set)}**; "
        f"validation days: **{len(validation_set)}**; "
        f"test days: **{len(test_set)}**.",
        f"[simulated] Validation model MAE: **{validation_mae:.2f} min** "
        f"on {val_points} fresh cases; "
        f"current-delay baseline MAE: **{baseline_validation_mae:.2f} min**.",
        f"[simulated] Selected parameters (validation only): `{parameters}`.",
        (
            "[simulated] `stage2.use_model=true`: validation model MAE beats the "
            "current-delay baseline."
            if use_model
            else "[simulated] `stage2.use_model=false`: model did not beat the "
            "current-delay baseline on validation."
        ),
        "",
        "## [simulated] One-time Test Results",
        "",
        "MAE and median absolute error are minutes; coverage is the fraction of actual "
        "arrivals within p10-p90.",
        "",
        "| Predictor | MAE | Median AE | P10-P90 coverage | N |",
        "|---|---:|---:|---:|---:|",
        f"| [simulated] Model (fresh predictions) | {_metric_line(model_rows)} | "
        f"{len(model_rows)} |",
        f"| [simulated] Current-delay baseline | {_metric_line(current_rows)} | "
        f"{len(current_rows)} |",
        f"| [simulated] Schedule-only reference | {_metric_line(schedule_rows)} | "
        f"{len(schedule_rows)} |",
        "",
        "## [simulated] Test Results by Stops Remaining",
        "",
        "| Stops remaining | Predictor | MAE (min) | Median AE (min) | P10-P90 coverage | N |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for remaining in bucket_values:
        for label, rows in (
            ("Model", model_rows),
            ("Current-delay baseline", current_rows),
            ("Schedule-only reference", schedule_rows),
        ):
            subset = [row for row in rows if int(row["remaining"]) == remaining]
            if subset:
                lines.append(
                    f"| {remaining} | [simulated] {label} | "
                    f"{_metric_line(subset)} | {len(subset)} |"
                )
    lines.extend(
        [
            "",
            "## Feature Importance",
            "",
            "[simulated] Mean LightGBM split importance across p10, p50, and p90 models.",
            "",
            "| Feature | Mean importance |",
            "|---|---:|",
        ]
    )
    lines.extend(f"| {name} | {float(value):.1f} |" for name, value in importance_rows)
    lines.extend(
        [
            "",
            "## Feature Ablation",
            "",
            f"[simulated] Ablation retrained without `hour` and `weather_code`; selected "
            f"parameters on validation: `{ablation_parameters}`.",
            f"[simulated] Full-feature model MAE gain over current-delay baseline: "
            f"**{full_gain:.2f} min**.",
            f"[simulated] Ablated model MAE: **{_metric(ablation_rows)[0]:.2f} min**; "
            f"gain over baseline: **{ablation_gain:.2f} min** "
            f"({gain_remaining:.1f}% of the full-feature gain remains).",
            "[simulated] Gains from `hour` and `weather_code` may reflect the "
            "simulator's own rules.",
            "",
            "## Evaluation Notes",
            "",
            f"[simulated] Model predictions: **{len(model_rows)}** fresh cases; current-delay "
            f"baseline predictions: **{len(current_rows)}** cases; schedule reference: "
            f"**{len(schedule_rows)}** cases.",
            (
                f"[simulated] Model test coverage ({model_coverage:.3f}) is "
                f"below current-delay baseline coverage ({baseline_coverage:.3f})."
                if model_coverage < baseline_coverage
                else f"[simulated] Model test coverage ({model_coverage:.3f}) "
                f"matches or exceeds current-delay baseline coverage "
                f"({baseline_coverage:.3f})."
            ),
            "[simulated] Quantiles are sorted at prediction time to enforce p10 <= p50 <= p90.",
            "[simulated] Feature history and baseline error quantiles use training days only; "
            "model training uses fresh records only.",
            "",
        ]
    )
    report = Path(report_path)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines), encoding="utf-8")
    return {
        "mae_min": mae,
        "median_absolute_error_min": median,
        "coverage": coverage,
        "baseline_mae_min": overall_baseline,
        "schedule_mae_min": overall_schedule,
        "use_model": use_model,
    }


def main() -> None:
    """Run the Stage 2 model evaluation and write its report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, default=Path("eval/stage2_model_report.md"))
    arguments = parser.parse_args()
    run(arguments.config, arguments.routes, arguments.seed, arguments.report)


if __name__ == "__main__":
    main()
