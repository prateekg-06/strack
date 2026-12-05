"""Test-only evaluation of Stage 3 decisions on simulated runs."""

from __future__ import annotations

import argparse
from dataclasses import replace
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

_ACTIONS = ("delay_alert", "heads_up")
_VALIDATION_THRESHOLDS = tuple(
    sorted({round(float(value), 2) for value in np.arange(0.1, 1.0, 0.05)})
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
        rate = (
            sum(bool(row["late"]) for row in matching) / len(matching)
            if matching
            else float("nan")
        )
        buckets.append((f"{lower:.1f}-{upper:.1f}", len(matching), rate))
    return buckets


def _parent_week_count(rows: list[dict[str, Any]]) -> int:
    return len(
        {
            (row["bus_id"], row["stop_id"], row["date"].isocalendar()[:2])
            for row in rows
        }
    )


def _metrics(
    rows: list[dict[str, Any]], actions: set[str] | None = None
) -> dict[str, float | int]:
    late_keys = {row["case_key"] for row in rows if row["late"]}
    selected = [
        row for row in rows
        if row["alert"] and (actions is None or row["action"] in actions)
    ]
    true_alerts = [row for row in selected if row["late"]]
    alerted_late = {row["case_key"] for row in true_alerts}
    lead_by_late_case: dict[Any, float] = {}
    for row in true_alerts:
        lead = (row["actual"] - row["alert_ts"]).total_seconds() / 60
        lead_by_late_case[row["case_key"]] = max(
            lead_by_late_case.get(row["case_key"], float("-inf")),
            lead,
        )
    parent_weeks = _parent_week_count(rows)
    return {
        "precision": len(true_alerts) / len(selected) if selected else 0.0,
        "recall": len(alerted_late) / len(late_keys) if late_keys else 0.0,
        "alerts_per_parent_week": (
            len(selected) / parent_weeks if parent_weeks else 0.0
        ),
        "median_lead_min": (
            float(np.median(list(lead_by_late_case.values())))
            if lead_by_late_case
            else float("nan")
        ),
        "late_alerted_5m_share": (
            sum(lead >= 5 for lead in lead_by_late_case.values()) / len(late_keys)
            if late_keys
            else 0.0
        ),
        "alert_count": len(selected),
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


def _evaluate_model_policy(
    rows: list[dict[str, Any]],
    predictions: dict[tuple[Any, ...], dict[str, Any]],
    cfg: BugConfig,
    alert_threshold: float,
) -> list[dict[str, Any]]:
    """Run fixed Stage 3 decisions with a validation-selected p_late threshold."""
    policy_cfg = replace(
        cfg,
        stage3=replace(cfg.stage3, p_late_alert=alert_threshold),
    )
    history = AlertHistory()
    outcomes: list[dict[str, Any]] = []
    ordered = sorted(
        rows,
        key=lambda row: (
            row["prediction_time"],
            row["bus_id"],
            row["target_stop_id"],
        ),
    )
    for row in ordered:
        key = (
            row["bus_id"],
            row["date"],
            row["target_stop_id"],
            row["prediction_time"],
        )
        prediction = predictions.get(key)
        if prediction is None:
            p10 = p50 = p90 = None
        else:
            p10, p50, p90 = prediction["p10"], prediction["p50"], prediction["p90"]
        window_end = row["scheduled_arrival"] + timedelta(
            minutes=cfg.stage3.pickup_window_min
        )
        record = _record_for(
            row,
            p10,
            p50,
            p90,
            window_end,
            policy_cfg,
            int(row["stops_remaining"]) == 1,
        )
        result = decide(record, history, policy_cfg)
        outcomes.append(
            {
                "case_key": key[:3],
                "bus_id": row["bus_id"],
                "stop_id": row["target_stop_id"],
                "date": row["date"],
                "remaining": int(row["stops_remaining"]),
                "actual": row["actual_arrival"],
                "late": row["actual_arrival"] > window_end,
                "incident": row["incident_run"],
                "alert": result.action in _ACTIONS,
                "action": result.action,
                "alert_ts": row["prediction_time"],
                "p_late": result.p_late,
            }
        )
    return outcomes


def _forecast_map(
    samples: list[dict[str, Any]],
    fresh_samples: list[dict[str, Any]],
    fresh_predictions: list[dict[str, Any]],
    current_errors: dict[int, list[int]],
    cfg: BugConfig,
    use_model: bool,
) -> dict[tuple[Any, ...], dict[str, datetime | None]]:
    """Make model forecasts for eligible fresh rows and baseline fallbacks otherwise."""
    model_predictions = {
        (
            sample["bus_id"],
            sample["date"],
            sample["target_stop_id"],
            sample["prediction_time"],
        ): prediction
        for sample, prediction in zip(fresh_samples, fresh_predictions, strict=True)
    }
    forecasts: dict[tuple[Any, ...], dict[str, datetime | None]] = {}
    for row in samples:
        key = (
            row["bus_id"],
            row["date"],
            row["target_stop_id"],
            row["prediction_time"],
        )
        if row["data_state"] == "fresh" and use_model:
            forecast = model_predictions[key]
        else:
            baseline = predict_baseline(
                row["scheduled_arrival"],
                row["current_delay_s"],
                int(row["stops_remaining"]),
                current_errors,
                row["data_state"],
                int(row["stale_s"]),
                cfg.stage1.stale_after_s,
            )
            forecast = {"p10": baseline.p10, "p50": baseline.p50, "p90": baseline.p90}
        forecasts[key] = forecast
    return forecasts


def _evaluate_naive_policy(
    rows: list[dict[str, Any]],
    cfg: BugConfig,
    current_errors: dict[int, list[int]],
    train_median_delay_s: float,
    policy: str,
) -> list[dict[str, Any]]:
    history = AlertHistory()
    outcomes: list[dict[str, Any]] = []
    ordered = sorted(
        rows,
        key=lambda row: (
            row["prediction_time"],
            row["bus_id"],
            row["target_stop_id"],
        ),
    )
    for row in ordered:
        window_end = row["scheduled_arrival"] + timedelta(
            minutes=cfg.stage3.pickup_window_min
        )
        if policy == "schedule_median":
            eta = row["scheduled_arrival"] + timedelta(seconds=train_median_delay_s)
        elif policy == "current_delay":
            eta = predict_baseline(
                row["scheduled_arrival"],
                row["current_delay_s"],
                int(row["stops_remaining"]),
                current_errors,
                row["data_state"],
                int(row["stale_s"]),
                cfg.stage1.stale_after_s,
            ).p50
        else:
            raise ValueError(f"Unknown naive policy: {policy}")
        previous = history.get_last_alert_time(row["bus_id"], row["target_stop_id"])
        cooldown = (
            previous is not None
            and (row["prediction_time"] - previous).total_seconds()
            < cfg.stage3.cooldown_s
        )
        alert = eta is not None and eta > window_end and not cooldown
        if alert:
            history.record_alert(
                row["bus_id"],
                row["target_stop_id"],
                "delay_alert",
                row["prediction_time"],
            )
        key = (
            row["bus_id"],
            row["date"],
            row["target_stop_id"],
        )
        outcomes.append(
            {
                "case_key": key,
                "bus_id": row["bus_id"],
                "stop_id": row["target_stop_id"],
                "date": row["date"],
                "remaining": int(row["stops_remaining"]),
                "actual": row["actual_arrival"],
                "late": row["actual_arrival"] > window_end,
                "incident": row["incident_run"],
                "alert": alert,
                "action": "delay_alert" if alert else "none",
                "alert_ts": row["prediction_time"],
                "p_late": None,
            }
        )
    return outcomes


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
        f"{lead_text} | {metrics['late_alerted_5m_share']:.3f} | "
        f"{metrics['alert_count']} |"
    ]


def _action_lines(rows: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| Parent alert action | Precision | Recall | Alerts per parent-week | Count |",
        "|---|---:|---:|---:|---:|",
    ]
    for title, action_set in (
        ("delay_alert", {"delay_alert"}),
        ("heads_up", {"heads_up"}),
        ("combined parent alerts", set(_ACTIONS)),
    ):
        metric = _metrics(rows, action_set)
        lines.append(
            f"| [simulated] {title} | {metric['precision']:.3f} | "
            f"{metric['recall']:.3f} | {metric['alerts_per_parent_week']:.2f} | "
            f"{metric['alert_count']} |"
        )
    return lines


def _lead_by_remaining_lines(
    rows: list[dict[str, Any]], title: str
) -> list[str]:
    lines = [
        f"### [simulated] {title}",
        "",
        "| Stops remaining | Median lead time (min) | True-late cases alerted >=5 min early |",
        "|---|---:|---:|",
    ]
    for bucket, minimum, maximum in (
        ("1", 1, 1),
        ("2-3", 2, 3),
        ("4+", 4, None),
    ):
        subset = [
            row for row in rows
            if int(row["remaining"]) >= minimum
            and (maximum is None or int(row["remaining"]) <= maximum)
        ]
        metric = _metrics(subset)
        lead = float(metric["median_lead_min"])
        lead_text = f"{lead:.2f}" if np.isfinite(lead) else "n/a"
        lines.append(
            f"| [simulated] {bucket} | {lead_text} | "
            f"{metric['late_alerted_5m_share']:.3f} |"
        )
    return lines


def _threshold_sweep_lines(
    sweep: list[tuple[float, dict[str, float | int]]],
    selected_threshold: float,
    target_frequency: float,
) -> list[str]:
    lines = [
        "## [simulated] Validation-only p_late threshold sweep",
        "",
        f"[simulated] Before TEST evaluation, select the threshold with validation "
        f"alerts-per-parent-week closest to the validation current-delay naive "
        f"frequency (**{target_frequency:.2f}**); ties prefer higher recall, then "
        "the higher threshold. Report TEST at both this threshold and the configured "
        "threshold; no TEST result affects selection.",
        "",
        "| p_late alert threshold | Precision | Recall | Alerts per parent-week |",
        "|---:|---:|---:|---:|",
    ]
    for threshold, metrics in sweep:
        selected = " **selected**" if threshold == selected_threshold else ""
        lines.append(
            f"| [simulated] {threshold:.2f}{selected} | "
            f"{metrics['precision']:.3f} | {metrics['recall']:.3f} | "
            f"{metrics['alerts_per_parent_week']:.2f} |"
        )
    return lines


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
    report_path: str | Path = "eval/stage3_report.md",
) -> dict[str, Any]:
    """Tune the optional threshold on validation; compare selected/configured on test."""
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
    test = [row for row in samples if row["date"] in test_set]
    train_fresh = [row for row in train if row["data_state"] == "fresh"]
    tuning_fresh = [
        row for row in validation_tuning if row["data_state"] == "fresh"
    ]
    calibration_fresh = [
        row for row in validation_calibration if row["data_state"] == "fresh"
    ]
    test_fresh = [row for row in test if row["data_state"] == "fresh"]
    if not train_fresh or not tuning_fresh or not calibration_fresh or not test:
        raise ValueError("Train, validation tuning/calibration, and test must be non-empty")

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
    current_errors, _ = _error_buckets(train)
    validation_fresh = tuning_fresh + calibration_fresh
    validation_features = build_features(
        validation_fresh, cfg.stage2.features, train_fresh
    )
    validation_model_predictions = _apply_conformal_offset(
        _model_rows(model, validation_fresh, validation_features),
        conformal_offset,
    )
    validation_prediction_map = _forecast_map(
        validation_tuning + validation_calibration,
        validation_fresh,
        validation_model_predictions,
        current_errors,
        cfg,
        cfg.stage2.use_model,
    )
    validation_current = _evaluate_naive_policy(
        validation_tuning + validation_calibration,
        cfg,
        current_errors,
        float(np.median(train_targets)),
        "current_delay",
    )
    validation_outcomes_by_threshold = {
        threshold: _evaluate_model_policy(
            validation_tuning + validation_calibration,
            validation_prediction_map,
            cfg,
            threshold,
        )
        for threshold in sorted(
            set(_VALIDATION_THRESHOLDS) | {cfg.stage3.p_late_alert}
        )
    }
    validation_sweep = [
        (threshold, _metrics(outcomes))
        for threshold, outcomes in validation_outcomes_by_threshold.items()
    ]
    target_frequency = float(_metrics(validation_current)["alerts_per_parent_week"])
    selected_threshold = min(
        validation_sweep,
        key=lambda pair: (
            abs(float(pair[1]["alerts_per_parent_week"]) - target_frequency),
            -float(pair[1]["recall"]),
            abs(pair[0] - cfg.stage3.p_late_alert),
            -pair[0],
        ),
    )[0]
    selected_validation_frequency = float(
        _metrics(validation_outcomes_by_threshold[selected_threshold])[
            "alerts_per_parent_week"
        ]
    )

    test_features = build_features(test_fresh, cfg.stage2.features, train_fresh)
    test_predictions = _apply_conformal_offset(
        _model_rows(model, test_fresh, test_features),
        conformal_offset,
    )
    test_prediction_map = _forecast_map(
        test,
        test_fresh,
        test_predictions,
        current_errors,
        cfg,
        cfg.stage2.use_model,
    )
    model_configured = _evaluate_model_policy(
        test, test_prediction_map, cfg, cfg.stage3.p_late_alert
    )
    model_validation_selected = _evaluate_model_policy(
        test, test_prediction_map, cfg, selected_threshold
    )
    schedule_naive = _evaluate_naive_policy(
        test,
        cfg,
        current_errors,
        float(np.median(train_targets)),
        "schedule_median",
    )
    current_naive = _evaluate_naive_policy(
        test,
        cfg,
        current_errors,
        float(np.median(train_targets)),
        "current_delay",
    )
    test_results = {
        "model_configured": model_configured,
        "model_validation_selected": model_validation_selected,
        "schedule_median": schedule_naive,
        "current_delay": current_naive,
    }
    validation_results = {
        "model": validation_outcomes_by_threshold[selected_threshold],
        "current_delay": validation_current,
    }

    lines = [
        "# Stage 3 Decision Evaluation",
        "",
        f"[simulated] Day split: 60% train / 20% validation / 20% test; seed `{seed}`.",
        f"[simulated] TEST dates: `{min(test_set)}` through `{max(test_set)}`.",
        f"[simulated] Validation split is divided into {len(tuning_days)} tuning "
        f"days and {len(calibration_days)} conformal calibration days.",
        f"[simulated] Model MAE on tuning validation: **{validation_mae:.2f} min**; "
        f"calibrated range expansion from calibration days: **{conformal_offset / 60:.2f} min**.",
        "",
        "Late means actual arrival strictly after the configured `window_end`. A parent "
        "alert is `delay_alert` or `heads_up`; `status_unknown` and dispatcher escalation "
        "are not parent alerts.",
        "Parent-week frequency divides alert count by unique bus/stop/ISO-week combinations.",
        "",
        "## [simulated] Threshold choice rule (defined before TEST)",
        "",
        f"Choose from the fixed threshold sweep using VALIDATION days only: the threshold "
        f"whose alerts per parent-week is closest to the current-delay naive validation "
        f"rate (**{target_frequency:.2f}**). Ties prefer higher recall, then the threshold "
        "closest to the configured value, then the higher threshold. Evaluate TEST at "
        "this selected threshold and the unchanged configured "
        f"threshold (`{cfg.stage3.p_late_alert}`). Do not alter config thresholds or use "
        "TEST for threshold selection. The validation-selected value is reported only "
        "for evaluation and is not written into config.",
        f"[simulated] Closest validation rate achieved: "
        f"**{selected_validation_frequency:.2f} alerts/parent-week**, "
        f"{abs(selected_validation_frequency - target_frequency):.2f} from the naive "
        "current-delay target; the fixed `p_late_heads_up` rule keeps combined alerts "
        "above that target across the sweep.",
        "",
        "| Predictor threshold | Precision | Recall | Alerts per parent-week |",
        "|---|---:|---:|---:|",
    ]
    for threshold, metrics in validation_sweep:
        suffix = " (validation-selected)" if threshold == selected_threshold else ""
        lines.append(
            f"| [simulated] p_late >= {threshold:.2f}{suffix} | "
            f"{metrics['precision']:.3f} | {metrics['recall']:.3f} | "
            f"{metrics['alerts_per_parent_week']:.2f} |"
        )

    lines.extend(
        [
            "",
            "## [simulated] Overall TEST comparison",
            "",
            "| Predictor | Precision | Recall | Alerts per parent-week | "
            "Median lead (min) | >=5 min early share | Alert count |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for key, title in (
        ("model_configured", f"Model, configured p_late >= {cfg.stage3.p_late_alert:.2f}"),
        (
            "model_validation_selected",
            f"Model, validation-selected p_late >= {selected_threshold:.2f}",
        ),
        ("schedule_median", "Naive schedule + train-median delay"),
        ("current_delay", "Naive current-delay baseline"),
    ):
        lines.extend(_policy_lines(title, test_results[key]))

    lines.extend(["", "## [simulated] Action-specific TEST metrics", ""])
    lines.extend(
        [
            "| Model threshold / action | Precision | Recall | Alerts per parent-week | Count |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for label, results in (
        (f"Configured {cfg.stage3.p_late_alert:.2f}", model_configured),
        (f"Validation-selected {selected_threshold:.2f}", model_validation_selected),
    ):
        for action_label, action_set in (
            ("delay_alert", {"delay_alert"}),
            ("heads_up", {"heads_up"}),
            ("combined parent alerts", set(_ACTIONS)),
        ):
            metrics = _metrics(results, action_set)
            lines.append(
                f"| [simulated] {label}: {action_label} | {metrics['precision']:.3f} | "
                f"{metrics['recall']:.3f} | {metrics['alerts_per_parent_week']:.2f} | "
                f"{metrics['alert_count']} |"
            )

    lines.extend(["", "## [simulated] Lead time by stops remaining", ""])
    for key, title in (
        ("model_configured", "Model at configured threshold"),
        ("model_validation_selected", "Model at validation-selected threshold"),
        ("current_delay", "Naive current-delay baseline"),
    ):
        lines.extend(_lead_by_remaining_lines(test_results[key], title))
        lines.append("")

    for incident, title in ((True, "Runs with incident"), (False, "Runs without incident")):
        lines.extend(
            [
                f"## [simulated] {title}",
                "",
                "| Predictor | Precision | Recall | Alerts per parent-week | "
                "Median lead (min) | >=5 min early share | Alert count |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for key, policy_title in (
            ("model_configured", f"Model configured {cfg.stage3.p_late_alert:.2f}"),
            ("model_validation_selected", f"Model validation-selected {selected_threshold:.2f}"),
            ("schedule_median", "Schedule + train-median delay"),
            ("current_delay", "Current-delay baseline"),
        ):
            subset = [
                row for row in test_results[key] if row["incident"] is incident
            ]
            lines.extend(_policy_lines(policy_title, subset))
        for key, policy_title in (
            ("model_configured", "Model configured threshold"),
            ("model_validation_selected", "Model validation-selected threshold"),
        ):
            subset = [
                row for row in test_results[key] if row["incident"] is incident
            ]
            lines.extend(_calibration_lines(f"{title}, {policy_title}", subset))

    lines.extend(
        [
            "## [simulated] TEST p_late calibration (configured model threshold)",
            "",
            "| Predicted p_late bucket | Cases | Observed late rate |",
            "|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| [simulated] {bucket} | {count} | "
        f"{rate:.3f} |" if np.isfinite(rate) else
        f"| [simulated] {bucket} | {count} | n/a |"
        for bucket, count, rate in _late_buckets(model_configured)
    )
    lines.extend(
        [
            "",
            "## [simulated] Limits",
            "",
            "The simulator supplies no child boarding events, so the evaluator uses "
            "`waiting` for pickup and `on_bus` for drop-off; child-status-dependent "
            "branches are covered by decision tests.",
            "The schedule naive reference is scheduled arrival plus the training-only "
            "median actual-minus-scheduled delay. Incident labels are evaluation-only "
            "from incidents.parquet and never passed as Stage 3 input.",
            "",
        ]
    )
    summary = "\n".join(lines).rstrip()
    report = Path(report_path)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(summary + "\n", encoding="utf-8")
    print(summary)

    return {
        **test_results,
        "validation_threshold_sweep": validation_sweep,
        "selected_threshold": selected_threshold,
        "validation": validation_results,
    }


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
