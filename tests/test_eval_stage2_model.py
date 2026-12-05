"""Tests for validation-only Stage 2 split-conformal calibration."""

from datetime import UTC, datetime, timedelta

from eval.eval_stage2_model import _apply_conformal_offset, _conformal_offset


def test_conformal_offset_uses_finite_sample_validation_quantile() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    validation_rows = [
        {
            "actual": start + timedelta(seconds=score),
            "p10": start,
            "p50": start,
            "p90": start,
        }
        for score in range(9)
    ]

    adjustment = _conformal_offset(validation_rows, 0.8)
    calibrated = _apply_conformal_offset(validation_rows, adjustment)

    assert adjustment == 7
    assert all(row["p10"] <= row["p50"] <= row["p90"] for row in calibrated)
    assert calibrated[0]["p10"] == start - timedelta(seconds=7)
    assert calibrated[-1]["p90"] == start + timedelta(seconds=7)
