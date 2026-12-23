"""Focused tests for Stage 5 plain templates and numeric/time verification."""

from datetime import UTC, datetime, timedelta

import pytest

from bug.config import load_config
from bug.schema import Action, DataState, ParentContext, ReasonSource, StatusRecord
from bug.stage5_communicate.qa import answer
from bug.stage5_communicate.templates import render_template
from bug.stage5_communicate.verifier import verify

NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
NEXT_UPDATE = NOW + timedelta(minutes=15)
CONTEXT_EN = ParentContext(child_id="child-1", stop_id="stop-1", language="en")
CONTEXT_HI = ParentContext(child_id="child-1", stop_id="stop-1", language="hi")


def _record(
    *,
    action: Action = "delay_alert",
    data_state: DataState = "fresh",
    reason_code: str | None = "traffic",
    reason_source: ReasonSource = "confirmed",
    signals: list[str] | None = None,
    current_delay_s: int | None = 900,
    offline_s: int | None = 0,
) -> StatusRecord:
    schedule = NOW + timedelta(minutes=10)
    return StatusRecord(
        bus_id="bus-1",
        stop_id="stop-1",
        mode="morning_pickup",
        ts=NOW,
        scheduled_arrival=schedule,
        current_delay_s=current_delay_s,
        offline_s=offline_s,
        last_ping_ts=NOW,
        location=(1.0, 2.0),
        data_state=data_state,
        signals=signals or [],
        eta_p10=schedule + timedelta(minutes=12),
        eta_p50=schedule + timedelta(minutes=17),
        eta_p90=schedule + timedelta(minutes=22),
        eta_source="model",
        window_start=schedule - timedelta(minutes=5),
        window_end=schedule + timedelta(minutes=10),
        p_late=0.7,
        child_status="waiting",
        action=action,
        next_update_ts=NEXT_UPDATE,
        reason_code=reason_code,
        reason_source=reason_source,
        message=None,
    )


def test_template_numbers_and_time_pass_verification() -> None:
    record = _record()
    message = render_template(record, CONTEXT_EN)

    assert "17 minutes late" in message
    assert "traffic" in message
    assert "Next update at 1:45 PM" in message
    assert verify(message, record)


def test_verifier_rejects_tampered_number_and_time() -> None:
    record = _record()
    message = render_template(record, CONTEXT_EN)

    assert not verify(message.replace("17 minutes", "19 minutes"), record)
    assert not verify(message.replace("1:45 PM", "1:46 PM"), record)
    assert verify(message.replace("1:45 PM", "13:45"), record)


def test_missing_or_untrusted_reason_says_cause_is_being_checked() -> None:
    missing = _record(reason_code=None, reason_source="none")
    untrusted = _record(reason_code="traffic", reason_source="auto")

    assert "We're checking the cause." in render_template(missing, CONTEXT_EN)
    assert "We're checking the cause." in render_template(untrusted, CONTEXT_EN)
    assert "हम इसकी जांच कर रहे हैं।" in render_template(missing, CONTEXT_HI)


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("heads_up", "देरी हो सकती है"),
        ("delay_alert", "17 मिनट देर"),
        ("status_unknown", "सिग्नल नहीं मिल रहा"),
        ("escalate", "परिवहन कार्यालय को सूचित"),
        ("none", "पहुंचने की उम्मीद"),
    ],
)
def test_hindi_templates_render_for_each_action(action: Action, expected: str) -> None:
    record = _record(action=action)

    assert expected in render_template(record, CONTEXT_HI)


def test_escalation_is_parent_facing_and_includes_update() -> None:
    message = render_template(_record(action="escalate"), CONTEXT_EN)

    assert "17 minutes late" in message
    assert "The transport office has been alerted" in message
    assert "Next update at 1:45 PM" in message


def test_offline_escalation_never_claims_lateness() -> None:
    message = render_template(
        _record(action="escalate", data_state="offline", current_delay_s=None),
        CONTEXT_EN,
    )

    assert "We lost the bus signal, checking now" in message
    assert "transport office has been alerted" in message
    assert "late" not in message.lower()


def test_status_unknown_never_contains_late() -> None:
    message = render_template(
        _record(action="status_unknown", data_state="offline", current_delay_s=None),
        CONTEXT_EN,
    )

    assert message == (
        "We lost the bus signal, checking now. Cause: traffic. Next update at 1:45 PM."
    )
    assert "late" not in message.lower()


def test_stale_template_reports_last_update_age() -> None:
    record = _record(action="heads_up", data_state="stale", offline_s=8 * 60 + 20)
    message = render_template(record, CONTEXT_EN)

    assert "Last updated 8 min ago" in message
    assert verify(message, record)


@pytest.mark.parametrize(
    ("action", "language", "expected"),
    [
        (
            "delay_alert",
            "en",
            "The bus was about 17 minutes late as of the last update, 8 min ago.",
        ),
        (
            "escalate",
            "en",
            "The bus was about 17 minutes late as of the last update, 8 min ago.",
        ),
        (
            "delay_alert",
            "hi",
            "आखिरी अपडेट (8 मिनट पहले) के अनुसार बस लगभग 17 मिनट देर से थी।",
        ),
        (
            "escalate",
            "hi",
            "आखिरी अपडेट (8 मिनट पहले) के अनुसार बस लगभग 17 मिनट देर से थी।",
        ),
    ],
)
def test_stale_delay_and_escalation_are_hedged(
    action: Action, language: str, expected: str
) -> None:
    record = _record(action=action, data_state="stale", offline_s=8 * 60)
    context = CONTEXT_EN if language == "en" else CONTEXT_HI

    message = render_template(record, context)

    assert expected in message
    assert verify(message, record)


@pytest.mark.parametrize(
    ("data_state", "action", "language"),
    [
        (state, action, language)
        for state in ("offline", "suspect")
        for action in ("delay_alert", "escalate")
        for language in ("en", "hi")
    ],
)
def test_offline_and_suspect_alert_templates_do_not_claim_delay(
    data_state: DataState, action: Action, language: str
) -> None:
    record = _record(action=action, data_state=data_state)
    context = CONTEXT_EN if language == "en" else CONTEXT_HI

    message = render_template(record, context)
    assert verify(message, record)

    if language == "en":
        assert not any(term in message.lower() for term in ("late", "delayed", "on time"))
        if action == "escalate":
            assert "transport office has been alerted" in message
    else:
        assert not any(term in message for term in ("देरी", "देर से", "समय पर"))
        if action == "escalate":
            assert "परिवहन कार्यालय को सूचित कर दिया गया है" in message


def test_verifier_rejects_number_used_for_a_different_field() -> None:
    record = _record(data_state="stale", current_delay_s=17 * 60, offline_s=17 * 60)
    record.eta_p50 = record.scheduled_arrival + timedelta(minutes=8)
    incorrect = (
        "The bus was about 17 minutes late as of the last update, "
        "8 min ago. Cause: traffic. Next update at 1:45 PM."
    )

    assert not verify(incorrect, record)


def test_verifier_rejects_time_from_wrong_record_field() -> None:
    record = _record()
    incorrect = "The bus is running about 17 minutes late. Next update at 1:35 PM."

    assert not verify(incorrect, record)


def test_verifier_rejects_cause_not_in_reason_or_signals() -> None:
    record = _record(reason_code=None, reason_source="none")
    incorrect = (
        "The bus is running about 17 minutes late. Cause: snow. "
        "Next update at 1:45 PM."
    )

    assert not verify(incorrect, record)


def test_afternoon_dropoff_includes_child_status() -> None:
    record = _record(action="delay_alert")
    record.mode = "afternoon_dropoff"
    record.child_status = "on_bus"

    assert "Child status: on the bus." in render_template(record, CONTEXT_EN)


def test_qa_uses_plain_template_when_verification_fails() -> None:
    class TamperedClient:
        def generate(self, prompt: str) -> str:
            return "The bus is 99 minutes late."

    record = _record()

    assert answer("When will it arrive?", record, TamperedClient(), CONTEXT_EN) == (
        render_template(record, CONTEXT_EN)
    )


def test_qa_prompt_contains_only_status_record_and_handles_errors_and_flag() -> None:
    captured: list[str] = []

    class RecordingClient:
        def generate(self, prompt: str) -> str:
            captured.append(prompt)
            return "The bus is running about 17 minutes late. Next update at 1:45 PM."

    class FailingClient:
        def generate(self, prompt: str) -> str:
            raise RuntimeError("LLM unavailable")

    record = _record()
    cfg = load_config("config/bug_config.yaml")

    # Disabled flag prevents calling the client.
    assert not cfg.stage5.llm_enabled
    assert answer("When?", record, RecordingClient(), CONTEXT_EN, cfg=cfg) == (
        render_template(record, CONTEXT_EN)
    )
    assert captured == []

    # Enabled flag calls the client with StatusRecord only (no child_id).
    cfg.stage5.llm_enabled = True
    safe_reply = answer("When?", record, RecordingClient(), CONTEXT_EN, cfg=cfg)
    assert safe_reply == "The bus is running about 17 minutes late. Next update at 1:45 PM."
    assert len(captured) == 1
    assert "bus-1" in captured[0]
    assert "stop-1" in captured[0]
    assert "child-1" not in captured[0]

    # LLM failure falls back cleanly to plain template.
    assert answer("When?", record, FailingClient(), CONTEXT_EN, cfg=cfg) == (
        render_template(record, CONTEXT_EN)
    )


@pytest.mark.parametrize(
    ("language", "context", "label"),
    [
        ("en", CONTEXT_EN, "traffic"),
        ("hi", CONTEXT_HI, "यातायात"),
    ],
)
def test_auto_reason_is_never_named_but_confirmed_reason_is_named(
    language: str, context: ParentContext, label: str
) -> None:
    traffic = _record(reason_code="traffic", reason_source="auto", signals=["traffic"])
    confirmed_traffic = _record(reason_code="traffic", reason_source="confirmed")

    auto_message = render_template(traffic, context)
    confirmed_message = render_template(confirmed_traffic, context)

    assert "checking the cause" in auto_message.lower() if language == "en" else (
        "जांच कर रहे हैं" in auto_message
    )
    assert label not in auto_message
    assert verify(auto_message, traffic)
    assert label in confirmed_message
    assert verify(confirmed_message, confirmed_traffic)


def test_auto_escalation_names_no_cause_but_still_alerts_transport_office() -> None:
    breakdown = _record(
        action="escalate",
        reason_code="breakdown_suspected",
        reason_source="auto",
        signals=["offline"],
        data_state="offline",
        current_delay_s=None,
    )

    breakdown_message = render_template(breakdown, CONTEXT_EN)
    assert "We're checking the cause." in breakdown_message
    assert "breakdown" not in breakdown_message.lower()
    assert "The transport office has been alerted." in breakdown_message
    assert verify(breakdown_message, breakdown)
