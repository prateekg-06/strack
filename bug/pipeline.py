"""Safe orchestration for the five Bug pipeline stages."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import cast

from bug.config import BugConfig
from bug.pipeline_inputs import (
    Coordinate,
    StopRow,
    _coordinates,
    _last_passed_stop_index,
    _normalize_pings,
    _normalize_stops,
    _route_id,
    _stage4_context,
)
from bug.pipeline_messages import (
    _baseline_prediction,
    _eta_source,
    _message,
    _safe_record,
)
from bug.schema import (
    AlertHistory,
    ChildStatus,
    ExternalContext,
    Mode,
    ParentContext,
    Ping,
    StatusRecord,
    require_utc,
)
from bug.stage1_trust import TrustResult, assess
from bug.stage2_predict.baseline import observed_current_delay
from bug.stage2_predict.features import build_features
from bug.stage2_predict.model import Stage2Prediction, predict_stage2
from bug.stage3_decide import decide
from bug.stage4_explain import explain

logger = logging.getLogger(__name__)


def run(
    pings: Iterable[Ping],
    route: Sequence[Coordinate],
    stops: Sequence[object],
    child_status: ChildStatus,
    parent_context: ParentContext,
    external_context: ExternalContext,
    now: datetime,
    cfg: BugConfig,
    *,
    stage2_model: object | None = None,
    history_days: int = 0,
    train_feature_rows: Iterable[object] = (),
    train_errors: Mapping[int, Iterable[int]] | Iterable[int] = (),
    train_segment_medians_kmh: Mapping[str, float] | None = None,
    alert_history: AlertHistory | None = None,
) -> StatusRecord:
    """Run all five stages, degrading stage failures to safe records and messages.

    Stop rows must include ``stop_id``, ``lat``, ``lon``, ``stop_sequence``,
    ``scheduled_arrival`` and ``mode``. Optional Stage 2 artifacts and segment
    medians must be prepared from TRAIN days only; without a fitted model or
    sufficient history Stage 2 uses the current-delay baseline.
    """
    utc_now = require_utc(now, "now")
    if utc_now is None:
        raise ValueError("now must be timezone-aware")
    history_rows_valid = True
    try:
        history_rows = list(train_feature_rows)
    except Exception:
        logger.exception("Stage 2 training features could not be loaded")
        history_rows = []
        history_rows_valid = False
    alerts = alert_history if alert_history is not None else AlertHistory()
    ping_rows: list[Ping] = []
    bus_id = "unknown"
    try:
        ping_rows = _normalize_pings(pings, utc_now)
        if ping_rows:
            bus_id = ping_rows[-1].bus_id
        route_points = _coordinates(route)
        stop_rows = _normalize_stops(stops)
        target = next(row for row in stop_rows if str(row["stop_id"]) == parent_context.stop_id)
    except Exception:
        logger.exception("Pipeline inputs could not be prepared; returning unknown status")
        fallback = _safe_record(bus_id, parent_context.stop_id, child_status, utc_now, cfg)
        fallback.message = _message(fallback, parent_context)
        return fallback

    stop_context: list[StopRow] = [
        (
            row["lat"],
            row["lon"],
            row["stop_sequence"],
            row["scheduled_arrival"],
        )
        for row in stop_rows
    ]
    try:
        trust = assess(
            ping_rows,
            route_points,
            [(row["lat"], row["lon"]) for row in stop_rows],
            utc_now,
            cfg,
        )
    except Exception:
        logger.exception("Stage 1 failed; treating bus data as offline")
        latest_ping = ping_rows[-1] if ping_rows else None
        trust = TrustResult(
            None,
            "offline",
            ["offline", "stage1_error"],
            (
                max(0, int((utc_now - latest_ping.ts).total_seconds()))
                if latest_ping is not None
                else None
            ),
            latest_ping.ts if latest_ping is not None else None,
        )

    try:
        current_delay_s, _ = observed_current_delay(
            ping_rows,
            stop_context,
            utc_now,
            cfg.stage2.stop_radius_m,
        )
    except Exception:
        logger.exception("Current-delay calculation failed; no observed delay is usable")
        current_delay_s = None

    target_index = stop_rows.index(target)
    remaining = len(stop_rows) - target_index
    try:
        usable_model = stage2_model if history_rows_valid else None
        usable_history_days = history_days if history_rows_valid else 0
        if trust.data_state == "fresh" and cfg.stage2.use_model and usable_model is not None:
            latest_ping = ping_rows[-1]
            origin_index = _last_passed_stop_index(ping_rows, stop_rows, cfg.stage2.stop_radius_m)
            feature_row = {
                "data_state": "fresh",
                "prediction_time": utc_now,
                "available_at": utc_now,
                "speed_kmh": latest_ping.speed_kmh,
                "stops_remaining": remaining,
                "segment_id": (f"{_route_id(bus_id)}:{origin_index}:{target_index}"),
                "weather_code": external_context.weather_code,
                "current_delay_s": current_delay_s,
            }
            features = build_features(
                [feature_row],
                cfg.stage2.features,
                history_rows,
            )
        else:
            features = None
        prediction = predict_stage2(
            target["scheduled_arrival"],
            current_delay_s,
            remaining,
            train_errors,
            trust.data_state,
            trust.offline_s or 0,
            cfg.stage1.stale_after_s,
            usable_history_days,
            cfg.stage2.min_history_days,
            cfg.stage2.use_model,
            usable_model,
            features,
            residual_to_baseline=cfg.stage2.use_residual,
        )
        if prediction.fallback_reason and prediction.fallback_reason.startswith("model_error:"):
            logger.warning(
                "Stage 2 model failed; baseline selected: %s",
                prediction.fallback_reason,
            )
    except Exception:
        logger.exception("Stage 2 failed; falling back to the current-delay baseline")
        try:
            prediction = _baseline_prediction(
                target["scheduled_arrival"],
                current_delay_s,
                remaining,
                train_errors,
                trust,
                cfg,
            )
        except Exception:
            logger.exception("Stage 2 baseline failed; withholding ETA")
            prediction = Stage2Prediction(None, None, None, "none", "baseline_error")

    scheduled = target["scheduled_arrival"]
    mode = cast(Mode, target["mode"])
    window_start = scheduled - timedelta(minutes=cfg.stage3.pickup_window_min)
    window_end = scheduled + timedelta(minutes=cfg.stage3.pickup_window_min)
    record = StatusRecord(
        bus_id=bus_id,
        stop_id=str(target["stop_id"]),
        mode=mode,
        ts=utc_now,
        scheduled_arrival=scheduled,
        current_delay_s=current_delay_s,
        offline_s=trust.offline_s,
        last_ping_ts=trust.last_ping_ts,
        location=trust.location,
        data_state=trust.data_state,
        signals=list(trust.signals),
        eta_p10=prediction.p10,
        eta_p50=prediction.p50,
        eta_p90=prediction.p90,
        eta_source=_eta_source(prediction.eta_source),
        window_start=window_start,
        window_end=window_end,
        p_late=None,
        child_status=child_status,
        action="none",
        next_update_ts=None,
        reason_code=None,
        reason_source="none",
        message=None,
    )
    try:
        record = decide(record, alerts, cfg)
    except Exception:
        logger.exception("Stage 3 failed; withholding ETA and reporting unknown status")
        record.data_state = "suspect"
        record.eta_p10 = record.eta_p50 = record.eta_p90 = None
        record.eta_source = "none"
        record.action = "status_unknown"
        record.next_update_ts = utc_now + timedelta(minutes=cfg.stage3.next_update_default_min)

    try:
        stage4_context = _stage4_context(
            ping_rows,
            route_points,
            bus_id,
            trust.data_state,
            external_context,
            train_segment_medians_kmh,
        )
        record = explain(record, trust.signals, stage4_context, cfg)
    except Exception:
        logger.exception("Stage 4 failed; leaving parent-facing cause unconfirmed")
        record.reason_code = "unknown"
        record.reason_source = "auto"

    record.message = _message(record, parent_context)
    return record
