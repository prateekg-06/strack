"""Shared data contracts for the Bug pipeline."""

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

DataState = Literal["fresh", "stale", "suspect", "offline"]
Action = Literal["none", "heads_up", "delay_alert", "status_unknown", "escalate"]
ChildStatus = Literal["waiting", "boarded", "on_bus", "dropped", "unknown"]
Mode = Literal["morning_pickup", "afternoon_dropoff"]
ReasonSource = Literal["auto", "confirmed", "none"]
EtaSource = Literal["model", "baseline", "none"]
Language = Literal["en", "hi"]


def require_utc(value: datetime | None, field_name: str) -> datetime | None:
    """Require a timezone-aware datetime and normalize it to UTC."""

    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware (UTC)")
    return value.astimezone(UTC)


@dataclass
class Ping:
    """A GPS ping received from a bus."""

    bus_id: str
    ts: datetime
    lat: float
    lon: float
    speed_kmh: float
    heading: float
    accuracy_m: float

    def __post_init__(self) -> None:
        """Validate numeric ranges and normalize the ping timestamp to UTC."""

        utc_ts = require_utc(self.ts, "Ping.ts")
        if utc_ts is None:
            raise ValueError("Ping.ts must be timezone-aware (UTC)")
        self.ts = utc_ts

        for field_name in ("lat", "lon", "speed_kmh", "heading", "accuracy_m"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not math.isfinite(value):
                raise ValueError(f"Ping.{field_name} must be a finite number")

        if not (-90.0 <= self.lat <= 90.0):
            raise ValueError("Ping.lat must be between -90 and 90")
        if not (-180.0 <= self.lon <= 180.0):
            raise ValueError("Ping.lon must be between -180 and 180")
        if self.speed_kmh < 0.0:
            raise ValueError("Ping.speed_kmh must be non-negative")
        if self.accuracy_m < 0.0:
            raise ValueError("Ping.accuracy_m must be non-negative")


@dataclass
class StatusRecord:
    """One shared status record for a bus and stop."""

    bus_id: str
    stop_id: str
    mode: Mode
    ts: datetime
    scheduled_arrival: datetime
    current_delay_s: int | None
    offline_s: int | None
    last_ping_ts: datetime | None
    location: tuple[float, float] | None
    data_state: DataState
    signals: list[str]
    eta_p10: datetime | None
    eta_p50: datetime | None
    eta_p90: datetime | None
    eta_source: EtaSource
    window_start: datetime
    window_end: datetime
    p_late: float | None
    child_status: ChildStatus
    action: Action
    next_update_ts: datetime | None
    reason_code: str | None
    reason_source: ReasonSource
    message: str | None

    def __post_init__(self) -> None:
        """Validate and normalize every datetime in the shared contract."""

        datetime_fields = (
            "ts",
            "scheduled_arrival",
            "last_ping_ts",
            "eta_p10",
            "eta_p50",
            "eta_p90",
            "window_start",
            "window_end",
            "next_update_ts",
        )
        for field_name in datetime_fields:
            value = getattr(self, field_name)
            normalized = require_utc(value, f"StatusRecord.{field_name}")
            setattr(self, field_name, normalized)

        if self.ts is None:
            raise ValueError("StatusRecord.ts must be timezone-aware (UTC)")
        if self.scheduled_arrival is None:
            raise ValueError("StatusRecord.scheduled_arrival must be timezone-aware (UTC)")
        if self.window_start is None:
            raise ValueError("StatusRecord.window_start must be timezone-aware (UTC)")
        if self.window_end is None:
            raise ValueError("StatusRecord.window_end must be timezone-aware (UTC)")

        if self.window_start > self.window_end:
            raise ValueError("StatusRecord.window_start must be <= window_end")

        etas = (self.eta_p10, self.eta_p50, self.eta_p90)
        if any(eta is not None for eta in etas) and not all(eta is not None for eta in etas):
            raise ValueError("StatusRecord eta_p10, eta_p50, eta_p90 must all be set or all None")
        if self.eta_p10 is not None and self.eta_p50 is not None and self.eta_p90 is not None:
            if not (self.eta_p10 <= self.eta_p50 <= self.eta_p90):
                raise ValueError("StatusRecord ETAs must satisfy eta_p10 <= eta_p50 <= eta_p90")

        if self.p_late is not None:
            if isinstance(self.p_late, bool) or not math.isfinite(self.p_late):
                raise ValueError("StatusRecord.p_late must be a finite number")
            if not (0.0 <= self.p_late <= 1.0):
                raise ValueError("StatusRecord.p_late must be between 0 and 1")

        if self.offline_s is not None and self.offline_s < 0:
            raise ValueError("StatusRecord.offline_s must be non-negative")


@dataclass
class AlertHistory:
    """In-memory alert history keyed by bus and stop."""

    entries: dict[tuple[str, str], list[tuple[Action, datetime]]] = field(default_factory=dict)

    def record_alert(
        self,
        bus_id: str,
        stop_id: str,
        action: Action,
        timestamp: datetime,
    ) -> None:
        """Record an alert for a bus-stop pair."""

        utc_timestamp = require_utc(timestamp, "timestamp")
        if utc_timestamp is None:
            raise ValueError("AlertHistory timestamp must be timezone-aware (UTC)")
        key = (bus_id, stop_id)
        self.entries.setdefault(key, []).append((action, utc_timestamp))

    def get_last_alert_time(
        self,
        bus_id: str,
        stop_id: str,
        action: Action | None = None,
    ) -> datetime | None:
        """Return the latest alert timestamp for a bus-stop pair, optionally filtered by action."""

        entries = self.entries.get((bus_id, stop_id), [])
        matching = [
            ts for entry_action, ts in entries if action is None or entry_action == action
        ]
        return max(matching) if matching else None


@dataclass
class ExternalContext:
    """External inputs used when explaining an alert."""

    weather_code: int | None
    traffic_flag: bool
    human_note: str | None
    observed_segment_speed_kmh: float | None = None
    train_median_segment_speed_kmh: float | None = None
    recent_speeds_kmh: tuple[float, ...] = ()


@dataclass
class ParentContext:
    """Minimal parent-facing context."""

    child_id: str
    stop_id: str
    language: Language
