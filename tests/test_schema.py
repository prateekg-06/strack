"""Tests for shared schema contracts."""

from datetime import datetime, timedelta, timezone

import pytest

from bug.schema import AlertHistory, Ping, StatusRecord


def test_ping_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        Ping(
            bus_id="bus-1",
            ts=datetime(2026, 1, 1, 8, 0),
            lat=1.0,
            lon=2.0,
            speed_kmh=30.0,
            heading=90.0,
            accuracy_m=5.0,
        )


def test_status_record_rejects_naive_datetime() -> None:
    now = datetime(2026, 1, 1, 8, 0)
    with pytest.raises(ValueError, match="timezone-aware"):
        StatusRecord(
            bus_id="bus-1",
            stop_id="stop-1",
            mode="morning_pickup",
            ts=now,
            scheduled_arrival=datetime(2026, 1, 1, 8, 10, tzinfo=timezone.utc),
            current_delay_s=0,
            offline_s=None,
            last_ping_ts=datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc),
            location=(1.0, 2.0),
            data_state="fresh",
            signals=[],
            eta_p10=None,
            eta_p50=None,
            eta_p90=None,
            eta_source="none",
            window_start=datetime(2026, 1, 1, 8, 5, tzinfo=timezone.utc),
            window_end=datetime(2026, 1, 1, 8, 15, tzinfo=timezone.utc),
            p_late=None,
            child_status="waiting",
            action="none",
            next_update_ts=None,
            reason_code=None,
            reason_source="none",
            message=None,
        )


def test_status_record_normalizes_aware_datetimes_to_utc() -> None:
    utc = timezone.utc
    record = StatusRecord(
        bus_id="bus-1",
        stop_id="stop-1",
        mode="afternoon_dropoff",
        ts=datetime(2026, 1, 1, 13, 30, tzinfo=timezone(timedelta(hours=5, minutes=30))),
        scheduled_arrival=datetime(2026, 1, 1, 8, 0, tzinfo=utc),
        current_delay_s=60,
        offline_s=0,
        last_ping_ts=datetime(2026, 1, 1, 8, 0, tzinfo=utc),
        location=(1.0, 2.0),
        data_state="fresh",
        signals=[],
        eta_p10=None,
        eta_p50=None,
        eta_p90=None,
        eta_source="none",
        window_start=datetime(2026, 1, 1, 8, 0, tzinfo=utc),
        window_end=datetime(2026, 1, 1, 8, 10, tzinfo=utc),
        p_late=None,
        child_status="on_bus",
        action="none",
        next_update_ts=None,
        reason_code=None,
        reason_source="none",
        message=None,
    )

    assert record.ts.tzinfo is not None
    assert record.ts.utcoffset() == timedelta(0)
    assert record.ts == datetime(2026, 1, 1, 8, 0, tzinfo=utc)


def test_alert_history_records_and_gets_last_alert() -> None:
    history = AlertHistory()
    first = datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc)
    second = datetime(2026, 1, 1, 8, 10, tzinfo=timezone.utc)

    history.record_alert("bus-1", "stop-1", "heads_up", first)
    history.record_alert("bus-1", "stop-1", "delay_alert", second)

    assert history.get_last_alert_time("bus-1", "stop-1") == second
    assert history.get_last_alert_time("bus-1", "stop-2") is None
