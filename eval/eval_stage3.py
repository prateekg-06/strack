"""Test-only evaluation of Stage 3 decisions on simulated runs."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np

from bug.config import BugConfig, load_config
from bug.schema import AlertHistory, ChildStatus, EtaSource, StatusRecord
from bug.stage2_predict.baseline import predict_baseline, split_by_day
from bug.stage2_predict.features import build_features
from bug.stage2_predict.model import train_model
from bug.stage3_decide import decide
from eval.eval_stage2_model import (
    _apply_conformal_offset,
    _conformal_offset,
    _error_buckets,
    _fit_candidates,
    _model_rows,
    _sample_rows,
)


def _late_buckets(rows: list[dict[str, Any]]) -> list[tuple[str, int, float]]:
    boundaries = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
    buckets: list[tuple[str, int, float]] = []
    for lower, upper in zip(boundaries, boundaries[1:], strict=False):
        matching = [
            row for row in rows
            if row["p_late"] is not None
            and (
                lower <= row["p_late"] < upper
                or row["p_late"] == 1.0 and upper == 1.0
            )
        ]
        observed_rate = (
            sum(bool(row["late"]) for row in matching) / len(matching)
            if matching
            else float("nan")
        )
        buckets.append((f"{lower:.1f}-{upper:.1f}", len(matching), observed_rate))
    return buckets


def _metrics(rows: list[dict[str, Any]]) -> dict[str, float | int]:
    late_keys = {row["case_key"] for row in rows if row["late"]}
    alerts = [row for row in rows if row["alert"]]
    true_alerts = [row for row in alerts if row["late"]]
    parent_weeks = {
        (row["bus_id"], row["stop_id"], row["date"].isocalendar()[:2])
        for row in rows
    }
    lead_times = [
        (row["actual"] - row["alert_ts"]).total_seconds() / 60
        for row in true_alerts
    ]
    return {
        "precision": len(true_alerts) / len(alerts) if alerts else 0.0,
        "recall": (
            len({row["case_key"] for row in true_alerts}) / len(late_keys)
            if late_keys
            else 0.0
        ),
        "alerts_per_parent_week": len(alerts) / len(parent_weeks) if parent_weeks else 0.0,
        "median_lead_min": float(np.median(lead_times)) if lead_times else float("nan"),
        "alert_count": len(alerts),
        "late_count": len(late_keys),
    }


def _record_for(
    row: dict[str, Any],
    p10: datetime | None,
    p50: datetime | None,
    p90: datetime | None,
    window_end: datetime,
    cfg: BugConfig,
    final_stop: bool,
) -> StatusRecord:
    child_status: ChildStatus = (
        "waiting" if row["mode"] == "morning_pickup" else "on_bus"
    )
    signals = ["final_stop"] if final_stop else []
    source: EtaSource = (
        "model"
        if p50 is not None and row["data_state"] == "fresh"
        else "baseline" if p50 is not None else "none"
    )
    return StatusRecord(
        bus_id=row["bus_id"],
        stop_id=row["target_stop_id"],
        mode=row["mode"],
        ts=row["prediction_time"],
        scheduled_arrival=row["scheduled_arrival"],
        current_delay_s=row["current_delay_s"],
        offline_s=int(row["stale_s"]),
        last_ping_ts=row["last_ping_ts"],
        location=None,
        data_state=row["data_state"],
        signals=signals,
        eta_p10=p10,
        eta_p50=p50,
        eta_p90=p90,
        eta_source=source,
        window_start=row["scheduled_arrival"] - timedelta(
            minutes=cfg.stage3.pickup_window_min
        ),
        window_end=window_end,
        p_late=None,
        child_status=child_status,
        action="none",
        next_update_ts=None,
        reason_code=None,
        reason_source="none",
        message=None,
    )


def _calibration_lines(title: str, rows: list[dict[str, Any]]) -> list[str]:
    lines = [
        f"### [simulated] {title} p_late calibration",
        "",
        "| Predicted p_late bucket | Cases | Observed late rate |",
        "|---|---:|---:|",
    ]
    for bucket, count, rate in _late_buckets(rows):
        formatted_rate = f"{rate:.3f}" if np.isfinite(rate) else "n/a"
        lines.append(f"| [simulated] {bucket} | {count} | {formatted_rate} |")
    return lines


def _policy_lines(title: str, rows: list[dict[str, Any]]) -> list[str]:
    metrics = _metrics(rows)
    lead = float(metrics["median_lead_min"])
    lead_text = f"{lead:.2f}" if np.isfinite(lead) else "n/a"
    return [
        f"| [simulated] {title} | {metrics['precision']:.3f} | "
        f"{metrics['recall']:.3f} | {metrics['alerts_per_parent_week']:.2f} | "
        f"{lead_text} | {metrics['alert_count']} |"
    ]


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
    report_path: str | Path = "eval/stage3_report.md",
) -> dict[str, dict[str, float | int]]:
    """Train/calibrate using train and validation only; report test decisions once."""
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
    validation_dates = sorted(validation_set)
    tuning_cut = max(1, len(validation_dates) // 2)
    tuning_days = set(validation_dates[:tuning_cut])
    calibration_days = set(validation_dates[tuning_cut:])
    train = [row for row in samples if row["date"] in train_set]
    validation_tuning = [row for row in samples if row["date"] in tuning_days]
    validation_calibration = [row for row in samples if row["date"] in calibration_days]
    test = sorted(
        [row for row in samples if row["date"] in test_set],
        key=lambda row: (
            row["prediction_time"],
            row["bus_id"],
            row["target_stop_id"],
        ),
    )
    train_fresh = [row for row in train if row["data_state"] == "fresh"]
    calibration_fresh = [
        row for row in validation_calibration if row["data_state"] == "fresh"
    ]
    test_fresh = [row for row in test if row["data_state"] == "fresh"]
    if not train_fresh or not calibration_fresh or not test:
        raise ValueError("Train, validation calibration, and test must be non-empty")

    _, parameters, validation_mae, _ = _fit_candidates(
        train, validation_tuning, cfg.stage2.features
    )
    train_features = build_features(train_fresh, cfg.stage2.features, train_fresh)
    train_targets = [
        (row["actual_arrival"] - row["scheduled_arrival"]).total_seconds()
        for row in train_fresh
    ]
    model = train_model(
        train_features, train_targets, (0.1, 0.5, 0.9), parameters
    )
    calibration_features = build_features(
        calibration_fresh, cfg.stage2.features, train_fresh
    )
    calibration_predictions = _model_rows(
        model, calibration_fresh, calibration_features
    )
    conformal_offset = _conformal_offset(
        calibration_predictions, cfg.stage2.conformal_coverage
    )
    test_features = build_features(test_fresh, cfg.stage2.features, train_fresh)
    calibrated_model_rows = _apply_conformal_offset(
        _model_rows(model, test_fresh, test_features), conformal_offset
    )
    model_by_identity = {
        (
            sample["bus_id"],
            sample["date"],
            sample["target_stop_id"],
            sample["prediction_time"],
        ): prediction
        for sample, prediction in zip(test_fresh, calibrated_model_rows, strict=True)
    }
    current_errors, _ = _error_buckets(train)
    histories = {
        "model": AlertHistory(),
        "schedule": AlertHistory(),
        "current": AlertHistory(),
    }
    results: dict[str, list[dict[str, Any]]] = {
        "model": [],
        "schedule": [],
        "current": [],
    }
    for row in test:
        identity = (
            row["bus_id"],
            row["date"],
            row["target_stop_id"],
            row["prediction_time"],
        )
        if row["data_state"] == "fresh" and cfg.stage2.use_model:
            model_prediction = model_by_identity[identity]
            model_p10, model_p50, model_p90 = (
                model_prediction["p10"],
                model_prediction["p50"],
                model_prediction["p90"],
            )
        else:
            baseline_prediction = predict_baseline(
                row["scheduled_arrival"],
                row["current_delay_s"],
                int(row["stops_remaining"]),
                current_errors,
                row["data_state"],
                int(row["stale_s"]),
                cfg.stage1.stale_after_s,
            )
            model_p10, model_p50, model_p90 = (
                baseline_prediction.p10,
                baseline_prediction.p50,
                baseline_prediction.p90,
            )
        window_end = row["scheduled_arrival"] + timedelta(
            minutes=cfg.stage3.pickup_window_min
        )
        final_stop = int(row["stops_remaining"]) == 1
        model_record = _record_for(
            row, model_p10, model_p50, model_p90, window_end, cfg, final_stop
        )
        if row["data_state"] == "fresh" and cfg.stage2.use_model:
            model_record.eta_source = "model"
        model_record = decide(model_record, histories["model"], cfg)
        late = row["actual_arrival"] > window_end
        common = {
            "case_key": identity[:3],
            "bus_id": row["bus_id"],
            "stop_id": row["target_stop_id"],
            "date": row["date"],
            "actual": row["actual_arrival"],
            "late": late,
            "incident": row["incident_run"],
        }
        results["model"].append(
            {
                **common,
                "alert": model_record.action in {"heads_up", "delay_alert"},
                "alert_ts": row["prediction_time"],
                "p_late": model_record.p_late,
            }
        )

        schedule_eta = row["scheduled_arrival"]
        current_prediction = predict_baseline(
            row["scheduled_arrival"],
            row["current_delay_s"],
            int(row["stops_remaining"]),
            current_errors,
            row["data_state"],
            int(row["stale_s"]),
            cfg.stage1.stale_after_s,
        )
        for policy, eta in (
            ("schedule", schedule_eta),
            ("current", current_prediction.p50),
        ):
            history = histories[policy]
            last_alert = history.get_last_alert_time(
                row["bus_id"], row["target_stop_id"]
            )
            cooled_down = (
                last_alert is not None
                and (row["prediction_time"] - last_alert).total_seconds()
                < cfg.stage3.cooldown_s
            )
            alert = eta is not None and eta > window_end and not cooled_down
            if alert:
                history.record_alert(
                    row["bus_id"],
                    row["target_stop_id"],
                    "delay_alert",
                    row["prediction_time"],
                )
            results[policy].append(
                {
                    **common,
                    "alert": alert,
                    "alert_ts": row["prediction_time"],
                    "p_late": None,
                }
            )

    report_lines = [
        "# Stage 3 Decision Evaluation",
        "",
        f"[simulated] Chronological day split by date: 60% train / 20% validation / "
        f"20% test; seed `{seed}`.",
        f"[simulated] Test dates: `{min(test_set)}` through `{max(test_set)}` "
        f"({len(test_set)} test days).",
        f"[simulated] Hyperparameters selected on {len(tuning_days)} validation days; "
        f"CQR calibration on separate {len(calibration_days)} validation days.",
        f"[simulated] Fixed config thresholds: p_late_alert="
        f"`{cfg.stage3.p_late_alert}`, p_late_heads_up=`{cfg.stage3.p_late_heads_up}`, "
        f"cooldown_s=`{cfg.stage3.cooldown_s}`, delay escalation="
        f"`{cfg.stage3.escalate_delay_min}` min, offline escalation="
        f"`{cfg.stage3.escalate_offline_s}` s. No thresholds were tuned on test.",
        f"[simulated] Validation model MAE on tuning split: **{validation_mae:.2f} min**; "
        f"calibrated ETA range adjustment: **{conformal_offset / 60:.2f} min**.",
        "",
        "Late means actual arrival strictly after the configured `window_end`.",
        "A parent alert is `heads_up` or `delay_alert`; dispatcher escalations and "
        "`status_unknown` are excluded from parent-alert precision/recall.",
        "Simulated parent-week denominator uses unique bus/stop/ISO-week combinations.",
        "",
        "| Predictor | Alert precision | Alert recall | Alerts per parent per week | "
        "Median lead time (min) | Alert count |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for policy, title in (
        ("model", "Stage 3 calibrated model"),
        ("schedule", "Naive schedule-only ETA > window"),
        ("current", "Naive current-delay baseline ETA > window"),
    ):
        report_lines.extend(_policy_lines(title, results[policy]))

    for incident_value, label in (
        (None, "Overall"),
        (True, "Runs with incident"),
        (False, "Runs without incident"),
    ):
        subsets = {
            name: [
                row for row in rows
                if incident_value is None or row["incident"] is incident_value
            ]
            for name, rows in results.items()
        }
        report_lines.extend(["", f"## [simulated] {label}", ""])
        report_lines.extend(
            [
                "| Predictor | Alert precision | Alert recall | "
                "Alerts per parent per week | Median lead time (min) | Alert count |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        report_lines.extend(_policy_lines("Stage 3 calibrated model", subsets["model"]))
        report_lines.extend(
            _policy_lines("Naive schedule-only ETA > window", subsets["schedule"])
        )
        report_lines.extend(
            _policy_lines(
                "Naive current-delay baseline ETA > window", subsets["current"]
            )
        )
        report_lines.extend(_calibration_lines(label, subsets["model"]))

    report_lines.extend(
        [
            "",
            "## [simulated] Limits",
            "",
            "[simulated] The simulator supplies no child boarding events, so the evaluator "
            "uses `waiting` for pickup and `on_bus` for drop-off; child-status-dependent "
            "branches are covered by unit tests.",
            "[simulated] The schedule-only naive rule compares scheduled p50 with a window "
            "ending after scheduled time; this policy may therefore produce no alerts.",
            "[simulated] Incident splits use incidents.parquet only for evaluation labels; "
            "incident status is never passed to Stage 3 or used as a model feature.",
            "",
        ]
    )
    path = Path(report_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(report_lines), encoding="utf-8")
    return {policy: _metrics(rows) for policy, rows in results.items()}


def main() -> None:
    """Run Stage 3 held-out evaluation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, default=Path("eval/stage3_report.md"))
    args = parser.parse_args()
    run(args.config, args.routes, args.seed, args.report)


if __name__ == "__main__":
    main()
