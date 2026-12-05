"""Stage 3: calibrated ETA probabilities and fixed-rule alert decisions."""

from __future__ import annotations

from datetime import datetime, timedelta

from bug.config import BugConfig
from bug.schema import Action, AlertHistory, StatusRecord, require_utc


def _cdf_at(record: StatusRecord, timestamp: datetime) -> float | None:
    """Interpolate the documented ETA quantile CDF at a timezone-aware time."""
    eta_points = (record.eta_p10, record.eta_p50, record.eta_p90)
    if any(point is None for point in eta_points):
        return None
    eta_values = [
        require_utc(point, f"eta_p{quantile}")
        for point, quantile in zip(eta_points, (10, 50, 90), strict=True)
    ]
    window_end = require_utc(timestamp, "window_end")
    if window_end is None or any(value is None for value in eta_values):
        return None
    knots: list[tuple[float, float]] = [
        (value.timestamp(), probability)
        for value, probability in zip(eta_values, (0.1, 0.5, 0.9), strict=True)
        if value is not None
    ]
    x = window_end.timestamp()
    if knots[0][0] == knots[-1][0]:
        if x < knots[0][0]:
            return 0.0
        if x > knots[0][0]:
            return 1.0
        return 0.5

    unique_knots: list[tuple[float, float]] = []
    for point in knots:
        if unique_knots and point[0] == unique_knots[-1][0]:
            previous_x, previous_probability = unique_knots[-1]
            unique_knots[-1] = (previous_x, (previous_probability + point[1]) / 2)
        else:
            unique_knots.append(point)
    if len(unique_knots) == 1:
        return 0.0 if x < unique_knots[0][0] else 1.0
    if x <= unique_knots[0][0]:
        left, right = unique_knots[0], unique_knots[1]
    elif x >= unique_knots[-1][0]:
        left, right = unique_knots[-2], unique_knots[-1]
    else:
        right_index = next(
            index for index, point in enumerate(unique_knots) if point[0] >= x
        )
        left, right = unique_knots[right_index - 1], unique_knots[right_index]
    probability = left[1] + (x - left[0]) * (
        (right[1] - left[1]) / (right[0] - left[0])
    )
    return min(1.0, max(0.0, probability))


def probability_late(record: StatusRecord) -> float | None:
    """Return one minus the piecewise-linear calibrated ETA CDF at window_end."""
    if record.eta_p10 is None or record.eta_p50 is None or record.eta_p90 is None:
        return None
    cdf = _cdf_at(record, record.window_end)
    return None if cdf is None else 1.0 - cdf


def escalation_reasons(record: StatusRecord, cfg: BugConfig) -> tuple[str, ...]:
    """Return all fixed escalation rules triggered by one status record."""
    stage3 = cfg.stage3
    offline_expired = (
        record.offline_s is not None
        and record.offline_s > stage3.escalate_offline_s
    )
    delay_expired = (
        record.current_delay_s is not None
        and record.current_delay_s > stage3.escalate_delay_min * 60
    )
    safety_reason = record.reason_code in cfg.stage4.safety_reasons
    unknown_at_final_stop = (
        record.mode == "afternoon_dropoff"
        and "final_stop" in record.signals
        and record.child_status == "unknown"
    )
    reasons: list[str] = []
    if offline_expired:
        reasons.append("offline")
    if delay_expired:
        reasons.append("delay")
    if safety_reason:
        reasons.append("safety_reason")
    if unknown_at_final_stop:
        reasons.append("unknown_at_final_stop")
    return tuple(reasons)


def _visible_delay(record: StatusRecord) -> bool:
    """Return whether a fresh observed-delay baseline is beyond the pickup window."""
    if record.data_state != "fresh" or record.current_delay_s is None:
        return False
    baseline_p50 = record.scheduled_arrival + timedelta(
        seconds=record.current_delay_s
    )
    return baseline_p50 > record.window_end


def decide(
    record_in: StatusRecord,
    alert_history: AlertHistory,
    cfg: BugConfig,
    *,
    visible_delay_rule: bool = True,
) -> StatusRecord:
    """Calculate p_late and return fixed-rule alert action and next update time.

    Escalations bypass cooldown. Suspect/offline data is never labeled late, and
    stale data can produce heads-up only. Ordinary alerts honor the configured
    bus-stop cooldown and are recorded in ``alert_history``.
    """
    now = require_utc(record_in.ts, "StatusRecord.ts")
    if now is None:
        raise ValueError("StatusRecord.ts must be timezone-aware")
    record_in.p_late = probability_late(record_in)

    if escalation_reasons(record_in, cfg):
        action: Action = "escalate"
    elif record_in.data_state in {"offline", "suspect"}:
        action = "status_unknown"
    elif record_in.data_state == "stale":
        action = (
            "heads_up"
            if record_in.p_late is not None
            and record_in.p_late >= cfg.stage3.p_late_heads_up
            else "none"
        )
    elif visible_delay_rule and _visible_delay(record_in):
        if record_in.mode == "morning_pickup" and record_in.child_status == "boarded":
            action = (
                "heads_up"
                if record_in.p_late is not None
                and record_in.p_late >= cfg.stage3.p_late_heads_up
                else "none"
            )
        else:
            action = "delay_alert"
    elif record_in.p_late is None:
        action = "none"
    elif record_in.p_late >= cfg.stage3.p_late_alert:
        if record_in.mode == "morning_pickup" and record_in.child_status == "boarded":
            action = "heads_up" if record_in.p_late >= cfg.stage3.p_late_heads_up else "none"
        else:
            action = "delay_alert"
    elif record_in.p_late >= cfg.stage3.p_late_heads_up:
        action = "heads_up"
    else:
        action = "none"

    cooldown_remaining: float = 0.0
    if action in {"heads_up", "delay_alert"}:
        previous_alert = alert_history.get_last_alert_time(
            record_in.bus_id, record_in.stop_id
        )
        previous_alert = require_utc(previous_alert, "alert_history timestamp")
        if previous_alert is not None:
            elapsed = (now - previous_alert).total_seconds()
            cooldown_remaining = cfg.stage3.cooldown_s - elapsed
            if cooldown_remaining > 0:
                action = "none"

    record_in.action = action
    update_delay: float = cfg.stage3.next_update_default_min * 60
    if action == "none" and cooldown_remaining > 0:
        update_delay = min(update_delay, cooldown_remaining)
    record_in.next_update_ts = now + timedelta(seconds=update_delay)

    if action != "none":
        alert_history.record_alert(
            record_in.bus_id,
            record_in.stop_id,
            action,
            now,
        )
    return record_in
