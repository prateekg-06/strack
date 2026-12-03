"""Tests for held-out Stage 1 evaluation helpers."""

from datetime import date, timedelta

import pytest

from eval.stage1_eval_data import select_test_days
from eval.stage1_eval_injection import nominal_positive
from eval.stage1_eval_metrics import wilson_interval


def test_test_split_uses_chronological_final_fraction() -> None:
    days = [date(2025, 1, 1) + timedelta(days=index) for index in range(60)]

    assert select_test_days(days) == days[-12:]


def test_test_split_deduplicates_and_sorts_days() -> None:
    first = date(2025, 1, 1)
    second = first + timedelta(days=1)

    assert select_test_days([second, first, second], test_fraction=0.5) == [second]


@pytest.mark.parametrize(
    ("magnitude", "expected_positive"),
    [(1.5, True), (1.1, True), (0.9, False), (0.5, False)],
)
def test_below_threshold_cases_are_labeled_negative(
    magnitude: float, expected_positive: bool
) -> None:
    assert nominal_positive(magnitude) is expected_positive


def test_wilson_interval_has_expected_boundary_behavior() -> None:
    assert wilson_interval(0, 0) is None
    interval = wilson_interval(10, 10)

    assert interval is not None
    assert interval[0] < 1.0
    assert interval[1] == 1.0


def test_wilson_interval_rejects_invalid_counts() -> None:
    with pytest.raises(ValueError, match="between zero and total"):
        wilson_interval(2, 1)
