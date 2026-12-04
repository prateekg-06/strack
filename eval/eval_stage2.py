"""Held-out [simulated] evaluation for the no-model Stage 2 baseline."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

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
from sim.simulator import generate_data


def _ping_rows(
    frame: pd.DataFrame, bus_id: str, run_date: date
) -> list[dict[str, Any]]:
    matching = frame[frame["bus_id"] == bus_id].copy()
    matching["_day"] = pd.to_datetime(matching["ts"], utc=True).dt.date
    return (
        matching[matching["_day"] == run_date]
        .sort_values("ts")
        .to_dict(orient="records")
    )


def _make_ping(row: dict[str, Any]) -> Ping:
    return Ping(
        bus_id=str(row["bus_id"]),
        ts=row["ts"],
        lat=float(row["lat"]),
        lon=float(row["lon"]),
        speed_kmh=float(row["speed_kmh"]),
        heading=float(row["heading"]),
        accuracy_m=float(row["accuracy_m"]),
    )


def _departure_time(pings: list[Ping], arrival: datetime, route_index: int) -> datetime | None:
    del route_index
    later = [ping for ping in pings if ping.ts >= arrival]
    for ping in later:
        if ping.speed_kmh > 0:
            return ping.ts
    return None


def _pearson(values_x: list[float], values_y: list[float]) -> float:
    """Return Pearson correlation, or NaN when either series has no variance."""
    if len(values_x) < 2:
        return float("nan")
    series_x = pd.Series(values_x)
    series_y = pd.Series(values_y)
    return float(series_x.corr(series_y)) if len(series_x) > 1 else float("nan")


def _count_share(counts: dict[str, int], total: int, source: str) -> str:
    """Format one source count and its share of prediction points."""
    count = counts[source]
    fraction = count / total if total else 0.0
    return f"{count}/{total} ({fraction:.3f})"


def _schedule_prediction(
    scheduled: datetime,
    remaining: int,
    train_errors: dict[int, list[int]],
) -> tuple[datetime, datetime, datetime]:
    """Build schedule-only p10/p50/p90 from train-only bucketed errors."""
    errors = list(train_errors.get(remaining, []))
    if not errors:
        errors = [value for values in train_errors.values() for value in values]
    p50 = scheduled
    if not errors:
        return p50, p50, p50
    low_error = float(np.quantile(np.asarray(errors), 0.10))
    high_error = float(np.quantile(np.asarray(errors), 0.90))
    p10 = p50 + pd.to_timedelta(min(low_error, 0.0), unit="s")
    p90 = p50 + pd.to_timedelta(max(high_error, 0.0), unit="s")
    return p10, p50, p90


def _metric(rows: list[dict[str, float | int]]) -> tuple[float, float, float]:
    if not rows:
        return 0.0, 0.0, 0.0
    errors = [abs(float(row["error_s"])) for row in rows]
    mae_min = sum(errors) / len(errors) / 60.0
    median_s = float(pd.Series(errors).median())
    coverage = sum(bool(row["covered"]) for row in rows) / len(rows)
    return mae_min, median_s / 60.0, coverage


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
    report_path: str | Path = "eval/stage2_baseline_report.md",
) -> dict[str, float]:
    """Evaluate the baseline on chronological held-out simulated days."""
    cfg = load_config(config_path)
    tables = generate_data(routes=routes, days=60, seed=seed, config_path=config_path)
    arrivals = tables["arrivals"]
    pings_frame = tables["pings"]
    stops = tables["stops"]
    routes_frame = tables["routes"]

    day_records = [{"date": value} for value in sorted(set(arrivals["date"].tolist()))]
    train_records, _, test_records = split_by_day(day_records, seed=seed)
    train_days = {record["date"] for record in train_records}
    test_days = {record["date"] for record in test_records}

    train_errors: dict[int, list[int]] = defaultdict(list)
    schedule_train_errors: dict[int, list[int]] = defaultdict(list)
    for _, run_row in arrivals[arrivals["date"].isin(train_days)].groupby(
        ["bus_id", "date", "mode"], sort=True
    ):
        run_row = run_row.sort_values("scheduled_arrival")
        for target_index, target_row in run_row.reset_index(drop=True).iterrows():
            remaining = len(run_row) - target_index
            schedule_error = int(
                (target_row["actual_arrival"] - target_row["scheduled_arrival"])
                .total_seconds()
            )
            schedule_train_errors[remaining].append(schedule_error)

    def collect_training() -> None:
        for _, run_row in arrivals[arrivals["date"].isin(train_days)].groupby(
            ["bus_id", "date", "mode"], sort=True
        ):
            run_row = run_row.sort_values("scheduled_arrival")
            bus_id = str(run_row.iloc[0]["bus_id"])
            route_id = "_".join(bus_id.split("_")[:2])
            route_stops = stops[stops["route_id"] == route_id].sort_values("stop_sequence")
            route_points = routes_frame[
                routes_frame["route_id"] == route_id
            ].sort_values("point_index")
            route = list(zip(route_points["lat"], route_points["lon"], strict=False))
            stop_list = list(zip(route_stops["lat"], route_stops["lon"], strict=False))
            pings = [
                _make_ping(row)
                for row in _ping_rows(pings_frame, bus_id, run_row.iloc[0]["date"])
            ]

            for stop_index in range(len(stop_list) - 1):
                arrival_ping = next(
                    (
                        ping
                        for ping in pings
                        if distance_m(
                            (ping.lat, ping.lon), stop_list[stop_index]
                        ) <= cfg.stage2.stop_radius_m
                    ),
                    None,
                )
                if arrival_ping is None:
                    continue
                departure = _departure_time(pings, arrival_ping.ts, stop_index)
                if departure is None:
                    continue
                available = [ping for ping in pings if ping.ts <= departure]
                scheduled_by_stop = []
                for _, stop_row in route_stops.iterrows():
                    scheduled_by_stop.append(
                        run_row.iloc[0]["scheduled_arrival"]
                        + pd.to_timedelta(stop_row["scheduled_offset_s"], unit="s").to_pytimedelta()
                    )
                stop_context = [
                    (lat, lon, sequence, scheduled)
                    for (lat, lon), sequence, scheduled in zip(
                        stop_list,
                        route_stops["stop_sequence"].tolist(),
                        scheduled_by_stop,
                        strict=False,
                    )
                ]
                delay, _ = observed_current_delay(
                    available,
                    stop_context,
                    departure,
                    cfg.stage2.stop_radius_m,
                )
                if delay is None:
                    continue
                trust = assess(available, route, stop_list, departure, cfg)
                if trust.data_state not in {"fresh", "stale"}:
                    continue
                for target_index in range(stop_index + 1, len(stop_list)):
                    actual_row = run_row.iloc[target_index]
                    scheduled = scheduled_by_stop[target_index]
                    predicted = predict_baseline(
                        scheduled,
                        delay,
                        len(stop_list) - target_index,
                        [],
                        trust.data_state,
                        stale_s=(departure - trust.last_ping_ts).total_seconds()
                        if trust.last_ping_ts
                        else 0,
                        stale_after_s=cfg.stage1.stale_after_s,
                    )
                    if predicted.p50 is not None:
                        actual = actual_row["actual_arrival"]
                        remaining = len(stop_list) - target_index
                        error_s = int((actual - predicted.p50).total_seconds())
                        train_errors[remaining].append(error_s)
                        schedule_error_s = int((actual - scheduled).total_seconds())
                        schedule_train_errors[remaining].append(schedule_error_s)

    collect_training()

    test_rows: list[dict[str, float | int]] = []
    schedule_rows: list[dict[str, float | int]] = []
    eta_counts: dict[str, int] = defaultdict(int)
    eta_counts_by_remaining: dict[int, dict[str, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    observed_delays: list[float] = []
    true_remaining_errors: list[float] = []
    for _, run_row in arrivals[arrivals["date"].isin(test_days)].groupby(
        ["bus_id", "date", "mode"], sort=True
    ):
        run_row = run_row.sort_values("scheduled_arrival")
        bus_id = str(run_row.iloc[0]["bus_id"])
        route_id = "_".join(bus_id.split("_")[:2])
        route_stops = stops[stops["route_id"] == route_id].sort_values("stop_sequence")
        route_points = routes_frame[routes_frame["route_id"] == route_id].sort_values("point_index")
        route = list(zip(route_points["lat"], route_points["lon"], strict=False))
        stop_list = list(zip(route_stops["lat"], route_stops["lon"], strict=False))
        pings = [
            _make_ping(row)
            for row in _ping_rows(pings_frame, bus_id, run_row.iloc[0]["date"])
        ]

        scheduled_by_stop = []
        for _, stop_row in route_stops.iterrows():
            scheduled_by_stop.append(
                run_row.iloc[0]["scheduled_arrival"]
                + pd.to_timedelta(stop_row["scheduled_offset_s"], unit="s").to_pytimedelta()
            )

        run_start = scheduled_by_stop[0]
        available_at_start = [ping for ping in pings if ping.ts <= run_start]
        trust_at_start = assess(available_at_start, route, stop_list, run_start, cfg)
        for target_index in range(1, len(stop_list)):
            remaining = len(stop_list) - target_index
            actual_row = run_row.iloc[target_index]
            actual = actual_row["actual_arrival"]
            scheduled = scheduled_by_stop[target_index]
            if trust_at_start.data_state in {"suspect", "offline"}:
                eta_counts["none"] += 1
                eta_counts_by_remaining[remaining]["none"] += 1
            elif trust_at_start.data_state == "stale":
                predicted = predict_baseline(
                    scheduled,
                    None,
                    remaining,
                    train_errors,
                    "stale",
                    stale_s=(run_start - trust_at_start.last_ping_ts).total_seconds()
                    if trust_at_start.last_ping_ts
                    else 0,
                    stale_after_s=cfg.stage1.stale_after_s,
                )
                if predicted.p10 is None:
                    eta_counts["none"] += 1
                    eta_counts_by_remaining[remaining]["none"] += 1
            else:
                eta_counts["zero_delay"] += 1
                eta_counts_by_remaining[remaining]["zero_delay"] += 1
                predicted = predict_baseline(
                    scheduled,
                    0,
                    remaining,
                    train_errors,
                    "fresh",
                )
                if (
                    predicted.p10 is not None
                    and predicted.p50 is not None
                    and predicted.p90 is not None
                ):
                    test_rows.append({
                        "remaining": remaining,
                        "error_s": int((actual - predicted.p50).total_seconds()),
                        "covered": int(predicted.p10 <= actual <= predicted.p90),
                    })
                    true_remaining_errors.append(float((actual - scheduled).total_seconds()))
                    observed_delays.append(0.0)
            p10, p50, p90 = _schedule_prediction(
                scheduled, remaining, schedule_train_errors
            )
            schedule_rows.append({
                "remaining": remaining,
                "error_s": int((actual - p50).total_seconds()),
                "covered": int(p10 <= actual <= p90),
            })

        for stop_index in range(len(stop_list) - 1):
            arrival_ping = next(
                (
                    ping
                    for ping in pings
                    if distance_m(
                        (ping.lat, ping.lon), stop_list[stop_index]
                    ) <= cfg.stage2.stop_radius_m
                ),
                None,
            )
            if arrival_ping is None:
                continue
            departure = _departure_time(pings, arrival_ping.ts, stop_index)
            if departure is None:
                continue
            available = [ping for ping in pings if ping.ts <= departure]
            stop_context = [
                (lat, lon, sequence, scheduled)
                for (lat, lon), sequence, scheduled in zip(
                    stop_list,
                    route_stops["stop_sequence"].tolist(),
                    scheduled_by_stop,
                    strict=False,
                )
            ]
            delay, _ = observed_current_delay(
                available,
                stop_context,
                departure,
                cfg.stage2.stop_radius_m,
            )
            trust = assess(available, route, stop_list, departure, cfg)
            if trust.data_state not in {"fresh", "stale"}:
                for target_index in range(stop_index + 1, len(stop_list)):
                    remaining = len(stop_list) - target_index
                    actual_row = run_row.iloc[target_index]
                    actual = actual_row["actual_arrival"]
                    scheduled = scheduled_by_stop[target_index]
                    eta_counts["none"] += 1
                    eta_counts_by_remaining[remaining]["none"] += 1
                    schedule_p10, schedule_p50, schedule_p90 = _schedule_prediction(
                        scheduled,
                        remaining,
                        schedule_train_errors,
                    )
                    schedule_rows.append({
                        "remaining": remaining,
                        "error_s": int((actual - schedule_p50).total_seconds()),
                        "covered": int(schedule_p10 <= actual <= schedule_p90),
                    })
                continue
            for target_index in range(stop_index + 1, len(stop_list)):
                remaining = len(stop_list) - target_index
                predicted = predict_baseline(
                    scheduled_by_stop[target_index],
                    delay,
                    remaining,
                    train_errors,
                    trust.data_state,
                    stale_s=(departure - trust.last_ping_ts).total_seconds()
                    if trust.last_ping_ts
                    else 0,
                    stale_after_s=cfg.stage1.stale_after_s,
                )
                if predicted.p10 is None or predicted.p50 is None or predicted.p90 is None:
                    eta_counts["none"] += 1
                    eta_counts_by_remaining[remaining]["none"] += 1
                    continue
                if delay is None:
                    eta_counts["zero_delay"] += 1
                    eta_counts_by_remaining[remaining]["zero_delay"] += 1
                else:
                    eta_counts["observed_delay"] += 1
                    eta_counts_by_remaining[remaining]["observed_delay"] += 1
                actual_row = run_row.iloc[target_index]
                actual = actual_row["actual_arrival"]
                test_rows.append(
                    {
                        "remaining": remaining,
                        "error_s": int((actual - predicted.p50).total_seconds()),
                        "covered": int(predicted.p10 <= actual <= predicted.p90),
                    }
                )
                schedule_p10, schedule_p50, schedule_p90 = _schedule_prediction(
                    scheduled_by_stop[target_index],
                    remaining,
                    schedule_train_errors,
                )
                schedule_rows.append({
                    "remaining": remaining,
                    "error_s": int((actual - schedule_p50).total_seconds()),
                    "covered": int(schedule_p10 <= actual <= schedule_p90),
                })
                if delay is not None:
                    observed_delays.append(float(delay))
                    true_remaining_errors.append(
                        float((actual - scheduled_by_stop[target_index]).total_seconds())
                    )

    consecutive_delays_x: list[float] = []
    consecutive_delays_y: list[float] = []
    for _, run_row in arrivals[arrivals["date"].isin(test_days)].groupby(
        ["bus_id", "date", "mode"], sort=True
    ):
        run_row = run_row.sort_values("scheduled_arrival")
        delays = (
            run_row["actual_arrival"] - run_row["scheduled_arrival"]
        ).dt.total_seconds().tolist()
        consecutive_delays_x.extend(delays[:-1])
        consecutive_delays_y.extend(delays[1:])

    overall_mae, overall_median, overall_coverage = _metric(test_rows)
    schedule_mae, schedule_median, schedule_coverage = _metric(schedule_rows)
    buckets: dict[int, list[dict[str, float | int]]] = defaultdict(list)
    for row in test_rows:
        buckets[int(row["remaining"])].append(row)
    schedule_buckets: dict[int, list[dict[str, float | int]]] = defaultdict(list)
    for row in schedule_rows:
        schedule_buckets[int(row["remaining"])].append(row)

    delay_remaining_correlation = _pearson(observed_delays, true_remaining_errors)
    consecutive_delay_correlation = _pearson(
        consecutive_delays_x, consecutive_delays_y
    )

    lines = [
        "# Stage 2 Baseline Evaluation",
        "",
        f"[simulated] Chronological split: 60% train / 20% validation / 20% test; seed `{seed}`.",
        f"[simulated] Test dates: `{min(test_days)}` through `{max(test_days)}`.",
        "",
        "| Stops remaining | Current-delay MAE | Schedule-only MAE | "
        "Current median AE | Schedule median AE | "
        "Current coverage | Schedule coverage |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    remaining_values = sorted(set(buckets) | set(schedule_buckets))
    for remaining in remaining_values:
        current_mae, current_median, current_coverage = _metric(buckets[remaining])
        schedule_mae_r, schedule_median_r, schedule_coverage_r = _metric(
            schedule_buckets[remaining]
        )
        lines.append(
            f"| {remaining} | {current_mae:.2f} | {schedule_mae_r:.2f} | "
            f"{current_median:.2f} | {schedule_median_r:.2f} | "
            f"{current_coverage:.3f} | {schedule_coverage_r:.3f} |"
        )
    mae, median, coverage = overall_mae, overall_median, overall_coverage
    total_points = len(schedule_rows)
    none_count = eta_counts["none"]
    observed_count = eta_counts["observed_delay"]
    zero_count = eta_counts["zero_delay"]

    if total_points:
        none_share = none_count / total_points
        observed_share = observed_count / total_points
        zero_share = zero_count / total_points
    else:
        none_share = observed_share = zero_share = 0.0

    improvement_mae = schedule_mae - overall_mae
    if improvement_mae > 1e-9:
        verdict = (
            "The current-delay baseline beats schedule-only by "
            f"**{improvement_mae:.2f} MAE minutes**."
        )
    elif improvement_mae < -1e-9:
        verdict = (
            "Schedule-only beats the current-delay baseline by "
            f"**{-improvement_mae:.2f} MAE minutes**."
        )
    else:
        verdict = "The current-delay baseline and schedule-only have the same overall MAE."

    lines.extend([
        "",
        "## Overall Comparison",
        "",
        "| Predictor | MAE (min) | Median AE (min) | P10-P90 coverage |",
        "|---|---:|---:|---:|",
        "| Current-delay baseline | "
        f"{overall_mae:.2f} | {overall_median:.2f} | {overall_coverage:.3f} |",
        f"| Schedule-only | {schedule_mae:.2f} | {schedule_median:.2f} | {schedule_coverage:.3f} |",
        "",
        f"[simulated] {verdict}",
        "",
        "## Prediction Sources",
        "",
        f"[simulated] Total prediction points: **{total_points}**.",
        f"[simulated] eta_source=none: **{none_count}** ({none_share:.3f}); "
        f"observed current delay: **{observed_count}** ({observed_share:.3f}); "
        f"delay 0 (no stop passed): **{zero_count}** ({zero_share:.3f}).",
        "",
        "| Stops remaining | None count/share | Observed-delay count/share | Delay-0 count/share |",
        "|---:|---:|---:|---:|",
    ])
    for remaining in remaining_values:
        counts = eta_counts_by_remaining[remaining]
        total = sum(counts.values())
        lines.append(
            f"| {remaining} | {_count_share(counts, total, 'none')} | "
            f"{_count_share(counts, total, 'observed_delay')} | "
            f"{_count_share(counts, total, 'zero_delay')} |"
        )

    lines.extend([
        "",
        "## Carry-over Diagnostics",
        "",
        "[simulated] Correlation(current observed delay, true remaining error): "
        f"**{delay_remaining_correlation:.3f}**.",
        "[simulated] Correlation(delay at consecutive stops): "
        f"**{consecutive_delay_correlation:.3f}**.",
    ])

    path = Path(report_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"mae_min": mae, "median_absolute_error_min": median, "coverage": coverage}


def main() -> None:
    """Parse CLI arguments and run the Stage 2 baseline evaluation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, default=Path("eval/stage2_baseline_report.md"))
    args = parser.parse_args()
    run(args.config, args.routes, args.seed, args.report)


if __name__ == "__main__":
    main()
