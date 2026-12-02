"""Shared data contracts for the Bug pipeline."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


DataState = Literal["fresh", "stale", "suspect", "offline"]
Action = Literal["none", "heads_up", "delay_alert", "status_unknown", "escalate"]
ChildStatus = Literal["waiting", "boarded", "on_bus", "dropped", "unknown"]
Mode = Literal["morning_pickup", "afternoon_dropoff"]
ReasonSource = Literal["auto", "confirmed", "none"]
EtaSource = Literal["model", "baseline", "none"]
Language = Literal["en", "hi"]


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


@dataclass
class AlertHistory:
    """In-memory alert history keyed by bus and stop."""

    entries: dict[tuple[str, str], list[tuple[Action, datetime]]] = field(default_factory=dict)


@dataclass
class ExternalContext:
    """External inputs used when explaining an alert."""

    weather_code: int | None
    traffic_flag: bool
    human_note: str | None


@dataclass
class ParentContext:
    """Minimal parent-facing context."""

    child_id: str
    stop_id: str
    language: Language
