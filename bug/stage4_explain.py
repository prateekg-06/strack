"""Stage 4: rule-based reason explanation."""

import re
from collections.abc import Sequence

from bug.config import BugConfig
from bug.schema import ExternalContext, StatusRecord

_NOTE_CODES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("breakdown_suspected", ("breakdown_suspected", "suspected breakdown")),
    ("route_change", ("route_change", "route change")),
    ("long_stop", ("long_stop", "long stop")),
    ("traffic", ("traffic",)),
    ("safety", ("safety", "safety concern")),
)


def _confirmed_note_code(note: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", note.casefold()).strip()
    for code, aliases in _NOTE_CODES:
        if any(normalized == alias.replace("_", " ") for alias in aliases):
            return code
    return note.strip()


def _speed_dropped_before_silence(speeds: tuple[float, ...]) -> bool:
    return len(speeds) >= 2 and speeds[-1] < speeds[-2]


def explain(
    record: StatusRecord,
    signals: Sequence[str],
    external_context: ExternalContext,
    cfg: BugConfig,
) -> StatusRecord:
    """Set a safe reason on ``record`` using signals and supplied context.

    Human notes override automatic rules. Rule priority is breakdown (safety),
    long stop, off-route, low speed with weather/traffic context, then unknown.
    Missing speed or history inputs disable only the rule that needs them.
    """
    record.signals = list(signals)
    if external_context.human_note and external_context.human_note.strip():
        record.reason_code = _confirmed_note_code(external_context.human_note)
        record.reason_source = "confirmed"
    else:
        record.reason_source = "auto"
        if (
            record.data_state == "offline"
            and _speed_dropped_before_silence(external_context.recent_speeds_kmh)
        ):
            record.reason_code = "breakdown_suspected"
        elif "long_stop" in signals:
            record.reason_code = "long_stop"
        elif "off_route" in signals:
            record.reason_code = "route_change"
        elif (
            external_context.observed_segment_speed_kmh is not None
            and external_context.train_median_segment_speed_kmh is not None
            and external_context.observed_segment_speed_kmh
            < external_context.train_median_segment_speed_kmh
            and (
                external_context.traffic_flag
                or external_context.weather_code not in (None, 0)
            )
        ):
            record.reason_code = "traffic"
        else:
            record.reason_code = "unknown"

    if record.reason_code in cfg.stage4.safety_reasons:
        record.action = "escalate"
    return record
