"""LightGBM quantile ETA model and safe Stage 2 prediction fallback."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from bug.schema import DataState, require_utc
from bug.stage2_predict.baseline import BaselinePrediction, predict_baseline


@dataclass(frozen=True)
class QuantileModel:
    """Three fitted quantile estimators and their training configuration."""

    quantiles: tuple[float, ...]
    estimators: tuple[lgb.LGBMRegressor, ...]
    feature_names: tuple[str, ...]
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class Stage2Prediction:
    """An ETA range, source, and optional reason for baseline fallback."""

    p10: datetime | None
    p50: datetime | None
    p90: datetime | None
    eta_source: str
    fallback_reason: str | None = None


def train_model(
    features: object,
    targets: Iterable[float],
    quantiles: Iterable[float],
    parameters: Mapping[str, Any] | None = None,
) -> QuantileModel:
    """Fit LightGBM quantile estimators against numeric target seconds.

    Inputs must contain finite targets and a non-empty feature matrix.
    Training or dependency errors are allowed to propagate to the caller.
    """
    matrix = _as_frame(features)
    target_values = np.asarray(list(targets), dtype=float)
    levels = tuple(float(value) for value in quantiles)
    if levels != (0.1, 0.5, 0.9):
        raise ValueError("Stage 2 requires quantiles (0.1, 0.5, 0.9)")
    if matrix.empty or len(target_values) != len(matrix):
        raise ValueError("features and targets must have the same non-zero row count")
    if not np.isfinite(target_values).all():
        raise ValueError("targets must be finite")

    settings: dict[str, Any] = {
        "n_estimators": 120,
        "learning_rate": 0.05,
        "num_leaves": 15,
        "min_child_samples": 20,
        "verbosity": -1,
        "n_jobs": 1,
        "random_state": 42,
        "deterministic": True,
        "force_col_wise": True,
    }
    if parameters:
        settings.update(parameters)
    estimators: list[lgb.LGBMRegressor] = []
    for level in levels:
        estimator = lgb.LGBMRegressor(
            objective="quantile",
            alpha=level,
            **settings,
        )
        estimator.fit(matrix, target_values)
        estimators.append(estimator)
    return QuantileModel(
        levels,
        tuple(estimators),
        tuple(str(name) for name in matrix.columns),
        settings,
    )


def predict_model(
    model: object, features: object
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Predict three monotonic quantile arrays from a fitted model bundle."""
    if not isinstance(model, QuantileModel):
        raise TypeError("model must be a fitted QuantileModel")
    if len(model.quantiles) != 3 or len(model.estimators) != 3:
        raise ValueError("prediction requires exactly three quantile estimators")
    matrix = _as_frame(features)
    if tuple(str(name) for name in matrix.columns) != model.feature_names:
        raise ValueError("prediction features must match the model training columns")
    predictions = np.column_stack(
        [estimator.predict(matrix) for estimator in model.estimators]
    )
    ordered = np.maximum.accumulate(predictions, axis=1)
    return ordered[:, 0], ordered[:, 1], ordered[:, 2]


def predict_stage2(
    scheduled_arrival: datetime,
    current_delay_s: int | None,
    stops_remaining: int,
    train_errors: Iterable[int] | Mapping[int, Iterable[int]],
    data_state: DataState,
    stale_s: int,
    stale_after_s: int,
    history_days: int,
    min_history_days: int,
    use_model: bool,
    model: object | None,
    features: object | None,
    residual_to_baseline: bool = False,
) -> Stage2Prediction:
    """Predict model ETAs when eligible; otherwise return the baseline safely.

    Suspect/offline data returns no ETA. Stale data always uses the widened
    baseline. Model prediction failures are reported in ``fallback_reason`` and
    return the current-delay baseline.
    """
    baseline = predict_baseline(
        scheduled_arrival,
        current_delay_s,
        stops_remaining,
        train_errors,
        data_state,
        stale_s,
        stale_after_s,
    )
    if baseline.eta_source == "none":
        return Stage2Prediction(None, None, None, "none", "no_usable_data")
    if data_state != "fresh":
        return _from_baseline(baseline, "data_not_fresh")
    if history_days < min_history_days:
        return _from_baseline(baseline, "insufficient_history")
    if not use_model:
        return _from_baseline(baseline, "model_disabled")
    if model is None or features is None:
        return _from_baseline(baseline, "model_or_features_missing")
    try:
        low, median, high = predict_model(model, features)
        base_eta = baseline.p50 if residual_to_baseline else require_utc(
            scheduled_arrival, "scheduled_arrival"
        )
        if base_eta is None:
            raise ValueError("model prediction requires a usable baseline or schedule")
        p10, p50, p90 = (
            base_eta + timedelta(seconds=float(value[0]))
            for value in (low, median, high)
        )
    except Exception as error:
        return _from_baseline(baseline, f"model_error: {type(error).__name__}")
    return Stage2Prediction(p10, p50, p90, "model")


def _from_baseline(
    baseline: BaselinePrediction, reason: str
) -> Stage2Prediction:
    return Stage2Prediction(
        baseline.p10,
        baseline.p50,
        baseline.p90,
        baseline.eta_source,
        reason,
    )


def _as_frame(features: object) -> pd.DataFrame:
    if isinstance(features, pd.DataFrame):
        frame = features.copy()
    else:
        array = np.asarray(features, dtype=float)
        if array.ndim == 1:
            array = array.reshape(1, -1)
        if array.ndim != 2:
            raise ValueError("features must be a 2D matrix or DataFrame")
        frame = pd.DataFrame(array)
    if frame.empty or frame.shape[1] == 0:
        raise ValueError("features must be non-empty")
    if not all(pd.api.types.is_numeric_dtype(dtype) for dtype in frame.dtypes):
        raise ValueError("features must be numeric")
    return frame
