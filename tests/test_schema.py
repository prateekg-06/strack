"""Tests for shared schema contracts."""

from datetime import UTC, datetime, timedelta, timezone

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
            scheduled_arrival=datetime(2026, 1, 1, 8, 10, tzinfo=UTC),
            current_delay_s=0,
            offline_s=None,
            last_ping_ts=datetime(2026, 1, 1, 8, 0, tzinfo=UTC),
            location=(1.0, 2.0),
            data_state="fresh",
            signals=[],
            eta_p10=None,
            eta_p50=None,
            eta_p90=None,
            eta_source="none",
            window_start=datetime(2026, 1, 1, 8, 5, tzinfo=UTC),
            window_end=datetime(2026, 1, 1, 8, 15, tzinfo=UTC),
            p_late=None,
            child_status="waiting",
            action="none",
            next_update_ts=None,
            reason_code=None,
            reason_source="none",
            message=None,
        )


def test_status_record_normalizes_aware_datetimes_to_utc() -> None:
    utc = UTC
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
    first = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
    second = datetime(2026, 1, 1, 8, 10, tzinfo=UTC)

    history.record_alert("bus-1", "stop-1", "heads_up", first)
    history.record_alert("bus-1", "stop-1", "delay_alert", second)

    assert history.get_last_alert_time("bus-1", "stop-1") == second
    assert history.get_last_alert_time("bus-1", "stop-1", action="heads_up") == first
    assert history.get_last_alert_time("bus-1", "stop-2") is None


def test_alert_history_out_of_order_returns_latest_timestamp() -> None:
    history = AlertHistory()
    earlier = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
    later = datetime(2026, 1, 1, 8, 15, tzinfo=UTC)
    history.record_alert("bus-1", "stop-1", "delay_alert", later)
    history.record_alert("bus-1", "stop-1", "heads_up", earlier)

    assert history.get_last_alert_time("bus-1", "stop-1") == later
    assert history.get_last_alert_time("bus-1", "stop-1", action="heads_up") == earlier


def test_ping_and_status_record_validate_ranges_and_order() -> None:
    now = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
    with pytest.raises(ValueError, match="Ping.lat"):
        Ping("bus-1", now, 95.0, 77.0, 10.0, 0.0, 5.0)
    with pytest.raises(ValueError, match="Ping.speed_kmh"):
        Ping("bus-1", now, 12.0, 77.0, -5.0, 0.0, 5.0)

    with pytest.raises(ValueError, match="eta_p10 <= eta_p50 <= eta_p90"):
        StatusRecord(
            bus_id="bus-1",
            stop_id="stop-1",
            mode="morning_pickup",
            ts=now,
            scheduled_arrival=now + timedelta(minutes=10),
            current_delay_s=0,
            offline_s=0,
            last_ping_ts=now,
            location=(12.0, 77.0),
            data_state="fresh",
            signals=[],
            eta_p10=now + timedelta(minutes=15),
            eta_p50=now + timedelta(minutes=10),
            eta_p90=now + timedelta(minutes=20),
            eta_source="baseline",
            window_start=now + timedelta(minutes=5),
            window_end=now + timedelta(minutes=15),
            p_late=0.5,
            child_status="waiting",
            action="none",
            next_update_ts=None,
            reason_code=None,
            reason_source="none",
            message=None,
        )

    with pytest.raises(ValueError, match="p_late"):
        StatusRecord(
            bus_id="bus-1",
            stop_id="stop-1",
            mode="morning_pickup",
            ts=now,
            scheduled_arrival=now + timedelta(minutes=10),
            current_delay_s=0,
            offline_s=0,
            last_ping_ts=now,
            location=(12.0, 77.0),
            data_state="fresh",
            signals=[],
            eta_p10=None,
            eta_p50=None,
            eta_p90=None,
            eta_source="none",
            window_start=now + timedelta(minutes=5),
            window_end=now + timedelta(minutes=15),
            p_late=1.5,
            child_status="waiting",
            action="none",
            next_update_ts=None,
            reason_code=None,
            reason_source="none",
            message=None,
        )
