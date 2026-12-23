"""Stage 4: rule-based reason explanation."""

import re
from collections.abc import Sequence
from dataclasses import replace

from bug.config import BugConfig
from bug.schema import Action, ExternalContext, ReasonSource, StatusRecord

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


def _speed_dropped_before_silence(speeds: tuple[float, ...], min_drop_kmh: float) -> bool:
    return len(speeds) >= 2 and (speeds[-2] - speeds[-1]) >= min_drop_kmh


def explain(
    record: StatusRecord,
    signals: Sequence[str],
    external_context: ExternalContext,
    cfg: BugConfig,
) -> StatusRecord:
    """Return a new record with a safe reason using signals and supplied context.

    Human notes override automatic rules. Rule priority is breakdown (safety),
    long stop, off-route, low speed (<= configured ratio of train median) with
    weather/traffic context, then unknown. Missing speed or history inputs disable
    only the rule that needs them. Input ``record`` is never mutated.
    """
    reason_code: str
    reason_source: ReasonSource
    if external_context.human_note and external_context.human_note.strip():
        reason_code = _confirmed_note_code(external_context.human_note)
        reason_source = "confirmed"
    else:
        reason_source = "auto"
        observed = external_context.observed_segment_speed_kmh
        median = external_context.train_median_segment_speed_kmh
        if record.data_state == "offline" and _speed_dropped_before_silence(
            external_context.recent_speeds_kmh,
            cfg.stage4.breakdown_min_speed_drop_kmh,
        ):
            reason_code = "breakdown_suspected"
        elif "long_stop" in signals:
            reason_code = "long_stop"
        elif "off_route" in signals:
            reason_code = "route_change"
        elif (
            observed is not None
            and median is not None
            and median > 0.0
            and observed <= median * cfg.stage4.traffic_speed_ratio_max
            and (
                external_context.traffic_flag
                or external_context.weather_code not in (None, 0)
            )
        ):
            reason_code = "traffic"
        else:
            reason_code = "unknown"

    action: Action = "escalate" if reason_code in cfg.stage4.safety_reasons else record.action
    return replace(
        record,
        signals=list(signals),
        reason_code=reason_code,
        reason_source=reason_source,
        action=action,
    )
