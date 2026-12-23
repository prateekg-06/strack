"""Table-driven edge and threshold tests for Stage 1 trust assessment."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from bug.config import load_config
from bug.schema import Ping
from bug.stage1_trust import assess

ROOT = Path(__file__).resolve().parents[1]
CFG = load_config(ROOT / "config" / "bug_config.yaml")
START = datetime(2025, 1, 1, tzinfo=UTC)
ORIGIN = (12.0, 77.0)


def _ping(
    seconds: int,
    point: tuple[float, float] = ORIGIN,
    speed_kmh: float = 20.0,
) -> Ping:
    return Ping("bus", START + timedelta(seconds=seconds), *point, speed_kmh, 0.0, 5.0)


def _latitude_offset(meters: float) -> float:
    return meters / 6_371_000 * 180 / 3.141592653589793


@pytest.mark.parametrize(
    ("age_s", "expected_state", "has_stale", "has_offline"),
    [
        (0, "fresh", False, False),
        (CFG.stage1.stale_after_s - 1, "fresh", False, False),
        (CFG.stage1.stale_after_s, "stale", True, False),
        (CFG.stage1.offline_after_s - 1, "stale", True, False),
        (CFG.stage1.offline_after_s, "offline", True, True),
    ],
)
def test_silence_boundaries(
    age_s: int,
    expected_state: str,
    has_stale: bool,
    has_offline: bool,
) -> None:
    result = assess([_ping(0)], [ORIGIN], [ORIGIN], START + timedelta(seconds=age_s), CFG)

    assert result.data_state == expected_state
    assert result.offline_s == age_s
    assert ("stale" in result.signals) is has_stale
    assert ("offline" in result.signals) is has_offline
    if expected_state == "offline":
        assert result.location is None


def test_empty_input_is_offline_with_no_elapsed_time() -> None:
    result = assess([], [ORIGIN], [ORIGIN], START, CFG)

    assert (result.data_state, result.location, result.signals) == ("offline", None, ["offline"])
    assert result.offline_s is None
    assert result.last_ping_ts is None


@pytest.mark.parametrize(
    ("speed", "expected_state"),
    [(CFG.stage1.max_speed_kmh, "fresh"), (CFG.stage1.max_speed_kmh + 0.01, "suspect")],
)
def test_speed_threshold(speed: float, expected_state: str) -> None:
    result = assess([_ping(0, speed_kmh=speed)], [ORIGIN], [ORIGIN], START, CFG)

    assert result.data_state == expected_state
    assert ("jump" in result.signals) is (expected_state == "suspect")
    assert ("off_route" in result.signals) is False


@pytest.mark.parametrize(
    ("distance_m", "is_jump"),
    [
        (CFG.stage1.max_jump_m - 0.01, False),
        (CFG.stage1.max_jump_m, False),
        (CFG.stage1.max_jump_m + 0.01, True),
    ],
)
def test_jump_distance_threshold(distance_m: float, is_jump: bool) -> None:
    pings = [_ping(0), _ping(10, (ORIGIN[0] + _latitude_offset(distance_m), ORIGIN[1]))]
    result = assess(pings, [], [], START + timedelta(seconds=10), CFG)

    assert ("jump" in result.signals) is is_jump
    assert result.data_state == ("suspect" if is_jump else "fresh")


def test_1848_meter_gap_over_580_seconds_is_not_a_jump() -> None:
    pings = [
        _ping(0),
        _ping(580, (ORIGIN[0] + _latitude_offset(1848), ORIGIN[1])),
    ]

    result = assess(pings, [], [], START + timedelta(seconds=580), CFG)

    assert "jump" not in result.signals
    assert result.data_state == "fresh"


def test_1848_meter_gap_over_10_seconds_is_a_jump() -> None:
    pings = [
        _ping(0),
        _ping(10, (ORIGIN[0] + _latitude_offset(1848), ORIGIN[1])),
    ]

    result = assess(pings, [], [], START + timedelta(seconds=10), CFG)

    assert "jump" in result.signals
    assert result.data_state == "suspect"


def test_jump_distance_exactly_at_threshold_is_not_a_jump() -> None:
    pings = [
        _ping(0),
        _ping(
            10,
            (ORIGIN[0] + _latitude_offset(CFG.stage1.max_jump_m), ORIGIN[1]),
        ),
    ]

    result = assess(pings, [], [], START + timedelta(seconds=10), CFG)

    assert "jump" not in result.signals


def test_duplicate_timestamps_do_not_divide_by_zero_for_jump_check() -> None:
    pings = [
        _ping(0),
        _ping(0, (ORIGIN[0] + _latitude_offset(CFG.stage1.max_jump_m + 1), ORIGIN[1])),
    ]

    result = assess(pings, [], [], START, CFG)

    assert "jump" not in result.signals
    assert result.data_state == "fresh"


@pytest.mark.parametrize(
    ("distance_m", "is_off_route"),
    [
        (CFG.stage1.off_route_m - 0.01, False),
        (CFG.stage1.off_route_m, False),
        (CFG.stage1.off_route_m + 0.01, True),
    ],
)
def test_off_route_distance_threshold(distance_m: float, is_off_route: bool) -> None:
    location = (ORIGIN[0] + _latitude_offset(distance_m), ORIGIN[1])
    result = assess([_ping(0, location)], [ORIGIN], [], START, CFG)

    assert ("off_route" in result.signals) is is_off_route
    assert result.data_state == ("suspect" if is_off_route else "fresh")
    if is_off_route:
        assert result.location is None


@pytest.mark.parametrize(
    ("duration_s", "has_long_stop"),
    [(CFG.stage1.long_stop_s - 1, False), (CFG.stage1.long_stop_s, True)],
)
def test_long_stop_threshold(duration_s: int, has_long_stop: bool) -> None:
    away = (ORIGIN[0] + _latitude_offset(CFG.stage1.off_route_m + 10), ORIGIN[1])
    result = assess(
        [_ping(0, away, 0), _ping(duration_s, away, 0)],
        [away],
        [ORIGIN],
        START + timedelta(seconds=duration_s),
        CFG,
    )

    assert ("long_stop" in result.signals) is has_long_stop


def test_duplicate_and_out_of_order_timestamps_are_processed_stably() -> None:
    pings = [
        _ping(20, (ORIGIN[0] + _latitude_offset(100), ORIGIN[1])),
        _ping(0),
        _ping(0),
    ]
    result = assess(pings, [], [], START + timedelta(seconds=20), CFG)

    assert result.data_state == "fresh"
    assert result.location == (pings[0].lat, pings[0].lon)
    assert result.last_ping_ts == START + timedelta(seconds=20)
    assert result.offline_s == 0


def test_timezone_aware_inputs_are_normalized_to_utc() -> None:
    local_ping = Ping(
        "bus",
        START.astimezone(timezone(timedelta(hours=5, minutes=30))),
        *ORIGIN,
        0,
        0,
        5,
    )
    local_now = (START + timedelta(seconds=5)).astimezone(timezone(timedelta(hours=5, minutes=30)))
    result = assess([local_ping], [ORIGIN], [], local_now, CFG)

    assert result.last_ping_ts == START
    assert result.last_ping_ts.tzinfo == UTC
    assert result.offline_s == 5


def test_naive_now_or_ping_timestamp_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        assess([_ping(0)], [], [], datetime(2025, 1, 1), CFG)

    malformed = _ping(0)
    malformed.ts = datetime(2025, 1, 1)
    with pytest.raises(ValueError, match="timezone-aware"):
        assess([malformed], [], [], START, CFG)


def test_fresh_trailing_stationarity_does_not_make_bus_late_or_suspect() -> None:
    away = (ORIGIN[0] + _latitude_offset(CFG.stage1.off_route_m + 50), ORIGIN[1])
    result = assess(
        [_ping(0, away, 0), _ping(CFG.stage1.long_stop_s, away, 0)],
        [away],
        [ORIGIN],
        START + timedelta(seconds=CFG.stage1.long_stop_s),
        CFG,
    )

    assert result.data_state == "fresh"
    assert result.signals == ["long_stop"]


def test_future_pings_are_ignored_and_cannot_produce_negative_offline_s() -> None:
    future_only = assess([_ping(30)], [ORIGIN], [ORIGIN], START, CFG)
    assert future_only.data_state == "offline"
    assert future_only.offline_s is None

    mixed = assess([_ping(0), _ping(30)], [ORIGIN], [ORIGIN], START + timedelta(seconds=10), CFG)
    assert mixed.data_state == "fresh"
    assert mixed.offline_s == 10
    assert mixed.last_ping_ts == START


def test_duplicate_timestamp_does_not_mask_jump_from_previous_ping() -> None:
    jumped = (ORIGIN[0] + _latitude_offset(CFG.stage1.max_jump_m + 50), ORIGIN[1])
    pings = [_ping(0), _ping(10, jumped), _ping(10, jumped)]

    result = assess(pings, [], [], START + timedelta(seconds=10), CFG)

    assert "jump" in result.signals
    assert result.data_state == "suspect"
