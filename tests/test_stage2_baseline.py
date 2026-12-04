"""Tests for the no-model Stage 2 baseline."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from bug.config import load_config
from bug.schema import Ping
from bug.stage2_predict.baseline import (
    observed_current_delay,
    predict_baseline,
    split_by_day,
)


def test_split_by_day_has_no_overlap_and_is_chronological() -> None:
    records = [{"date": datetime(2025, 1, 1).date() + timedelta(days=index)} for index in range(10)]

    train, validation, test = split_by_day(records, seed=42)

    train_days = {record["date"] for record in train}
    validation_days = {record["date"] for record in validation}
    test_days = {record["date"] for record in test}
    assert train_days.isdisjoint(validation_days)
    assert train_days.isdisjoint(test_days)
    assert validation_days.isdisjoint(test_days)
    assert len(train) + len(validation) + len(test) == len(records)
    assert max(train_days) < min(validation_days)
    assert max(validation_days) < min(test_days)


def test_predictions_order_and_future_pings_do_not_change_result() -> None:
    schedule = datetime(2025, 1, 1, 7, 0, tzinfo=UTC)
    stopped = predict_baseline(schedule, 180, 3, {3: [-60, 120, 300]})

    assert stopped.p10 is not None
    assert stopped.p50 is not None
    assert stopped.p90 is not None
    assert stopped.p10 <= stopped.p50 <= stopped.p90

    stops = [(12.9716, 77.5946, 1, schedule)]
    pings = [
        Ping("bus", schedule - timedelta(minutes=1), 12.9716, 77.5946, 0, 0, 5),
        Ping("bus", schedule + timedelta(minutes=5), 12.9716, 77.5946, 0, 0, 5),
    ]
    first, _ = observed_current_delay(pings, stops, schedule, 75)
    future, _ = observed_current_delay(pings + [
        Ping("bus", schedule + timedelta(hours=1), 12.9716, 77.5946, 30, 0, 5)
    ], stops, schedule, 75)

    assert first == future


def test_full_ping_shuffle_or_removal_after_prediction_time_is_unchanged() -> None:
    schedule = datetime(2025, 1, 1, 7, 0, tzinfo=UTC)
    prediction_time = schedule + timedelta(minutes=10)
    stops = [(12.9716, 77.5946, 1, schedule)]
    past = [
        Ping("bus", schedule - timedelta(minutes=5), 12.9716, 77.5946, 20, 0, 5),
        Ping("bus", schedule + timedelta(minutes=5), 12.9716, 77.5946, 0, 0, 5),
    ]
    future = [
        Ping("bus", schedule + timedelta(minutes=20), 12.9716, 77.5946, 25, 0, 5),
        Ping("bus", schedule + timedelta(minutes=30), 12.9716, 77.5946, 30, 0, 5),
    ]

    baseline = observed_current_delay(past + future, stops, prediction_time, 75)
    shuffled_future = list(future)
    random.Random(42).shuffle(shuffled_future)
    shuffled = observed_current_delay(past + shuffled_future, stops, prediction_time, 75)
    removed = observed_current_delay(past, stops, prediction_time, 75)

    assert baseline == shuffled == removed


def test_stale_widens_range_and_unusable_data_has_no_eta() -> None:
    schedule = datetime(2025, 1, 1, 7, 0, tzinfo=UTC)
    fresh = predict_baseline(schedule, 300, 2, {2: [-120, 60, 180]}, "fresh")
    stale = predict_baseline(schedule, 300, 2, {2: [-120, 60, 180]}, "stale", stale_s=240)

    assert fresh.p10 is not None and fresh.p50 is not None and fresh.p90 is not None
    assert stale.p10 is not None and stale.p50 is not None and stale.p90 is not None
    assert stale.p10 <= fresh.p10
    assert stale.p90 >= fresh.p90

    suspect = predict_baseline(schedule, 300, 2, {2: [60]}, "suspect")
    offline = predict_baseline(schedule, None, 2, {2: [60]}, "offline")
    assert suspect.eta_source == "none"
    assert suspect.p50 is None
    assert offline.eta_source == "none"


def test_stop_radius_is_configured() -> None:
    cfg = load_config("config/bug_config.yaml")

    assert cfg.stage2.stop_radius_m > 0
