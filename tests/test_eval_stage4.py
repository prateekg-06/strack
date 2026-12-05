"""Leakage and label-alignment tests for Stage 4 evaluation helpers."""

from datetime import date

import pandas as pd

from eval.eval_stage4 import _incident_at, _report_lines, _train_segment_medians


def test_segment_speed_median_uses_training_days_only() -> None:
    frame = pd.DataFrame(
        [
            {
                "bus_id": "route_001_morning_pickup",
                "lat": 0.0,
                "lon": 0.5,
                "speed_kmh": speed,
                "_date": day,
            }
            for day, speed in ((date(2025, 1, 1), 10.0), (date(2025, 1, 2), 100.0))
        ]
    )
    routes = {"route_001": [(0.0, 0.0), (0.0, 1.0)]}

    medians = _train_segment_medians(frame, {date(2025, 1, 1)}, routes)

    assert medians == {("route_001", 0): 10.0}


def test_incident_labels_are_active_start_inclusive_end_exclusive() -> None:
    start = pd.Timestamp("2025-01-01T08:00:00Z").to_pydatetime()
    end = pd.Timestamp("2025-01-01T08:05:00Z").to_pydatetime()
    event = [{"type": "breakdown", "start_ts": start, "end_ts": end}]

    assert _incident_at(start, event) == "breakdown"
    assert _incident_at(end, event) == "none"


def test_report_separates_incident_metrics_from_no_incident_false_naming() -> None:
    samples = [
        {
            "incident_type": "long_stop",
            "target_reason": "long_stop",
            "reason": "long_stop",
            "reason_source": "auto",
            "unknown": False,
        },
        {
            "incident_type": "road_closure",
            "target_reason": "traffic",
            "reason": "unknown",
            "reason_source": "auto",
            "unknown": True,
        },
        {
            "incident_type": "none",
            "target_reason": "unknown",
            "reason": "traffic",
            "reason_source": "auto",
            "unknown": False,
        },
        {
            "incident_type": "none",
            "target_reason": "unknown",
            "reason": "unknown",
            "reason_source": "auto",
            "unknown": True,
        },
    ]

    report = "\n".join(_report_lines(samples, set(), set()))

    assert "| [simulated] long_stop | 1 | 1 | 1 | 100.0% | 100.0% |" in report
    assert "| [simulated] traffic | 0 | 0 | 1 | n/a | 0.0% |" in report
    assert "| [simulated] traffic | 1 | 2 | 50.0% |" in report
    assert "without the parent-facing confirmation rule: 1/2 (50.0%)" in report
    assert "with the confirmation rule (`reason_source == confirmed`): 0/2 (0.0%)" in report
    assert "`unknown` on a no-incident point is the correct output" in report
    assert "Accuracy" not in report
