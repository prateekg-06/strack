"""Baseline and safe-message fallbacks shared by the pipeline."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import cast

from bug.config import BugConfig
from bug.schema import (
    Action,
    ChildStatus,
    EtaSource,
    ParentContext,
    StatusRecord,
)
from bug.stage1_trust import TrustResult
from bug.stage2_predict.baseline import predict_baseline
from bug.stage2_predict.model import Stage2Prediction
from bug.stage5_communicate.templates import TemplateName, render_template
from bug.stage5_communicate.verifier import verify

logger = logging.getLogger(__name__)
_TEMPLATE_BY_ACTION: dict[Action, TemplateName] = {
    "none": "on_time",
    "heads_up": "heads_up",
    "delay_alert": "delay_alert",
    "status_unknown": "status_unknown",
    "escalate": "escalate",
}


def _baseline_prediction(
    scheduled_arrival: datetime,
    current_delay_s: int | None,
    stops_remaining: int,
    train_errors: Mapping[int, Iterable[int]] | Iterable[int],
    trust: TrustResult,
    cfg: BugConfig,
) -> Stage2Prediction:
    baseline = predict_baseline(
        scheduled_arrival,
        current_delay_s,
        stops_remaining,
        train_errors,
        trust.data_state,
        trust.offline_s or 0,
        cfg.stage1.stale_after_s,
    )
    return Stage2Prediction(
        baseline.p10,
        baseline.p50,
        baseline.p90,
        baseline.eta_source,
        "pipeline_stage2_fallback",
    )


def _safe_record(
    bus_id: str,
    stop_id: str,
    child_status: ChildStatus,
    now: datetime,
    cfg: BugConfig,
) -> StatusRecord:
    return StatusRecord(
        bus_id=bus_id,
        stop_id=stop_id,
        mode="morning_pickup",
        ts=now,
        scheduled_arrival=now,
        current_delay_s=None,
        offline_s=None,
        last_ping_ts=None,
        location=None,
        data_state="suspect",
        signals=["pipeline_input_error"],
        eta_p10=None,
        eta_p50=None,
        eta_p90=None,
        eta_source="none",
        window_start=now - timedelta(minutes=cfg.stage3.pickup_window_min),
        window_end=now + timedelta(minutes=cfg.stage3.pickup_window_min),
        p_late=None,
        child_status=child_status,
        action="status_unknown",
        next_update_ts=now + timedelta(minutes=cfg.stage3.next_update_default_min),
        reason_code="unknown",
        reason_source="auto",
        message=None,
    )


def _plain_fallback(record: StatusRecord, parent_context: ParentContext) -> str:
    language = parent_context.language
    if record.data_state == "offline":
        message = (
            "We lost the bus signal, checking now."
            if language == "en"
            else "बस का सिग्नल नहीं मिल रहा है, अभी जांच कर रहे हैं।"
        )
    else:
        message = (
            "The bus status is being checked."
            if language == "en"
            else "बस की स्थिति की जांच की जा रही है।"
        )
    if language == "en":
        message += " We're checking the cause."
        if record.action == "escalate":
            message += " The transport office has been alerted."
    else:
        message += " हम इसकी जांच कर रहे हैं।"
        if record.action == "escalate":
            message += " परिवहन कार्यालय को सूचित कर दिया गया है।"
    return message


def _message(record: StatusRecord, parent_context: ParentContext) -> str:
    try:
        message = render_template(record, parent_context)
    except Exception:
        logger.exception("Stage 5 template rendering failed; using safe plain wording")
        return _plain_fallback(record, parent_context)
    try:
        if verify(message, record):
            return message
    except Exception:
        logger.exception("Stage 5 verifier failed; using the plain template")

    template: TemplateName = (
        "status_unknown"
        if record.data_state in {"offline", "suspect"} and record.action != "escalate"
        else _TEMPLATE_BY_ACTION[record.action]
    )
    logger.warning("Stage 5 verification rejected rendered text; falling back to template")
    try:
        return render_template(
            record,
            parent_context,
            template_name=template,
        )
    except Exception:
        logger.exception("Stage 5 plain template failed; using safe plain wording")
        return _plain_fallback(record, parent_context)


def _eta_source(value: str) -> EtaSource:
    if value not in {"model", "baseline", "none"}:
        raise ValueError(f"Unsupported Stage 2 ETA source: {value}")
    return cast(EtaSource, value)
