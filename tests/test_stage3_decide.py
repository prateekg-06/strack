"""Table-driven coverage of Stage 3 CDF, action, escalation, and cooldown rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from bug.config import load_config
from bug.schema import AlertHistory, StatusRecord
from bug.stage3_decide import decide, escalation_reasons, probability_late

NOW = datetime(2025, 1, 1, 7, tzinfo=UTC)
CFG = load_config("config/bug_config.yaml")


def _record(
    *,
    data_state: str = "fresh",
    mode: str = "morning_pickup",
    child_status: str = "waiting",
    eta: bool = True,
    window_offset_min: float = 5,
    delay_s: int | None = 0,
    offline_s: int | None = 0,
    reason_code: str | None = None,
    signals: list[str] | None = None,
) -> StatusRecord:
    schedule = NOW + timedelta(minutes=10)
    window_end = schedule + timedelta(minutes=window_offset_min)
    return StatusRecord(
        bus_id="bus",
        stop_id="stop",
        mode=mode,  # type: ignore[arg-type]
        ts=NOW,
        scheduled_arrival=schedule,
        current_delay_s=delay_s,
        offline_s=offline_s,
        last_ping_ts=NOW,
        location=(0.0, 0.0),
        data_state=data_state,  # type: ignore[arg-type]
        signals=signals or [],
        eta_p10=schedule if eta else None,
        eta_p50=schedule + timedelta(minutes=10) if eta else None,
        eta_p90=schedule + timedelta(minutes=20) if eta else None,
        eta_source="model" if eta else "none",
        window_start=min(schedule - timedelta(minutes=5), window_end),
        window_end=window_end,
        p_late=None,
        child_status=child_status,  # type: ignore[arg-type]
        action="none",
        next_update_ts=None,
        reason_code=reason_code,
        reason_source="auto" if reason_code else "none",
        message=None,
    )


@pytest.mark.parametrize(
    ("window_offset", "expected"),
    [
        (-10, 1.0),
        (0, 0.9),
        (5, 0.7),
        (10, 0.5),
        (15, 0.3),
        (20, 0.1),
        (30, 0.0),
    ],
)
def test_piecewise_cdf_interpolation_and_tail_extrapolation(
    window_offset: float, expected: float
) -> None:
    result = probability_late(_record(window_offset_min=window_offset))

    assert result == pytest.approx(expected)


def test_duplicate_quantiles_and_missing_eta_are_safe() -> None:
    record = _record()
    point = record.scheduled_arrival + timedelta(minutes=10)
    record.eta_p10 = point
    record.eta_p50 = point
    record.eta_p90 = point + timedelta(minutes=10)
    record.window_end = point
    assert probability_late(record) == pytest.approx(0.7)
    assert probability_late(_record(eta=False)) is None


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"data_state": "offline", "eta": False}, "status_unknown"),
        ({"data_state": "suspect", "eta": False}, "status_unknown"),
        ({"data_state": "stale"}, "heads_up"),
        ({"data_state": "stale", "window_offset_min": 30}, "none"),
        ({"child_status": "boarded"}, "heads_up"),
        ({"mode": "afternoon_dropoff", "child_status": "on_bus"}, "delay_alert"),
        ({"window_offset_min": 7.5}, "delay_alert"),
        ({"window_offset_min": 13.75}, "heads_up"),
        ({"window_offset_min": 10}, "heads_up"),
        ({"window_offset_min": 15}, "none"),
        ({"eta": False}, "none"),
    ],
)
def test_table_driven_decision_actions(changes: dict[str, object], expected: str) -> None:
    result = decide(_record(**changes), AlertHistory(), CFG)  # type: ignore[arg-type]

    assert result.action == expected


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"data_state": "offline", "offline_s": 600}, "status_unknown"),
        ({"data_state": "offline", "offline_s": 601}, "escalate"),
        ({"delay_s": 1200}, "delay_alert"),
        ({"delay_s": 1201}, "escalate"),
        ({"reason_code": "safety"}, "escalate"),
        ({"reason_code": "breakdown_suspected"}, "escalate"),
        (
            {
                "mode": "afternoon_dropoff",
                "child_status": "unknown",
                "signals": ["final_stop"],
            },
            "escalate",
        ),
    ],
)
def test_fixed_escalation_rules_and_strict_boundaries(
    changes: dict[str, object], expected: str
) -> None:
    result = decide(_record(**changes), AlertHistory(), CFG)  # type: ignore[arg-type]

    assert result.action == expected


def test_escalation_reasons_reports_every_triggered_fixed_rule() -> None:
    record = _record(
        data_state="offline",
        offline_s=601,
        delay_s=1201,
        mode="afternoon_dropoff",
        child_status="unknown",
        reason_code="safety",
        signals=["final_stop"],
    )

    assert escalation_reasons(record, CFG) == (
        "offline",
        "delay",
        "safety_reason",
        "unknown_at_final_stop",
    )


def test_cooldown_suppresses_alert_but_escalation_bypasses_it() -> None:
    history = AlertHistory()
    history.record_alert("bus", "stop", "delay_alert", NOW - timedelta(seconds=30))
    suppressed = decide(_record(), history, CFG)
    assert suppressed.action == "none"
    assert suppressed.next_update_ts == NOW + timedelta(seconds=CFG.stage3.cooldown_s - 30)

    escalation_history = AlertHistory()
    escalation_history.record_alert("bus", "stop", "delay_alert", NOW)
    escalated = decide(_record(reason_code="safety"), escalation_history, CFG)
    assert escalated.action == "escalate"


def test_alert_is_allowed_at_exact_cooldown_boundary() -> None:
    history = AlertHistory()
    history.record_alert(
        "bus",
        "stop",
        "delay_alert",
        NOW - timedelta(seconds=CFG.stage3.cooldown_s),
    )

    assert decide(_record(), history, CFG).action == "delay_alert"


def test_action_updates_p_late_and_next_update_and_preserves_child_status() -> None:
    record = decide(
        _record(mode="afternoon_dropoff", child_status="on_bus"),
        AlertHistory(),
        CFG,
    )

    assert record.p_late == pytest.approx(0.7)
    assert record.action == "delay_alert"
    assert record.next_update_ts == NOW + timedelta(
        minutes=CFG.stage3.next_update_default_min
    )
    assert record.child_status == "on_bus"


@pytest.mark.parametrize(
    ("delay_s", "expected"),
    [(300, "none"), (301, "delay_alert")],
)
def test_visible_delay_uses_strict_window_end_boundary(
    delay_s: int, expected: str
) -> None:
    record = _record(delay_s=delay_s)
    record.eta_p10 = record.scheduled_arrival
    record.eta_p50 = record.scheduled_arrival
    record.eta_p90 = record.scheduled_arrival

    result = decide(record, AlertHistory(), CFG)

    assert result.p_late == 0.0
    assert result.action == expected


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"data_state": "stale"}, "none"),
        ({"data_state": "suspect"}, "status_unknown"),
        ({"mode": "morning_pickup", "child_status": "boarded"}, "none"),
        (
            {
                "mode": "morning_pickup",
                "child_status": "boarded",
                "window_offset_min": 5,
            },
            "heads_up",
        ),
    ],
)
def test_visible_delay_respects_freshness_and_boarded_suppression(
    changes: dict[str, object], expected: str
) -> None:
    record = _record(delay_s=301, **changes)
    if expected == "none":
        record.eta_p10 = record.scheduled_arrival
        record.eta_p50 = record.scheduled_arrival
        record.eta_p90 = record.scheduled_arrival

    assert decide(record, AlertHistory(), CFG).action == expected


def test_visible_delay_respects_cooldown_and_can_be_disabled_for_comparison() -> None:
    record = _record(delay_s=301)
    record.eta_p10 = record.scheduled_arrival
    record.eta_p50 = record.scheduled_arrival
    record.eta_p90 = record.scheduled_arrival
    history = AlertHistory()
    history.record_alert("bus", "stop", "delay_alert", NOW - timedelta(seconds=1))

    assert decide(record, history, CFG).action == "none"
    assert decide(record, AlertHistory(), CFG, visible_delay_rule=False).action == "none"
