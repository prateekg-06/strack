"""Pipeline and replay integration tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from bug import pipeline, pipeline_messages
from bug.config import load_config
from bug.demo import replay_timeline
from bug.demo_data import _train_segment_medians
from bug.schema import ExternalContext, ParentContext, Ping
from bug.stage5_communicate.templates import render_template

CFG = load_config("config/bug_config.yaml")
START = datetime(2025, 1, 1, 7, tzinfo=UTC)
ROUTE = [(12.0, 77.0), (12.0, 77.01)]
STOPS: list[dict[str, Any]] = [
    {
        "stop_id": "stop-1",
        "lat": 12.0,
        "lon": 77.0,
        "stop_sequence": 1,
        "scheduled_arrival": START,
        "mode": "morning_pickup",
    },
    {
        "stop_id": "stop-2",
        "lat": 12.0,
        "lon": 77.01,
        "stop_sequence": 2,
        "scheduled_arrival": START + timedelta(minutes=5),
        "mode": "morning_pickup",
    },
]
EXTERNAL = ExternalContext(weather_code=0, traffic_flag=False, human_note=None)
PARENT = ParentContext("child-1", "stop-2", "en")


def _pings(count: int = 2_000) -> list[Ping]:
    return [
        Ping(
            "route_001_morning_pickup",
            START + timedelta(seconds=index * 10),
            12.0,
            77.0,
            0.0,
            0.0,
            5.0,
        )
        for index in range(count)
    ]


def test_replay_with_injected_outage_reports_lost_signal_without_delay_claims() -> None:
    pings = _pings(181)
    outage = (
        START + timedelta(seconds=100),
        START + timedelta(seconds=900),
    )

    timeline = list(
        replay_timeline(
            pings,
            ROUTE,
            STOPS,
            EXTERNAL,
            CFG,
            "en",
            outage=outage,
        )
    )
    outage_records = [
        record
        for now, record in timeline
        if now >= outage[0] + timedelta(seconds=700) and now < outage[1]
    ]

    assert outage_records
    record = outage_records[0]
    message = record.message or ""
    assert record.action == "escalate"
    assert "We lost the bus signal, checking now." in message
    assert "The transport office has been alerted." in message
    assert not any(word in message.lower() for word in ("late", "delayed"))


def test_stage2_exception_falls_back_to_current_delay_baseline(monkeypatch: Any) -> None:
    def broken_stage2(*args: object, **kwargs: object) -> object:
        raise RuntimeError("simulated model failure")

    monkeypatch.setattr(pipeline, "predict_stage2", broken_stage2)
    result = pipeline.run(
        _pings(1),
        ROUTE,
        STOPS,
        "waiting",
        PARENT,
        EXTERNAL,
        START,
        CFG,
    )

    assert result.eta_source == "baseline"
    assert result.eta_p50 == STOPS[1]["scheduled_arrival"]


def test_verifier_rejection_uses_plain_template(monkeypatch: Any) -> None:
    real_template = render_template
    template_calls: list[dict[str, object]] = []

    def track_template(*args: object, **kwargs: object) -> str:
        if len(args) >= 2:
            template_calls.append(kwargs)
        return real_template(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(pipeline_messages, "render_template", track_template)
    monkeypatch.setattr(pipeline_messages, "verify", lambda _message, _record: False)
    result = pipeline.run(
        _pings(1),
        ROUTE,
        STOPS,
        "waiting",
        PARENT,
        EXTERNAL,
        START,
        CFG,
    )

    assert len(template_calls) == 2
    assert template_calls[-1].get("template_name") == "on_time"
    assert result.message == real_template(result, PARENT)


def test_pipeline_does_not_read_incident_parquet(monkeypatch: Any) -> None:
    def unexpected_parquet_read(path: object, *args: object, **kwargs: object) -> pd.DataFrame:
        raise AssertionError(f"pipeline must not load evaluation labels: {path}")

    monkeypatch.setattr(pd, "read_parquet", unexpected_parquet_read)

    result = pipeline.run(
        _pings(1),
        ROUTE,
        STOPS,
        "waiting",
        PARENT,
        EXTERNAL,
        START,
        CFG,
    )

    assert result.message


def test_demo_segment_medians_exclude_nontraining_days() -> None:
    arrivals = pd.DataFrame(
        {
            "date": ["2025-01-01", "2025-01-02"],
            "scheduled_arrival": [
                "2025-01-01T07:00:00Z",
                "2025-01-02T07:00:00Z",
            ],
        }
    )
    pings = pd.DataFrame(
        {
            "bus_id": ["route_001_morning_pickup", "route_001_morning_pickup"],
            "ts": ["2025-01-01T01:00:00Z", "2025-01-02T01:00:00Z"],
            "lat": [12.0, 12.0],
            "lon": [77.005, 77.005],
            "speed_kmh": [10.0, 900.0],
        }
    )
    routes = pd.DataFrame(
        {
            "route_id": ["route_001", "route_001"],
            "point_index": [0, 1],
            "lat": [12.0, 12.0],
            "lon": [77.0, 77.01],
        }
    )

    medians = _train_segment_medians(pings, arrivals, routes, CFG)

    assert medians == {"route_001:0": 10.0}
