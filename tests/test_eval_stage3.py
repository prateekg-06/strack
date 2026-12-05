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


def test_parent_notified_metric_counts_escalation_as_a_notification() -> None:
    actual = datetime(2025, 1, 1, 8, tzinfo=UTC)
    rows = [
        {
            "case_key": ("bus", "date", "stop1"),
            "bus_id": "bus",
            "stop_id": "stop1",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=5),
            "late": True,
            "action": "escalate",
        },
        {
            "case_key": ("bus", "date", "stop2"),
            "bus_id": "bus",
            "stop_id": "stop2",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=5),
            "late": True,
            "action": "none",
        },
    ]

    parent_alert = _metrics(rows)
    parent_notified = _metrics(rows, include_escalations=True)

    assert parent_alert["recall"] == 0
    assert parent_notified["precision"] == 1
    assert parent_notified["recall"] == 0.5
    assert parent_notified["alerts_per_parent_week"] == 0.5


def test_delay_alert_only_parent_notified_metric_still_counts_escalations() -> None:
    actual = datetime(2025, 1, 1, 8, tzinfo=UTC)
    rows = [
        {
            "case_key": ("bus", "date", "stop1"),
            "bus_id": "bus",
            "stop_id": "stop1",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=5),
            "late": True,
            "action": "delay_alert",
        },
        {
            "case_key": ("bus", "date", "stop2"),
            "bus_id": "bus",
            "stop_id": "stop2",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=5),
            "late": True,
            "action": "escalate",
        },
        {
            "case_key": ("bus", "date", "stop3"),
            "bus_id": "bus",
            "stop_id": "stop3",
            "date": date(2025, 1, 1),
            "actual": actual,
            "alert_ts": actual - timedelta(minutes=5),
            "late": True,
            "action": "none",
        },
    ]

    parent_alert = _metrics(rows, {"delay_alert"})
    parent_notified = _metrics(
        rows, {"delay_alert"}, include_escalations=True
    )

    assert parent_alert["recall"] == 1 / 3
    assert parent_notified["precision"] == 1
    assert parent_notified["recall"] == 2 / 3
    assert parent_alert["alerts_per_parent_week"] == 1 / 3
    assert parent_notified["alerts_per_parent_week"] == 2 / 3
