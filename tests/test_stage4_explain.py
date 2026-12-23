"""Tests for rule-based Stage 4 explanations."""

from datetime import UTC, datetime, timedelta

import pytest

from bug.config import load_config
from bug.schema import ExternalContext, ParentContext, StatusRecord
from bug.stage4_explain import explain
from bug.stage5_communicate.templates import render_template

NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
CFG = load_config("config/bug_config.yaml")


def _record(*, data_state: str = "fresh", action: str = "none") -> StatusRecord:
    return StatusRecord(
        bus_id="bus",
        stop_id="stop",
        mode="morning_pickup",
        ts=NOW,
        scheduled_arrival=NOW + timedelta(minutes=10),
        current_delay_s=0,
        offline_s=0,
        last_ping_ts=NOW,
        location=(0.0, 0.0),
        data_state=data_state,  # type: ignore[arg-type]
        signals=[],
        eta_p10=None,
        eta_p50=None,
        eta_p90=None,
        eta_source="none",
        window_start=NOW + timedelta(minutes=5),
        window_end=NOW + timedelta(minutes=15),
        p_late=None,
        child_status="waiting",
        action=action,  # type: ignore[arg-type]
        next_update_ts=NOW + timedelta(minutes=10),
        reason_code=None,
        reason_source="none",
        message=None,
    )


def _context(
    *,
    weather_code: int | None = None,
    traffic_flag: bool = False,
    human_note: str | None = None,
    observed_segment_speed_kmh: float | None = None,
    train_median_segment_speed_kmh: float | None = None,
    recent_speeds_kmh: tuple[float, ...] = (),
) -> ExternalContext:
    return ExternalContext(
        weather_code=weather_code,
        traffic_flag=traffic_flag,
        human_note=human_note,
        observed_segment_speed_kmh=observed_segment_speed_kmh,
        train_median_segment_speed_kmh=train_median_segment_speed_kmh,
        recent_speeds_kmh=recent_speeds_kmh,
    )


@pytest.mark.parametrize(
    ("signals", "expected"),
    [
        (["long_stop"], "long_stop"),
        (["off_route"], "route_change"),
    ],
)
def test_stage1_signals_map_to_reasons(signals: list[str], expected: str) -> None:
    result = explain(_record(), signals, _context(), CFG)

    assert result.reason_code == expected
    assert result.reason_source == "auto"


@pytest.mark.parametrize(
    ("weather_code", "traffic_flag"),
    [(2, False), (None, True)],
)
def test_low_speed_with_weather_or_traffic_flag_maps_to_traffic(
    weather_code: int | None, traffic_flag: bool
) -> None:
    result = explain(
        _record(),
        [],
        _context(
            weather_code=weather_code,
            traffic_flag=traffic_flag,
            observed_segment_speed_kmh=10.0,
            train_median_segment_speed_kmh=20.0,
        ),
        CFG,
    )

    assert result.reason_code == "traffic"
    assert result.reason_source == "auto"


def test_offline_speed_drop_maps_to_safety_breakdown_and_escalates() -> None:
    result = explain(
        _record(data_state="offline"),
        ["offline"],
        _context(recent_speeds_kmh=(24.0, 0.0)),
        CFG,
    )

    assert result.reason_code == "breakdown_suspected"
    assert result.reason_source == "auto"
    assert result.action == "escalate"
    message = render_template(result, ParentContext("child", "stop", "en"))
    assert "checking the cause" in message.lower()
    assert "breakdown" not in message.lower()


def test_human_note_overrides_automatic_reason_and_is_confirmed() -> None:
    result = explain(
        _record(),
        ["long_stop"],
        _context(human_note="traffic"),
        CFG,
    )

    assert result.reason_code == "traffic"
    assert result.reason_source == "confirmed"


def test_conflicting_signals_follow_documented_priority() -> None:
    result = explain(_record(), ["off_route", "long_stop"], _context(), CFG)

    assert result.reason_code == "long_stop"


def test_breakdown_takes_priority_over_non_safety_signals() -> None:
    result = explain(
        _record(data_state="offline"),
        ["offline", "long_stop", "off_route"],
        _context(recent_speeds_kmh=(15.0, 0.0)),
        CFG,
    )

    assert result.reason_code == "breakdown_suspected"
    assert result.action == "escalate"


@pytest.mark.parametrize(
    "context",
    [
        _context(observed_segment_speed_kmh=10.0),
        _context(train_median_segment_speed_kmh=20.0, weather_code=2),
        _context(
            observed_segment_speed_kmh=10.0,
            train_median_segment_speed_kmh=20.0,
            weather_code=0,
        ),
        _context(
            observed_segment_speed_kmh=20.0,
            train_median_segment_speed_kmh=20.0,
            weather_code=2,
        ),
        _context(recent_speeds_kmh=(20.0,)),
    ],
)
def test_missing_or_insufficient_inputs_fall_back_to_unknown(
    context: ExternalContext,
) -> None:
    state = "offline" if context.recent_speeds_kmh else "fresh"
    result = explain(_record(data_state=state), [], context, CFG)

    assert result.reason_code == "unknown"
    assert result.reason_source == "auto"


def test_unknown_reason_uses_checking_wording() -> None:
    result = explain(_record(), [], _context(), CFG)
    message = render_template(
        result, ParentContext("child", "stop", "en"), template_name="heads_up"
    )

    assert "We're checking the cause." in message


def test_minor_speed_dips_do_not_trigger_traffic_or_breakdown() -> None:
    slight_slowdown = explain(
        _record(),
        [],
        _context(
            observed_segment_speed_kmh=19.5,
            train_median_segment_speed_kmh=20.0,
            weather_code=2,
        ),
        CFG,
    )
    assert slight_slowdown.reason_code == "unknown"

    slight_drop_before_offline = explain(
        _record(data_state="offline"),
        ["offline"],
        _context(recent_speeds_kmh=(25.0, 24.5)),
        CFG,
    )
    assert slight_drop_before_offline.reason_code == "unknown"
    assert slight_drop_before_offline.action != "escalate"


def test_explain_does_not_mutate_input_record() -> None:
    original = _record(data_state="fresh", action="none")
    result = explain(original, ["off_route"], _context(), CFG)

    assert result is not original
    assert original.signals == []
    assert original.reason_code is None
    assert original.reason_source == "none"
    assert result.reason_code == "route_change"
