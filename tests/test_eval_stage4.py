"""Leakage and label-alignment tests for Stage 4 evaluation helpers."""

from datetime import date

import pandas as pd

from eval.eval_stage4 import _incident_at, _train_segment_medians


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
