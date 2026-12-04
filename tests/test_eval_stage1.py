"""Tests for held-out Stage 1 evaluation helpers."""

from collections import Counter
from datetime import date, timedelta

import pytest

from eval.stage1_eval_data import select_test_days
from eval.stage1_eval_injection import FaultOutcome, is_positive_magnitude
from eval.stage1_eval_metrics import (
    Counts,
    build_confusion_matrix,
    build_raw_confusion_matrix,
    ratio_bucket,
    rng_for,
    wilson_interval,
)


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
    assert is_positive_magnitude(magnitude) is expected_positive


def test_actual_threshold_boundary_is_a_positive_fault() -> None:
    assert is_positive_magnitude(1.0)
    assert not is_positive_magnitude(0.999)


def test_counts_use_actual_ratio_for_clear_case_metrics() -> None:
    counts = Counts()
    counts.add(FaultOutcome(True, True, 1.4, "suspect"))
    counts.add(FaultOutcome(False, True, 0.6, "suspect"))
    counts.add(FaultOutcome(False, False, 0.8, "fresh"))

    assert counts.clear_positive_total == 1
    assert counts.clear_positive_detected == 1
    assert counts.clear_negative_total == 1
    assert counts.clear_negative_detected == 1


def test_wilson_interval_has_expected_boundary_behavior() -> None:
    assert wilson_interval(0, 0) is None
    interval = wilson_interval(10, 10)

    assert interval is not None
    assert interval[0] < 1.0
    assert interval[1] == 1.0


def test_wilson_interval_rejects_invalid_counts() -> None:
    with pytest.raises(ValueError, match="between zero and total"):
        wilson_interval(2, 1)


def test_confusion_matrix_reconciles_with_per_fault_counts() -> None:
    metrics = {
        "stale_gap": Counts(),
        "jump": Counts(),
        "off_route": Counts(),
        "offline": Counts(),
    }
    fixtures = {
        "stale_gap": (3, 1, 2, 4),
        "jump": (5, 2, 3, 1),
        "off_route": (7, 3, 2, 2),
        "offline": (4, 1, 1, 4),
    }
    for fault, counts in metrics.items():
        tp, fp, fn, tn = fixtures[fault]
        counts.true_positive = tp
        counts.false_positive = fp
        counts.false_negative = fn
        counts.true_negative = tn

    clean = {"fresh": 20, "stale": 2, "suspect": 3, "offline": 1}
    matrix = build_confusion_matrix(metrics, clean)
    expected_cases = sum(sum(values) for values in fixtures.values()) + sum(clean.values())

    assert sum(matrix.values()) == expected_cases
    assert matrix[("fresh", "stale")] == fixtures["stale_gap"][1] + clean["stale"]
    assert matrix[("fresh", "offline")] == fixtures["offline"][1] + clean["offline"]
    assert matrix[("fresh", "suspect")] == (
        fixtures["jump"][1] + fixtures["off_route"][1] + clean["suspect"]
    )
    assert matrix[("suspect", "suspect")] == fixtures["jump"][0] + fixtures["off_route"][0]
    assert sum(matrix[("fresh", state)] for state in ("stale", "suspect", "offline")) == (
        sum(values[1] for values in fixtures.values())
        + clean["stale"]
        + clean["suspect"]
        + clean["offline"]
    )
    assert matrix[("fresh", "fresh")] == (
        sum(values[3] for values in fixtures.values()) + clean["fresh"]
    )
    assert matrix[("stale", "fresh")] == fixtures["stale_gap"][2]
    assert matrix[("offline", "fresh")] == fixtures["offline"][2]


def test_fault_rng_streams_are_independent_and_repeatable() -> None:
    first = rng_for(42, "stale_gap").random(4)
    again = rng_for(42, "stale_gap").random(4)
    other_fault = rng_for(42, "jump").random(4)

    assert (first == again).all()
    assert not (first == other_fault).all()


def test_raw_matrix_preserves_unrelated_stage1_suspect_output() -> None:
    outcomes = {
        "jump": [
            FaultOutcome(False, False, 0.6, "suspect"),
            FaultOutcome(True, True, 1.4, "suspect"),
        ]
    }
    matrix = build_raw_confusion_matrix(
        outcomes,
        Counter({"fresh": 2, "suspect": 1}),
    )

    assert matrix[("fresh", "suspect")] == 2
    assert matrix[("suspect", "suspect")] == 1
    assert sum(matrix.values()) == 5


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [
        (0.699, "<0.7"),
        (0.7, "0.7-0.9"),
        (0.9, "0.9-1.0"),
        (1.0, "1.0-1.1"),
        (1.1, "1.1-1.3"),
        (1.3, ">=1.3"),
    ],
)
def test_ratio_bucket_boundaries(ratio: float, expected: str) -> None:
    assert ratio_bucket(ratio) == expected
