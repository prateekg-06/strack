"""Tests for Stage 3 evaluation metrics."""

from datetime import UTC, date, datetime, timedelta

from eval.eval_stage3 import _metrics


def test_action_metric_filters_actions_and_counts_early_late_cases_once() -> None:
    actual = datetime(2025, 1, 1, 8, tzinfo=UTC)
    rows = [
        {
            "case_key": ("bus", "date", "stop1"),
            "bus_id": "bus",
            "stop_id": "stop1",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=8),
            "late": True,
            "alert": True,
            "action": "heads_up",
        },
        {
            "case_key": ("bus", "date", "stop1"),
            "bus_id": "bus",
            "stop_id": "stop1",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=3),
            "late": True,
            "alert": True,
            "action": "delay_alert",
        },
        {
            "case_key": ("bus", "date", "stop2"),
            "bus_id": "bus",
            "stop_id": "stop2",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=10),
            "late": True,
            "alert": False,
            "action": "none",
        },
    ]

    heads_up = _metrics(rows, {"heads_up"})
    delay = _metrics(rows, {"delay_alert"})
    combined = _metrics(rows, {"heads_up", "delay_alert"})

    assert heads_up["precision"] == 1
    assert heads_up["recall"] == 0.5
    assert heads_up["late_alerted_5m_share"] == 0.5
    assert delay["recall"] == 0.5
    assert delay["late_alerted_5m_share"] == 0
    assert combined["precision"] == 1
    assert combined["recall"] == 0.5
    assert combined["late_alerted_5m_share"] == 0.5
