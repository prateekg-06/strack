"""Evaluate Stage 4 reason rules on chronological simulated TEST days."""

from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd

from bug.config import BugConfig, load_config
from bug.schema import ExternalContext, Mode, Ping, StatusRecord
from bug.stage1_trust import assess
from bug.stage4_explain import explain
from sim.simulator import generate_data

_REASON_ORDER = (
    "long_stop",
    "route_change",
    "traffic",
    "breakdown_suspected",
    "safety",
    "unknown",
)
_CAUSE_ORDER = _REASON_ORDER[:-1]
_INCIDENT_TARGET = {
    "long_stop": "long_stop",
    "road_closure": "traffic",
    "breakdown": "breakdown_suspected",
}
_METERS_PER_DEGREE = 111_320.0


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    result = pd.Timestamp(value).date()
    if not isinstance(result, date):
        raise ValueError(f"Expected a date, received {type(value).__name__}")
    return result


def _as_datetime(value: object) -> datetime:
    if isinstance(value, pd.Timestamp):
        converted = value.to_pydatetime()
        if not isinstance(converted, datetime):
            raise ValueError("Evaluation timestamp did not convert to datetime")
        result = converted
    elif isinstance(value, datetime):
        result = value
    else:
        raise ValueError(f"Expected a datetime, received {type(value).__name__}")
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("Evaluation datetimes must be timezone-aware")
    return result


def _route_id(bus_id: str) -> str:
    return "_".join(bus_id.split("_")[:2])


def _nearest_segment(point: tuple[float, float], route: list[tuple[float, float]]) -> int:
    if len(route) < 2:
        raise ValueError("At least two route points are required to identify a segment")
    latitude_scale = _METERS_PER_DEGREE
    longitude_scale = _METERS_PER_DEGREE * math.cos(math.radians(point[0]))
    nearest_index = 0
    nearest_distance = math.inf
    for index, (start, end) in enumerate(zip(route, route[1:], strict=False)):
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
        if distance < nearest_distance:
            nearest_index = index
            nearest_distance = distance
    return nearest_index


def _day_splits(days: list[date], cfg: BugConfig) -> tuple[set[date], set[date]]:
    evaluation = cfg.raw.get("evaluation")
    if not isinstance(evaluation, dict):
        raise ValueError("evaluation config must be a mapping")
    train_fraction = float(evaluation["train_fraction"])
    validation_fraction = float(evaluation["validation_fraction"])
    train_end = math.floor(len(days) * train_fraction)
    test_start = math.floor(len(days) * (train_fraction + validation_fraction))
    return set(days[:train_end]), set(days[test_start:])


def _ping_rows(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    frame = tables["pings"].copy()
    frame["_date"] = pd.to_datetime(frame["ts"], utc=True).dt.date
    return frame


def _segment_assignments(
    frame: pd.DataFrame,
    routes: dict[str, list[tuple[float, float]]],
) -> list[tuple[str, int, float]]:
    assignments: list[tuple[str, int, float]] = []
    for row in frame.to_dict(orient="records"):
        route_id = _route_id(str(row["bus_id"]))
        route = routes.get(route_id)
        if route is None:
            raise ValueError(f"No route geometry for {route_id}")
        segment_index = _nearest_segment((float(row["lat"]), float(row["lon"])), route)
        assignments.append(
            (route_id, segment_index, float(row["speed_kmh"]))
        )
    return assignments


def _train_segment_medians(
    frame: pd.DataFrame,
    train_days: set[date],
    routes: dict[str, list[tuple[float, float]]],
) -> dict[tuple[str, int], float]:
    train = frame[frame["_date"].isin(train_days)]
    speeds: dict[tuple[str, int], list[float]] = defaultdict(list)
    for route_id, segment_index, speed in _segment_assignments(train, routes):
        if speed > 0:
            speeds[(route_id, segment_index)].append(speed)
    return {key: float(np.median(values)) for key, values in speeds.items()}


def _incident_at(
    timestamp: datetime,
    incidents: list[dict[str, Any]],
) -> str:
    for incident in incidents:
        if incident["start_ts"] <= timestamp < incident["end_ts"]:
            return str(incident["type"])
    return "none"


def _make_record(
    bus_id: str,
    mode: str,
    sample_time: datetime,
    scheduled_arrival: datetime,
    trust: Any,
) -> StatusRecord:
    return StatusRecord(
        bus_id=bus_id,
        stop_id="stage4-evaluation",
        mode=cast(Mode, mode),
        ts=sample_time,
        scheduled_arrival=scheduled_arrival,
        current_delay_s=None,
        offline_s=trust.offline_s,
        last_ping_ts=trust.last_ping_ts,
        location=trust.location,
        data_state=trust.data_state,
        signals=list(trust.signals),
        eta_p10=None,
        eta_p50=None,
        eta_p90=None,
        eta_source="none",
        window_start=scheduled_arrival,
        window_end=scheduled_arrival,
        p_late=None,
        child_status="unknown",
        action="none",
        next_update_ts=None,
        reason_code=None,
        reason_source="none",
        message=None,
    )


def _sample_rows(
    tables: dict[str, pd.DataFrame],
    cfg: BugConfig,
    train_days: set[date],
    test_days: set[date],
) -> list[dict[str, Any]]:
    ping_frame = _ping_rows(tables)
    routes = {
        str(route_id): [
            (float(row["lat"]), float(row["lon"]))
            for row in frame.sort_values("point_index").to_dict(orient="records")
        ]
        for route_id, frame in tables["routes"].groupby("route_id")
    }
    stops = {
        str(route_id): [
            (float(row["lat"]), float(row["lon"]))
            for row in frame.sort_values("stop_sequence").to_dict(orient="records")
        ]
        for route_id, frame in tables["stops"].groupby("route_id")
    }
    train_medians = _train_segment_medians(ping_frame, train_days, routes)
    weather_by_day = {
        _as_date(row["date"]): int(row["weather_code"])
        for row in tables["weather"].to_dict(orient="records")
    }
    incidents_by_run: dict[tuple[str, date], list[dict[str, Any]]] = defaultdict(list)
    for incident in tables["incidents"].to_dict(orient="records"):
        incidents_by_run[(str(incident["bus_id"]), _as_date(incident["date"]))].append(
            {
                **incident,
                "start_ts": _as_datetime(incident["start_ts"]),
                "end_ts": _as_datetime(incident["end_ts"]),
            }
        )

    pings_by_run: dict[tuple[str, date], list[Ping]] = {}
    segments_by_run: dict[tuple[str, date], list[tuple[str, int]]] = {}
    for (bus_id, run_day), frame in ping_frame.groupby(["bus_id", "_date"], sort=True):
        key = (str(bus_id), run_day)
        ordered = frame.sort_values("ts").reset_index(drop=True)
        pings_by_run[key] = [
            Ping(
                bus_id=str(row["bus_id"]),
                ts=_as_datetime(row["ts"]),
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                speed_kmh=float(row["speed_kmh"]),
                heading=float(row["heading"]),
                accuracy_m=float(row["accuracy_m"]),
            )
            for row in ordered.to_dict(orient="records")
        ]
        assignments = _segment_assignments(ordered, routes)
        segments_by_run[key] = [(route_id, segment) for route_id, segment, _ in assignments]

    arrival_frame = tables["arrivals"].copy()
    arrival_frame["_date"] = arrival_frame["date"].map(_as_date)
    samples: list[dict[str, Any]] = []
    sample_step_s = cfg.stage1.stale_after_s
    for (bus_id_value, run_day), run_frame in arrival_frame.groupby(
        ["bus_id", "_date"], sort=True
    ):
        bus_id = str(bus_id_value)
        if run_day not in test_days:
            continue
        key = (bus_id, run_day)
        pings = pings_by_run.get(key, [])
        if not pings:
            continue
        route_id = _route_id(bus_id)
        route = routes[route_id]
        run_incidents = incidents_by_run.get(key, [])
        schedules = run_frame.sort_values("scheduled_arrival")
        scheduled_arrival = _as_datetime(schedules.iloc[0]["scheduled_arrival"])
        weather_code = weather_by_day.get(run_day)
        sample_time = pings[0].ts
        end_time = pings[-1].ts
        ping_index = 0
        while sample_time <= end_time:
            while ping_index + 1 < len(pings) and pings[ping_index + 1].ts <= sample_time:
                ping_index += 1
            available = pings[: ping_index + 1]
            trust = assess(available, route, stops[route_id], sample_time, cfg)
            segment_key = segments_by_run[key][ping_index]
            current_segment_speeds = [
                ping.speed_kmh
                for ping, segment in zip(available, segments_by_run[key], strict=False)
                if segment == segment_key and ping.speed_kmh > 0
            ]
            observed_speed = (
                float(np.median(current_segment_speeds))
                if current_segment_speeds
                else None
            )
            recent_speeds = tuple(ping.speed_kmh for ping in available[-3:])
            context = ExternalContext(
                weather_code=weather_code,
                traffic_flag=False,
                human_note=None,
                observed_segment_speed_kmh=observed_speed,
                train_median_segment_speed_kmh=train_medians.get(segment_key),
                recent_speeds_kmh=recent_speeds,
            )
            record = _make_record(
                bus_id,
                str(schedules.iloc[0]["mode"]),
                sample_time,
                scheduled_arrival,
                trust,
            )
            result = explain(record, trust.signals, context, cfg)
            incident_type = _incident_at(sample_time, run_incidents)
            target = _INCIDENT_TARGET.get(incident_type, "unknown")
            samples.append(
                {
                    "date": run_day,
                    "bus_id": bus_id,
                    "incident_type": incident_type,
                    "target_reason": target,
                    "reason": result.reason_code or "unknown",
                    "reason_source": result.reason_source,
                    "unknown": result.reason_code == "unknown",
                    "signals": tuple(trust.signals),
                    "data_state": trust.data_state,
                }
            )
            sample_time += timedelta(seconds=sample_step_s)
    return samples


def _report_lines(
    samples: list[dict[str, Any]],
    train_days: set[date],
    test_days: set[date],
) -> list[str]:
    unknown_count = sum(bool(row["unknown"]) for row in samples)
    incident_samples = [row for row in samples if row["incident_type"] != "none"]
    no_incident_samples = [row for row in samples if row["incident_type"] == "none"]
    incident_unknown = sum(bool(row["unknown"]) for row in incident_samples)
    type_order = ("long_stop", "road_closure", "breakdown", "none")
    matrix = {
        actual: Counter(
            row["reason"] for row in samples
            if row["incident_type"] == actual
        )
        for actual in type_order
    }
    incident_cause_metrics: dict[str, tuple[int, int, int]] = {}
    no_incident_cause_counts: dict[str, int] = {}
    for cause in _CAUSE_ORDER:
        true_positives = sum(
            row["target_reason"] == cause and row["reason"] == cause
            for row in incident_samples
        )
        predicted = sum(row["reason"] == cause for row in incident_samples)
        support = sum(row["target_reason"] == cause for row in incident_samples)
        incident_cause_metrics[cause] = (
            true_positives,
            predicted,
            support,
        )
        no_incident_cause_counts[cause] = sum(
            row["reason"] == cause for row in no_incident_samples
        )
    named_without_confirmation = sum(
        row["reason"] in _CAUSE_ORDER for row in no_incident_samples
    )
    named_with_confirmation = sum(
        row["reason"] in _CAUSE_ORDER and row["reason_source"] == "confirmed"
        for row in no_incident_samples
    )
    no_incident_count = len(no_incident_samples)
    traffic_false_named = no_incident_cause_counts["traffic"]

    def format_rate(numerator: int, denominator: int) -> str:
        if denominator == 0:
            return "n/a"
        return f"{numerator / denominator:.1%}"

    lines = [
        "# Stage 4 Explanation Evaluation",
        "",
        "[simulated] Rules and mappings were not tuned on TEST. Segment medians use "
        "TRAIN-day moving pings only.",
        "",
        f"[simulated] Chronological split: {len(train_days)} TRAIN days, "
        f"{len(test_days)} TEST days; {len(samples)} sampled prediction points.",
        "[simulated] A prediction point is sampled every configured "
        "`stage1.stale_after_s` during each TEST run. Only pings available at or before "
        "that point are passed to Stage 1 and Stage 4. Incident intervals are joined "
        "after prediction for evaluation labels only.",
        "[simulated] Label mapping for the Stage 4 reason taxonomy: `long_stop` -> "
        "`long_stop`, `road_closure` -> `traffic`, `breakdown` -> "
        "`breakdown_suspected`, and no active incident -> `unknown`.",
        "[simulated] The simulator has no independent traffic-flag series; the evaluation "
        "passes `traffic_flag=False`. It treats nonzero `weather_code` as a weather flag "
        "and code 0 as clear.",
        "",
        "## [simulated] TEST incident-only cause metrics",
        "",
        f"[simulated] `unknown` output: {unknown_count}/{len(samples)} "
        f"({unknown_count / len(samples):.3f})." if samples else
        "[simulated] `unknown` output: n/a (no TEST samples).",
        f"[simulated] `unknown` among active-incident samples: {incident_unknown}/"
        f"{len(incident_samples)} "
        f"({incident_unknown / len(incident_samples):.3f})." if incident_samples else
        "[simulated] `unknown` among active-incident samples: n/a (no active incidents).",
        "",
        "[simulated] Precision and recall below use incident-labeled TEST points only. "
        "Predictions on no-incident points are excluded from these cause metrics.",
        "",
        (
            "| [simulated] Cause | Incident TP | Incident predictions | Incident "
            "support | Precision | Recall |"
        ),
        "|---|---:|---:|---:|---:|---:|",
    ]
    for cause, (true_positives, predicted, support) in incident_cause_metrics.items():
        precision = (
            format_rate(true_positives, predicted) if predicted else "n/a"
        )
        recall = format_rate(true_positives, support) if support else "n/a"
        lines.append(
            f"| [simulated] {cause} | {true_positives} | {predicted} | {support} | "
            f"{precision} | {recall} |"
        )
    lines.extend(
        [
            "",
            "## [simulated] TEST false named causes on no-incident points",
            "",
            "[simulated] Each rate is the count of that auto/confirmed reason among "
            "no-incident points divided by all no-incident points.",
            "",
            (
                "| [simulated] Cause | No-incident named outputs | No-incident points | "
                "False-named-cause rate |"
            ),
            "|---|---:|---:|---:|",
        ]
    )
    for cause, count in no_incident_cause_counts.items():
        lines.append(
            f"| [simulated] {cause} | {count} | {no_incident_count} | "
            f"{format_rate(count, no_incident_count)} |"
        )
    lines.extend(
        [
            "",
            f"[simulated] No-incident points where Stage 4 would name a cause without "
            f"the parent-facing confirmation rule: {named_without_confirmation}/"
            f"{no_incident_count} ({format_rate(named_without_confirmation, no_incident_count)}).",
            f"[simulated] No-incident points where a cause is nameable with the "
            f"confirmation rule (`reason_source == confirmed`): {named_with_confirmation}/"
            f"{no_incident_count} ({format_rate(named_with_confirmation, no_incident_count)}). "
            "This evaluation supplies no human confirmation notes.",
            "[simulated] `unknown` on a no-incident point is the correct output; it is "
            "not counted as an incident-cause match.",
            "",
            "",
            "## [simulated] TEST confusion matrix",
            "",
            "Rows are incident labels active at the prediction point; columns are "
            "Stage 4 `reason_code` outputs.",
            "",
            "| [simulated] Actual \\ Predicted | "
            + " | ".join(_REASON_ORDER)
            + " |",
            "|---|"
            + "---:|" * len(_REASON_ORDER),
        ]
    )
    for actual in type_order:
        if not matrix[actual] and actual != "none":
            continue
        label = "no_incident" if actual == "none" else actual
        lines.append(
            f"| [simulated] {label} | "
            + " | ".join(str(matrix[actual][reason]) for reason in _REASON_ORDER)
            + " |"
        )
    lines.extend(
        [
            "",
            "## [simulated] Limits",
            "",
            "The simulator creates `long_stop`, `road_closure`, and `breakdown` events "
            "as stationary waits at a stop and emits GPS pings throughout those events. "
            "Stage 1's `long_stop` signal is specifically for stationary locations away "
            "from stops, and the simulator supplies no breakdown-specific telemetry. "
            "Stage 4 does not identify incident types on this simulator. The traffic "
            f"rule fires on {format_rate(traffic_false_named, no_incident_count)} of "
            "no-incident points, so parent-facing causes require human confirmation.",
            "Weather-code semantics are not documented beyond category values; treating "
            "nonzero codes as a weather flag is an evaluation assumption. No traffic flag "
            "is synthesized from incident labels or simulator traffic internals.",
            "",
        ]
    )
    return lines


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes_count: int = 3,
    seed: int = 42,
    report_path: str | Path = "eval/stage4_report.md",
) -> dict[str, float | int]:
    """Evaluate rules and write a report using only chronological TEST days."""
    cfg = load_config(config_path)
    tables = generate_data(
        routes=routes_count,
        days=60,
        seed=seed,
        config_path=config_path,
    )
    days = sorted({_as_date(value) for value in tables["arrivals"]["date"]})
    train_days, test_days = _day_splits(days, cfg)
    samples = _sample_rows(tables, cfg, train_days, test_days)
    lines = _report_lines(samples, train_days, test_days)
    report_text = "\n".join(lines)
    report = Path(report_path)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(report_text + "\n", encoding="utf-8")
    print(report_text)
    no_incident_samples = [row for row in samples if row["incident_type"] == "none"]
    return {
        "samples": len(samples),
        "unknown_count": sum(bool(row["unknown"]) for row in samples),
        "test_days": len(test_days),
        "no_incident_named_without_confirmation": sum(
            row["reason"] in _CAUSE_ORDER for row in no_incident_samples
        ),
        "no_incident_named_with_confirmation": sum(
            row["reason"] in _CAUSE_ORDER and row["reason_source"] == "confirmed"
            for row in no_incident_samples
        ),
    }


def main() -> None:
    """Run the held-out Stage 4 evaluation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, default=Path("eval/stage4_report.md"))
    args = parser.parse_args()
    run(args.config, args.routes, args.seed, args.report)


if __name__ == "__main__":
    main()
