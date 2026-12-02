"""Stage 1: GPS trust assessment."""

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from bug.config import BugConfig
from bug.schema import DataState, Ping


@dataclass
class TrustResult:
    """The trusted location and data state produced by Stage 1."""

    location: tuple[float, float] | None
    data_state: DataState
    signals: list[str]


def assess(
    pings: Iterable[Ping],
    route: object,
    stops: object,
    now: datetime,
    cfg: BugConfig,
) -> TrustResult:
    """Assess GPS trust and return a location, data state, and signals."""
    ...
