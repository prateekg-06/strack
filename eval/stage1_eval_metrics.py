"""Trial aggregation, confidence intervals, and clean-sample evaluation."""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Sequence
from datetime import timedelta

import numpy as np

from bug.config import BugConfig
from bug.schema import DataState
from bug.stage1_trust import assess
from eval.stage1_eval_data import (
    CLEAN_SAMPLE_COUNT,
    FAULT_NAMES,
    MAGNITUDES,
    TRIALS_PER_FAULT,
    FaultName,
    RunData,
)
from eval.stage1_eval_injection import (
    FaultOutcome,
    Stage1Observation,
    capture_observation,
    evaluate_fault_case,
)

CLEAR_ABOVE_RATIO = 1.3
CLEAR_BELOW_RATIO = 0.7
OFF_ROUTE_FN_SAMPLES = 10
RATIO_BUCKETS = ("<0.7", "0.7-0.9", "0.9-1.0", "1.0-1.1", "1.1-1.3", ">=1.3")


class Counts:
    """Binary classification counts for one injected fault type."""

    def __init__(self) -> None:
        self.true_positive = 0
        self.false_positive = 0
        self.true_negative = 0
        self.false_negative = 0
        self.clear_positive_detected = 0
        self.clear_positive_total = 0
        self.clear_negative_detected = 0
        self.clear_negative_total = 0

    def add(self, outcome: FaultOutcome) -> None:
        """Add one labeled evaluation case."""
        if outcome.positive and outcome.detected:
            self.true_positive += 1
        elif outcome.positive:
            self.false_negative += 1
        elif outcome.detected:
            self.false_positive += 1
        else:
            self.true_negative += 1
        if outcome.positive and outcome.magnitude_ratio >= CLEAR_ABOVE_RATIO:
            self.clear_positive_total += 1
            self.clear_positive_detected += outcome.detected
        if not outcome.positive and outcome.magnitude_ratio <= CLEAR_BELOW_RATIO:
            self.clear_negative_total += 1
            self.clear_negative_detected += outcome.detected


def rng_for(seed: int, stream_name: str) -> np.random.Generator:
    """Derive a deterministic, independent stream from seed and stream name."""
    digest = hashlib.sha256(f"{seed}:{stream_name}".encode()).digest()
    stream_seed = int.from_bytes(digest[:8], byteorder="big")
    return np.random.default_rng(stream_seed)


def wilson_interval(
    successes: int, total: int, z_score: float = 1.96
) -> tuple[float, float] | None:
    """Return a two-sided Wilson score interval, or None when no cases exist."""
    if total == 0:
        return None
    if not 0 <= successes <= total:
        raise ValueError("successes must be between zero and total")
    proportion = successes / total
    z_squared = z_score * z_score
    denominator = 1 + z_squared / total
    center = (proportion + z_squared / (2 * total)) / denominator
    margin = (
        z_score
        * math.sqrt(proportion * (1 - proportion) / total + z_squared / (4 * total**2))
        / denominator
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def run_fault_trials(
    runs: Sequence[RunData],
    candidates: Sequence[tuple[int, int]],
    cfg: BugConfig,
    seed: int,
) -> tuple[dict[FaultName, Counts], dict[FaultName, list[FaultOutcome]]]:
    """Run 400 randomized fault/control cases per fault type."""
    metrics = {fault: Counts() for fault in FAULT_NAMES}
    outcomes_by_fault: dict[FaultName, list[FaultOutcome]] = {
        fault: [] for fault in FAULT_NAMES
    }
    repetitions = TRIALS_PER_FAULT // len(MAGNITUDES)
    if repetitions * len(MAGNITUDES) != TRIALS_PER_FAULT:
        raise ValueError("Trial count must be divisible by the number of magnitude bands")
    schedule = np.repeat(np.asarray(MAGNITUDES, dtype=float), repetitions)

    for fault in FAULT_NAMES:
        rng = rng_for(seed, fault)
        for nominal_magnitude in rng.permutation(schedule):
            run_index, position = candidates[int(rng.integers(len(candidates)))]
            outcome = evaluate_fault_case(
                fault, runs[run_index], position, float(nominal_magnitude), cfg, rng
            )
            metrics[fault].add(outcome)
            outcomes_by_fault[fault].append(outcome)
    return metrics, outcomes_by_fault


def run_clean_trials(
    runs: Sequence[RunData],
    candidates: Sequence[tuple[int, int]],
    cfg: BugConfig,
    rng: np.random.Generator,
) -> tuple[Counter[DataState], list[Stage1Observation]]:
    """Measure state outputs on sampled simulator pings without eval injections."""
    counts: Counter[DataState] = Counter()
    suspect_observations: list[Stage1Observation] = []
    for _ in range(CLEAN_SAMPLE_COUNT):
        run_index, position = candidates[int(rng.integers(len(candidates)))]
        run = runs[run_index]
        prefix = run.pings[: position + 1]
        result = assess(prefix, run.route, run.stops, prefix[-1].ts + timedelta(seconds=1), cfg)
        counts[result.data_state] += 1
        if result.data_state == "suspect":
            suspect_observations.append(
                capture_observation(
                    prefix,
                    run.route,
                    prefix[-1].ts + timedelta(seconds=1),
                    cfg,
                    result.data_state,
                    result.signals,
                )
            )
    return counts, suspect_observations


def build_confusion_matrix(
    metrics: dict[FaultName, Counts],
    clean_counts: Counter[DataState],
) -> Counter[tuple[DataState, DataState]]:
    """Build detector-attributed state confusion counts that reconcile with fault metrics.

    Injected cases use the detector for their fault type: a detected fault maps to
    its corresponding state, otherwise to fresh. Clean cases retain Stage 1's
    actual output state.
    """
    targets: dict[FaultName, DataState] = {
        "stale_gap": "stale",
        "jump": "suspect",
        "off_route": "suspect",
        "offline": "offline",
    }
    matrix: Counter[tuple[DataState, DataState]] = Counter()
    for fault, counts in metrics.items():
        target_state = targets[fault]
        matrix[(target_state, target_state)] += counts.true_positive
        matrix[(target_state, "fresh")] += counts.false_negative
        matrix[("fresh", target_state)] += counts.false_positive
        matrix[("fresh", "fresh")] += counts.true_negative
    for predicted_state, count in clean_counts.items():
        matrix[("fresh", predicted_state)] += count
    return matrix


def build_raw_confusion_matrix(
    outcomes_by_fault: dict[FaultName, list[FaultOutcome]],
    clean_counts: Counter[DataState],
) -> Counter[tuple[DataState, DataState]]:
    """Build end-to-end confusion counts against states implied by injected quantities."""
    targets: dict[FaultName, DataState] = {
        "stale_gap": "stale",
        "jump": "suspect",
        "off_route": "suspect",
        "offline": "offline",
    }
    matrix: Counter[tuple[DataState, DataState]] = Counter()
    for fault, outcomes in outcomes_by_fault.items():
        for outcome in outcomes:
            expected = outcome.expected_state
            if expected is None:
                expected = targets[fault] if outcome.positive else "fresh"
            matrix[(expected, outcome.predicted_state)] += 1
    for predicted_state, count in clean_counts.items():
        matrix[("fresh", predicted_state)] += count
    return matrix


def ratio_bucket(ratio: float) -> str:
    """Return the requested half-open injected-magnitude ratio bucket."""
    if ratio < 0.7:
        return "<0.7"
    if ratio < 0.9:
        return "0.7-0.9"
    if ratio < 1.0:
        return "0.9-1.0"
    if ratio < 1.1:
        return "1.0-1.1"
    if ratio < 1.3:
        return "1.1-1.3"
    return ">=1.3"


def format_interval(interval: tuple[float, float] | None) -> str:
    """Format a Wilson interval as a decimal range."""
    if interval is None:
        return "n/a"
    return f"{interval[0]:.3f}-{interval[1]:.3f}"


def rate(successes: int, total: int) -> str:
    """Format a rate or an explicit unavailable marker."""
    return f"{successes / total:.3f}" if total else "n/a"
