"""LightGBM quantile ETA model."""

from collections.abc import Iterable


def train_model(
    features: object,
    targets: Iterable[float],
    quantiles: Iterable[float],
) -> object:
    """Train quantile models and return a model bundle."""
    ...


def predict_model(model: object, features: object) -> tuple[object, object, object]:
    """Predict p10, p50, and p90 values in monotonic order."""
    ...
