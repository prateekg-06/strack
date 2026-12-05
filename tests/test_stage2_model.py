"""Tests for leakage-aware Stage 2 quantile prediction."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from bug.schema import Ping
from bug.stage2_predict.features import build_features, pings_as_of
from bug.stage2_predict.model import predict_model, predict_stage2, train_model


def test_segment_mean_uses_only_training_observations_available_by_prediction_time() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    history = [
        {
            "segment_id": "r:1:2",
            "segment_travel_time_s": 100,
            "observed_at": start + timedelta(minutes=5),
        },
        {
            "segment_id": "r:1:2",
            "segment_travel_time_s": 900,
            "observed_at": start + timedelta(minutes=25),
        },
    ]
    rows = [
        {"segment_id": "r:1:2", "prediction_time": start + timedelta(minutes=10)},
        {"segment_id": "r:1:2", "prediction_time": start + timedelta(minutes=30)},
    ]

    features = build_features(rows, ["segment_mean_tt"], history)

    assert features["segment_mean_tt"].iloc[0] == 100
    assert features["segment_mean_tt"].iloc[1] == 500


def test_features_reject_nonfresh_and_future_available_data() -> None:
    prediction_time = datetime(2025, 1, 1, tzinfo=UTC)
    with pytest.raises(ValueError, match="fresh"):
        build_features(
            [{"data_state": "stale", "prediction_time": prediction_time, "speed_kmh": 20}],
            ["speed_kmh"],
        )
    with pytest.raises(ValueError, match="after prediction_time"):
        build_features(
            [{
                "prediction_time": prediction_time,
                "available_at": prediction_time + timedelta(seconds=1),
                "speed_kmh": 20,
            }],
            ["speed_kmh"],
        )
    with pytest.raises(ValueError, match="not available"):
        build_features(
            [{
                "prediction_time": prediction_time,
                "speed_kmh": 20,
                "speed_kmh_available_at": prediction_time + timedelta(seconds=1),
            }],
            ["speed_kmh"],
        )
    with pytest.raises(ValueError, match="not available"):
        build_features(
            [{
                "prediction_time": prediction_time,
                "speed_kmh": 20,
                "speed_kmh_ts": prediction_time + timedelta(seconds=1),
            }],
            ["speed_kmh"],
        )


def test_model_prediction_is_unchanged_when_future_pings_are_removed_or_shuffled() -> None:
    prediction_time = datetime(2025, 1, 1, 7, tzinfo=UTC)
    past = [
        Ping("bus", prediction_time - timedelta(seconds=20), 12.0, 77.0, 15, 0, 5),
        Ping("bus", prediction_time, 12.0, 77.0, 20, 0, 5),
    ]
    future = [
        Ping("bus", prediction_time + timedelta(seconds=10), 12.0, 77.0, 30, 0, 5),
        Ping("bus", prediction_time + timedelta(seconds=20), 12.0, 77.0, 40, 0, 5),
    ]
    names = ["speed_kmh", "current_delay_s", "stops_remaining"]
    training = pd.DataFrame(
        {
            "speed_kmh": np.arange(60, dtype=float),
            "current_delay_s": np.arange(60, dtype=float) * 2,
            "stops_remaining": np.arange(60, dtype=float) % 8,
        }
    )
    model = train_model(
        training,
        np.arange(60, dtype=float) * 3,
        (0.1, 0.5, 0.9),
        {"n_estimators": 20, "min_child_samples": 3},
    )

    def prediction(pings: list[Ping]) -> tuple[float, float, float]:
        available = pings_as_of(pings, prediction_time)
        row = {
            "data_state": "fresh",
            "prediction_time": prediction_time,
            "speed_kmh": available[-1].speed_kmh,
            "current_delay_s": sum(ping.speed_kmh for ping in available),
            "stops_remaining": 3,
        }
        features = build_features([row], names)
        p10, p50, p90 = predict_model(model, features)
        return float(p10[0]), float(p50[0]), float(p90[0])

    original = prediction(past + future)
    removed = prediction(past)
    shuffled = prediction(past + list(reversed(future)))

    assert original == removed == shuffled


def test_quantile_models_train_and_predictions_are_ordered() -> None:
    features = pd.DataFrame({"x": np.arange(60, dtype=float)})
    targets = np.sin(np.arange(60, dtype=float) / 5) * 100
    model = train_model(
        features,
        targets,
        (0.1, 0.5, 0.9),
        {"n_estimators": 20, "min_child_samples": 3},
    )

    p10, p50, p90 = predict_model(model, features)

    assert np.all(p10 <= p50)
    assert np.all(p50 <= p90)


def test_prediction_falls_back_for_insufficient_history_stale_and_model_error() -> None:
    scheduled = datetime(2025, 1, 1, 7, tzinfo=UTC)
    common = {
        "scheduled_arrival": scheduled,
        "current_delay_s": 60,
        "stops_remaining": 2,
        "train_errors": {2: [-120, 120]},
        "stale_s": 0,
        "stale_after_s": 120,
        "min_history_days": 14,
        "use_model": True,
        "model": object(),
        "features": pd.DataFrame({"x": [1.0]}),
    }

    insufficient = predict_stage2(
        **common, data_state="fresh", history_days=13
    )
    stale = predict_stage2(
        **{**common, "stale_s": 240},
        data_state="stale",
        history_days=30,
    )
    broken_model = predict_stage2(
        **common, data_state="fresh", history_days=30
    )
    offline = predict_stage2(
        **{**common, "current_delay_s": None},
        data_state="offline",
        history_days=30,
    )

    assert insufficient.eta_source == "baseline"
    assert insufficient.fallback_reason == "insufficient_history"
    assert stale.eta_source == "baseline"
    assert stale.fallback_reason == "data_not_fresh"
    assert broken_model.eta_source == "baseline"
    assert broken_model.fallback_reason is not None
    assert broken_model.fallback_reason.startswith("model_error:")
    assert offline.eta_source == "none"
    assert offline.p50 is None


def test_residual_predictions_are_added_to_current_delay_baseline() -> None:
    scheduled = datetime(2025, 1, 1, 7, tzinfo=UTC)
    features = pd.DataFrame({"x": np.arange(60, dtype=float)})
    model = train_model(
        features,
        np.full(60, 120.0),
        (0.1, 0.5, 0.9),
        {"n_estimators": 20, "min_child_samples": 3},
    )
    one_feature = pd.DataFrame({"x": [10.0]})
    low, median, high = predict_model(model, one_feature)

    prediction = predict_stage2(
        scheduled,
        60,
        2,
        {2: [-120, 120]},
        "fresh",
        0,
        120,
        30,
        14,
        True,
        model,
        one_feature,
        residual_to_baseline=True,
    )

    assert prediction.eta_source == "model"
    assert prediction.p10 == scheduled + timedelta(seconds=60 + float(low[0]))
    assert prediction.p50 == scheduled + timedelta(seconds=60 + float(median[0]))
    assert prediction.p90 == scheduled + timedelta(seconds=60 + float(high[0]))
