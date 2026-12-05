"""Test-only evaluation of Stage 3 decisions on simulated runs."""

from __future__ import annotations

import argparse
from collections import Counter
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
from bug.stage3_decide import decide, escalation_reasons
from eval.eval_stage2_model import (
    _apply_conformal_offset,
    _conformal_offset,
    _error_buckets,
    _fit_candidates,
    _model_rows,
    _sample_rows,
)

_ACTIONS = ("delay_alert", "heads_up")
_VALIDATION_ALERT_THRESHOLDS = tuple(
    round(float(value), 2) for value in np.arange(0.4, 0.901, 0.05)
)
_VALIDATION_HEADS_UP_THRESHOLDS = tuple(
    round(float(value), 2) for value in np.arange(0.2, 0.601, 0.05)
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
    rows: list[dict[str, Any]],
    actions: set[str] | None = None,
    *,
    include_escalations: bool = False,
) -> dict[str, float | int]:
    late_keys = {row["case_key"] for row in rows if row["late"]}
    notified_actions = set(_ACTIONS)
    if include_escalations:
        notified_actions.add("escalate")
    selected_actions = notified_actions
    if actions is not None:
        selected_actions = set(actions)
        if include_escalations:
            selected_actions.add("escalate")
        selected_actions &= notified_actions
    selected = [
        row for row in rows
        if row["action"] in selected_actions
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


def _incident_recall_splits(
    rows: list[dict[str, Any]],
    actions: set[str] | None = None,
    *,
    include_escalations: bool = False,
) -> tuple[float, float]:
    """Return incident-run recall before and after the recorded incident start."""
    incident_rows = [row for row in rows if row["incident"]]
    before = [
        row for row in incident_rows
        if row["incident_start_ts"] is not None
        and row["prediction_time"] < row["incident_start_ts"]
    ]
    after = [
        row for row in incident_rows
        if row["incident_start_ts"] is not None
        and row["prediction_time"] >= row["incident_start_ts"]
    ]
    return (
        float(
            _metrics(before, actions, include_escalations=include_escalations)[
                "recall"
            ]
        ),
        float(
            _metrics(after, actions, include_escalations=include_escalations)[
                "recall"
            ]
        ),
    )


_ACTION_COUNT_ORDER = ("none", "heads_up", "delay_alert", "status_unknown", "escalate")


def _late_action_groups(
    rows: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    late_rows = [row for row in rows if row["late"]]
    return {
        "Incident before start": [
            row for row in late_rows
            if row["incident"]
            and row["incident_start_ts"] is not None
            and row["prediction_time"] < row["incident_start_ts"]
        ],
        "Incident after start": [
            row for row in late_rows
            if row["incident"]
            and row["incident_start_ts"] is not None
            and row["prediction_time"] >= row["incident_start_ts"]
        ],
        "No incident": [row for row in late_rows if not row["incident"]],
    }


def _action_count_table(
    model_off: list[dict[str, Any]],
    model_on: list[dict[str, Any]],
) -> list[str]:
    lines = [
        "## [simulated] TEST action counts on late prediction points",
        "",
        "Counts are `decide()` actions, not parent-alert counts. Reported for both "
        "configured-threshold model policies so escalation precedence is visible.",
        "",
        "| Run group | Visible-delay rule | Late points | none | heads_up | "
        "delay_alert | status_unknown | escalate |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group, model_off_rows, model_on_rows in (
        (
            name,
            _late_action_groups(model_off).get(name, []),
            _late_action_groups(model_on).get(name, []),
        )
        for name in (
            "Incident before start",
            "Incident after start",
            "No incident",
        )
    ):
        for label, rows in (("off", model_off_rows), ("on", model_on_rows)):
            counts = Counter(row["action"] for row in rows)
            lines.append(
                f"| [simulated] {group} | {label} | {len(rows)} | "
                + " | ".join(str(counts[action]) for action in _ACTION_COUNT_ORDER)
                + " |"
            )
    return lines


def _escalation_rule_table(
    outcomes: list[dict[str, Any]],
) -> list[str]:
    rule_names = (
        ("offline", "Offline silence"),
        ("delay", "Delay beyond configured limit"),
        ("safety_reason", "Safety reason"),
        ("unknown_at_final_stop", "Unknown child status at final stop"),
    )
    escalations = [row for row in outcomes if row["action"] == "escalate"]
    lines = [
        "## [simulated] TEST escalation-rule attribution",
        "",
        "A record can trigger multiple fixed rules; per-rule counts may therefore "
        "overlap. Counts below are records on which `decide()` returned `escalate`.",
        "",
        "| Fixed rule | Escalate actions attributed |",
        "|---|---:|",
        f"| [simulated] Any rule | {len(escalations)} |",
    ]
    for rule, title in rule_names:
        count = sum(rule in row["escalation_rules"] for row in escalations)
        lines.append(f"| [simulated] {title} | {count} |")
    return lines


def _visible_delay_hypothesis_lines(
    outcomes: list[dict[str, Any]],
    cfg: BugConfig,
) -> list[str]:
    late_post_incident = [
        row for row in _late_action_groups(outcomes)["Incident after start"]
    ]
    delay_escalations = [
        row
        for row in late_post_incident
        if row["action"] == "escalate" and "delay" in row["escalation_rules"]
    ]
    visible_escalations = [
        row for row in delay_escalations if row["visible_delay_condition"]
    ]
    visible_low_probability = [
        row
        for row in visible_escalations
        if row["visible_delay_condition"]
        and not (
            row["child_status"] == "boarded"
            and row["mode"] == "morning_pickup"
        )
        and (row["p_late"] is None or row["p_late"] < cfg.stage3.p_late_alert)
    ]
    hidden_visible = [
        row
        for row in visible_low_probability
        if row["action"] == "escalate"
    ]
    probability_branch_would_alert = sum(
        row["p_late"] is not None
        and row["p_late"] >= cfg.stage3.p_late_alert
        and not (
            row["mode"] == "morning_pickup"
            and row["child_status"] == "boarded"
        )
        for row in delay_escalations
    )
    parent_alert_recall = float(_metrics(late_post_incident)["recall"])
    parent_notified_recall = float(
        _metrics(late_post_incident, include_escalations=True)["recall"]
    )
    lines = [
        "",
        "## [simulated] Escalation artifact diagnosis",
        "",
        f"[simulated] Late incident points after start: {len(late_post_incident)}; "
        f"delay-rule escalations: {len(delay_escalations)}; of those, "
        f"{len(visible_escalations)} had a current-delay baseline already beyond "
        f"window_end and {probability_branch_would_alert} also met the configured "
        f"p_late alert threshold. Visible-delay-only cases pre-empted by escalation "
        f"(visible baseline late, but p_late below threshold): {len(hidden_visible)}.",
        f"[simulated] Parent-alert recall on those points: {parent_alert_recall:.3f}; "
        f"parent-notified recall including escalations: {parent_notified_recall:.3f}.",
    ]
    if delay_escalations:
        lines.append(
            "[simulated] The escalation/accounting hypothesis is supported: "
            "`decide()` returns `escalate` before alert rules, and the parent-alert "
            "metric excluded those actions."
        )
    else:
        lines.append(
            "[simulated] The escalation/accounting hypothesis is not supported for "
            "late incident points after start: none escalated because of the delay rule."
        )
    if hidden_visible:
        lines.append(
            "[simulated] The visible-delay rule also had unique cases pre-empted by "
            "the escalation branch."
        )
    else:
        lines.append(
            "[simulated] There were no visible-delay-only cases pre-empted here; "
            "where delay escalations had a visible-late baseline, the probability "
            "branch also met its alert threshold. Thus the recall gap is caused by "
            "excluding escalation from parent-alert accounting, not by a missing "
            "visible-delay-only action in this TEST slice."
        )
    return lines


def _two_threshold_sweep_lines(
    sweep: list[tuple[float, float, dict[str, Any], dict[str, Any]]],
    selected_pair: tuple[float, float],
    selected_by_rule: bool,
) -> list[str]:
    lines = [
        "## [simulated] Validation-only two-threshold sweep",
        "",
        "[simulated] The visible-delay rule is enabled for every validation candidate. "
        "Before computing TEST metrics, choose the pair with the highest combined "
        "parent-alert recall among pairs with precision >= 0.80 and alerts/parent-week "
        "<= 3.0. Ties prefer higher precision, then fewer alerts/parent-week, then the "
        "higher alert threshold and higher heads-up threshold. If no pair qualifies, "
        "retain both configured values. TEST does not affect selection.",
        "",
        "| p_late_alert | p_late_heads_up | Combined precision | Combined recall | "
        "Combined alerts / parent-week | delay_alert precision | delay_alert recall | "
        "delay_alerts / parent-week |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for alert, heads_up, combined, delay_only in sweep:
        selected = (
            " **selected**"
            if selected_by_rule and (alert, heads_up) == selected_pair
            else ""
        )
        lines.append(
            f"| [simulated] {alert:.2f}{selected} | {heads_up:.2f} | "
            f"{combined['precision']:.3f} | {combined['recall']:.3f} | "
            f"{combined['alerts_per_parent_week']:.2f} | "
            f"{delay_only['precision']:.3f} | {delay_only['recall']:.3f} | "
            f"{delay_only['alerts_per_parent_week']:.2f} |"
        )
    return lines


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
    heads_up_threshold: float | None = None,
    visible_delay_rule: bool = True,
) -> list[dict[str, Any]]:
    """Run Stage 3 decisions for the specified thresholds and visible-delay policy."""
    policy_cfg = replace(
        cfg,
        stage3=replace(
            cfg.stage3,
            p_late_alert=alert_threshold,
            p_late_heads_up=(
                cfg.stage3.p_late_heads_up
                if heads_up_threshold is None
                else heads_up_threshold
            ),
        ),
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
        result = decide(
            record,
            history,
            policy_cfg,
            visible_delay_rule=visible_delay_rule,
        )
        triggered_escalations = escalation_reasons(record, policy_cfg)
        outcomes.append(
            {
                "case_key": key[:3],
                "bus_id": row["bus_id"],
                "stop_id": row["target_stop_id"],
                "date": row["date"],
                "prediction_time": row["prediction_time"],
                "mode": row["mode"],
                "remaining": int(row["stops_remaining"]),
                "actual": row["actual_arrival"],
                "late": row["actual_arrival"] > window_end,
                "incident": row["incident_run"],
                "incident_start_ts": row["incident_start_ts"],
                "alert": result.action in _ACTIONS,
                "action": result.action,
                "escalation_rules": triggered_escalations,
                "visible_delay_condition": (
                    row["data_state"] == "fresh"
                    and row["current_delay_s"] is not None
                    and row["scheduled_arrival"]
                    + timedelta(seconds=row["current_delay_s"])
                    > window_end
                ),
                "child_status": record.child_status,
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
        eta = predict_baseline(
            row["scheduled_arrival"],
            row["current_delay_s"],
            int(row["stops_remaining"]),
            current_errors,
            row["data_state"],
            int(row["stale_s"]),
            cfg.stage1.stale_after_s,
        ).p50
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
                "prediction_time": row["prediction_time"],
                "remaining": int(row["stops_remaining"]),
                "actual": row["actual_arrival"],
                "late": row["actual_arrival"] > window_end,
                "incident": row["incident_run"],
                "incident_start_ts": row["incident_start_ts"],
                "alert": alert,
                "action": "delay_alert" if alert else "none",
                "alert_ts": row["prediction_time"],
                "p_late": None,
            }
        )
    return outcomes


def run(
    config_path: str | Path = "config/bug_config.yaml",
    routes: int = 3,
    seed: int = 42,
    report_path: str | Path = "eval/stage3_report.md",
    validation_only: bool = False,
) -> dict[str, Any]:
    """Select thresholds on validation, then optionally evaluate once on TEST."""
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
        train,
        validation_tuning,
        cfg.stage2.features,
        residual=cfg.stage2.use_residual,
    )
    train_features = build_features(train_fresh, cfg.stage2.features, train_fresh)
    train_targets = [
        (
            row["actual_arrival"]
            - (
                row["scheduled_arrival"]
                + timedelta(seconds=int(row["current_delay_s"] or 0))
            )
            if cfg.stage2.use_residual
            else row["actual_arrival"] - row["scheduled_arrival"]
        ).total_seconds()
        for row in train_fresh
    ]
    model = train_model(
        train_features, train_targets, (0.1, 0.5, 0.9), parameters
    )
    calibration_features = build_features(
        calibration_fresh, cfg.stage2.features, train_fresh
    )
    calibration_predictions = _model_rows(
        model, calibration_fresh, calibration_features,
        residual=cfg.stage2.use_residual,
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
        _model_rows(
            model,
            validation_fresh,
            validation_features,
            residual=cfg.stage2.use_residual,
        ),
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
    validation_rows = validation_tuning + validation_calibration
    validation_outcomes_by_pair = {
        (alert, heads_up): _evaluate_model_policy(
            validation_rows,
            validation_prediction_map,
            cfg,
            alert,
            heads_up,
            visible_delay_rule=True,
        )
        for alert in _VALIDATION_ALERT_THRESHOLDS
        for heads_up in _VALIDATION_HEADS_UP_THRESHOLDS
        if heads_up < alert
    }
    validation_sweep = [
        (
            alert,
            heads_up,
            _metrics(outcomes),
            _metrics(outcomes, {"delay_alert"}),
        )
        for (alert, heads_up), outcomes in validation_outcomes_by_pair.items()
    ]
    qualifying_pairs = [
        (alert, heads_up, combined)
        for alert, heads_up, combined, _ in validation_sweep
        if float(combined["precision"]) >= 0.80
        and float(combined["alerts_per_parent_week"]) <= 3.0
    ]
    selected_by_rule = bool(qualifying_pairs)
    if qualifying_pairs:
        selected_alert, selected_heads_up, _ = min(
            qualifying_pairs,
            key=lambda candidate: (
                -float(candidate[2]["recall"]),
                -float(candidate[2]["precision"]),
                float(candidate[2]["alerts_per_parent_week"]),
                -candidate[0],
                -candidate[1],
            ),
        )
    else:
        selected_alert = cfg.stage3.p_late_alert
        selected_heads_up = cfg.stage3.p_late_heads_up
    selected_pair = (selected_alert, selected_heads_up)
    if selected_pair not in validation_outcomes_by_pair:
        validation_outcomes_by_pair[selected_pair] = _evaluate_model_policy(
            validation_rows,
            validation_prediction_map,
            cfg,
            selected_alert,
            selected_heads_up,
            visible_delay_rule=True,
        )
    selected_validation_metrics = _metrics(
        validation_outcomes_by_pair[selected_pair]
    )

    if validation_only:
        validation_lines = [
            "# Stage 3 Validation-Only Threshold Selection",
            "",
            f"[simulated] Validation tuning days: {len(tuning_days)}; "
            f"calibration days: {len(calibration_days)}.",
            "[simulated] Decision rule: choose the pair with highest validation recall "
            "among pairs with precision >= 0.80 and alerts/parent-week <= 3.0; ties "
            "prefer precision, lower alert frequency, then higher thresholds. If none "
            "qualifies, keep configured values.",
            (
                f"[simulated] Selected validation pair: p_late_alert={selected_alert:.2f}, "
                f"p_late_heads_up={selected_heads_up:.2f}; validation precision="
                f"{selected_validation_metrics['precision']:.3f}, recall="
                f"{selected_validation_metrics['recall']:.3f}, alerts/parent-week="
                f"{selected_validation_metrics['alerts_per_parent_week']:.2f}."
                if selected_by_rule
                else "[simulated] No pair qualifies; keeping configured thresholds."
            ),
        ]
        validation_lines.extend(
            _two_threshold_sweep_lines(
                validation_sweep, selected_pair, selected_by_rule
            )
        )
        print("\n".join(validation_lines))
        return {
            "selected_pair": selected_pair,
            "selected_by_rule": selected_by_rule,
            "validation_sweep": validation_sweep,
            "validation_metrics": selected_validation_metrics,
        }

    test_features = build_features(test_fresh, cfg.stage2.features, train_fresh)
    test_predictions = _apply_conformal_offset(
        _model_rows(
            model,
            test_fresh,
            test_features,
            residual=cfg.stage2.use_residual,
        ),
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
    model_configured_without_visible = _evaluate_model_policy(
        test,
        test_prediction_map,
        cfg,
        cfg.stage3.p_late_alert,
        cfg.stage3.p_late_heads_up,
        visible_delay_rule=False,
    )
    model_configured_with_visible = _evaluate_model_policy(
        test,
        test_prediction_map,
        cfg,
        cfg.stage3.p_late_alert,
        cfg.stage3.p_late_heads_up,
        visible_delay_rule=True,
    )
    model_validation_selected = _evaluate_model_policy(
        test,
        test_prediction_map,
        cfg,
        selected_alert,
        selected_heads_up,
        visible_delay_rule=True,
    )
    current_naive = _evaluate_naive_policy(
        test,
        cfg,
        current_errors,
    )
    test_results = {
        "model_configured_without_visible": model_configured_without_visible,
        "model_configured_with_visible": model_configured_with_visible,
        "model_validation_selected": model_validation_selected,
        "current_delay": current_naive,
    }
    incident_range_rows = [
        row for row in test_predictions if row["incident_run"]
    ]
    incident_range_coverage = (
        sum(row["p10"] <= row["actual"] <= row["p90"] for row in incident_range_rows)
        / len(incident_range_rows)
        if incident_range_rows
        else float("nan")
    )

    lines = [
        "# Stage 3 Decision Evaluation",
        "",
        f"[simulated] Day split: 60% train / 20% validation / 20% test; seed `{seed}`.",
        f"[simulated] TEST dates: `{min(test_set)}` through `{max(test_set)}`.",
        f"[simulated] Validation split is divided into {len(tuning_days)} tuning "
        f"days and {len(calibration_days)} conformal calibration days.",
        f"[simulated] Stage 2 model uses residual target: `{cfg.stage2.use_residual}`.",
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
        "Sweep p_late_alert from 0.40 to 0.90 and p_late_heads_up from 0.20 to 0.60 "
        "(in 0.05 increments, always requiring heads-up < alert), with the visible-delay "
        "rule enabled. Select the pair with highest validation recall subject to "
        "precision >= 0.80 and alerts/parent-week <= 3.0. Ties prefer higher precision, "
        "then fewer alerts, then higher thresholds. If none qualifies, keep configured "
        "values. This rule is applied before the single TEST evaluation; TEST does not "
        "influence selection.",
        (
            f"[simulated] Validation selected p_late_alert={selected_alert:.2f}, "
            f"p_late_heads_up={selected_heads_up:.2f}; validation precision="
            f"{selected_validation_metrics['precision']:.3f}, recall="
            f"{selected_validation_metrics['recall']:.3f}, alerts/parent-week="
            f"{selected_validation_metrics['alerts_per_parent_week']:.2f}."
            if selected_by_rule
            else "[simulated] No validation pair qualified; configured values were retained."
        ),
    ]
    lines.extend(
        _two_threshold_sweep_lines(validation_sweep, selected_pair, selected_by_rule)
    )

    test_policies: list[tuple[str, list[dict[str, Any]], set[str] | None]] = [
        (
            "Configured thresholds, visible-delay rule off",
            model_configured_without_visible,
            None,
        ),
        (
            "Configured thresholds, visible-delay rule on",
            model_configured_with_visible,
            None,
        ),
        (
            (
                f"Validation-selected ({selected_alert:.2f}, {selected_heads_up:.2f}), "
                "visible rule on"
                if selected_by_rule
                else f"Configured fallback ({selected_alert:.2f}, {selected_heads_up:.2f}), "
                "visible rule on"
            ),
            model_validation_selected,
            None,
        ),
        (
            (
                f"Delay_alert-only, validation-selected ({selected_alert:.2f}, "
                f"{selected_heads_up:.2f}), visible rule on"
                if selected_by_rule
                else f"Delay_alert-only, configured fallback ({selected_alert:.2f}, "
                f"{selected_heads_up:.2f}), visible rule on"
            ),
            model_validation_selected,
            {"delay_alert"},
        ),
        ("Naive current-delay rule", current_naive, None),
    ]
    lines.extend(
        [
            "",
            "## [simulated] One-time TEST results",
            "",
            "The headline table uses **parent alert** = `heads_up` or `delay_alert`; "
            "`escalate` is excluded. The following parent-notified table includes "
            "`escalate` because it is assumed to notify the parent that a dispatcher "
            "has been alerted.",
            "",
            "| Policy | Parent-alert precision | Parent-alert recall | Alerts / "
            "parent-week | Median lead (min) | Incident recall before start | "
            "Incident recall after start |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for title, outcomes, actions in test_policies:
        metrics = _metrics(outcomes, actions)
        lead = float(metrics["median_lead_min"])
        lead_text = f"{lead:.2f}" if np.isfinite(lead) else "n/a"
        before_recall, after_recall = _incident_recall_splits(outcomes, actions)
        lines.append(
            f"| [simulated] {title} | {metrics['precision']:.3f} | "
            f"{metrics['recall']:.3f} | {metrics['alerts_per_parent_week']:.2f} | "
            f"{lead_text} | {before_recall:.3f} | {after_recall:.3f} |"
        )
    lines.extend(
        [
            "",
            "### [simulated] Parent-notified metric",
            "",
            "| Policy | Precision | Recall | Notifications / parent-week | "
            "Median lead (min) | Incident recall before start | "
            "Incident recall after start |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for title, outcomes, actions in test_policies:
        metrics = _metrics(outcomes, actions, include_escalations=True)
        lead = float(metrics["median_lead_min"])
        lead_text = f"{lead:.2f}" if np.isfinite(lead) else "n/a"
        before_recall, after_recall = _incident_recall_splits(
            outcomes, actions, include_escalations=True
        )
        lines.append(
            f"| [simulated] {title} | {metrics['precision']:.3f} | "
            f"{metrics['recall']:.3f} | {metrics['alerts_per_parent_week']:.2f} | "
            f"{lead_text} | {before_recall:.3f} | {after_recall:.3f} |"
        )
    delay_only_before_fix = _metrics(
        model_validation_selected, {"delay_alert"}
    )
    delay_only_after_fix = _metrics(
        model_validation_selected,
        {"delay_alert"},
        include_escalations=True,
    )
    before_fix_incident_recall = _incident_recall_splits(
        model_validation_selected, {"delay_alert"}
    )
    after_fix_incident_recall = _incident_recall_splits(
        model_validation_selected,
        {"delay_alert"},
        include_escalations=True,
    )
    lines.extend(
        [
            "",
            "### [simulated] Delay_alert-only reporting correction",
            "",
            "Delay_alert-only suppresses `heads_up`; it does not suppress escalation. "
            "Before the fix, the action filter also excluded `escalate` from the "
            "parent-notified metric. Corrected parent-notified values retain both "
            "`delay_alert` and `escalate`.",
            "",
            "| Metric | Before fix (delay_alert only) | After fix (delay_alert + escalate) |",
            "|---|---:|---:|",
            f"| Precision | {delay_only_before_fix['precision']:.3f} | "
            f"{delay_only_after_fix['precision']:.3f} |",
            f"| Recall | {delay_only_before_fix['recall']:.3f} | "
            f"{delay_only_after_fix['recall']:.3f} |",
            f"| Alerts / parent-week | "
            f"{delay_only_before_fix['alerts_per_parent_week']:.2f} | "
            f"{delay_only_after_fix['alerts_per_parent_week']:.2f} |",
            f"| Median lead (min) | {delay_only_before_fix['median_lead_min']:.2f} | "
            f"{delay_only_after_fix['median_lead_min']:.2f} |",
            f"| Incident recall before start | "
            f"{before_fix_incident_recall[0]:.3f} | {after_fix_incident_recall[0]:.3f} |",
            f"| Incident recall after start | "
            f"{before_fix_incident_recall[1]:.3f} | {after_fix_incident_recall[1]:.3f} |",
        ]
    )
    lines.extend(
        _action_count_table(
            model_configured_without_visible,
            model_configured_with_visible,
        )
    )
    lines.extend(_escalation_rule_table(model_configured_with_visible))
    lines.extend(
        _visible_delay_hypothesis_lines(model_configured_with_visible, cfg)
    )
    lines.extend(
        [
            "",
            "Incident recalls split individual prediction points by prediction_time "
            "relative to that run's earliest incident start_ts; incident labels are "
            "evaluation-only and never model or Stage 3 inputs.",
            "",
            "## [simulated] TEST p_late calibration (validation-selected pair)",
            "",
            "| Predicted p_late bucket | Cases | Observed late rate |",
            "|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| [simulated] {bucket} | {count} | "
        f"{rate:.3f} |" if np.isfinite(rate) else
        f"| [simulated] {bucket} | {count} | n/a |"
        for bucket, count, rate in _late_buckets(model_validation_selected)
    )
    lines.extend(
        [
            "",
            "## [simulated] Limits",
            "",
            "The simulator supplies no child boarding events, so the evaluator uses "
            "`waiting` for pickup and `on_bus` for drop-off; child-status-dependent "
            "branches are covered by decision tests.",
            f"Validation contains only {len(validation_dates)} chronological days, so "
            "selected thresholds are noisy.",
            f"Incident-run Stage 2 P10-P90 coverage is **{incident_range_coverage:.3f}** "
            f"versus the {cfg.stage2.conformal_coverage:.2f} target; this is below target.",
            "An incident before its start is not yet reflected in available features; "
            "the model cannot predict an unobserved incident from those inputs.",
            "Incident labels and start_ts are evaluation-only and never passed as "
            "Stage 3 inputs.",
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
        "selected_pair": selected_pair,
        "selected_by_rule": selected_by_rule,
    }


def main() -> None:
    """Run Stage 3 held-out evaluation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/bug_config.yaml"))
    parser.add_argument("--routes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report", type=Path, default=Path("eval/stage3_report.md"))
    parser.add_argument(
        "--validation-only",
        action="store_true",
        help="Select and print thresholds from validation without evaluating TEST",
    )
    args = parser.parse_args()
    run(args.config, args.routes, args.seed, args.report, args.validation_only)


if __name__ == "__main__":
    main()
