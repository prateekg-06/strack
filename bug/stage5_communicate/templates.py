"""Plain-text templates for Bug alerts."""

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from bug.schema import ParentContext, StatusRecord

TemplateName = Literal["heads_up", "delay_alert", "status_unknown", "escalate", "on_time"]
_DISPLAY_TZ = ZoneInfo("Asia/Kolkata")

_REASONS: dict[str, tuple[str, str]] = {
    "traffic": ("traffic", "यातायात"),
    "long_stop": ("a long stop", "लंबा ठहराव"),
    "off_route": ("off-route movement", "निर्धारित मार्ग से हटना"),
    "route_change": ("a route change", "मार्ग परिवर्तन"),
    "breakdown_suspected": ("a suspected breakdown", "संभावित खराबी"),
    "safety": ("a safety concern", "सुरक्षा संबंधी चिंता"),
}
_CHILD_STATUSES: dict[str, tuple[str, str]] = {
    "waiting": ("waiting", "प्रतीक्षा कर रहा है"),
    "boarded": ("boarded", "बस में चढ़ गया है"),
    "on_bus": ("on the bus", "बस में है"),
    "dropped": ("dropped off", "उतर चुका है"),
    "unknown": ("unknown", "अज्ञात"),
}
_ACTION_TEMPLATES: dict[str, TemplateName] = {
    "none": "on_time",
    "heads_up": "heads_up",
    "delay_alert": "delay_alert",
    "status_unknown": "status_unknown",
    "escalate": "escalate",
}


def _format_time(value: datetime) -> str:
    """Format an aware timestamp in the parent's local timezone."""
    local = value.astimezone(_DISPLAY_TZ)
    return local.strftime("%I:%M %p").lstrip("0")


def _minutes_late(record: StatusRecord) -> int | None:
    """Return the displayed delay in whole minutes, or None when unavailable."""
    if record.eta_p50 is not None:
        seconds = (record.eta_p50 - record.scheduled_arrival).total_seconds()
    elif record.current_delay_s is not None:
        seconds = float(record.current_delay_s)
    else:
        return None
    return max(0, round(seconds / 60))


def _stale_minutes(record: StatusRecord) -> int:
    """Return the last-ping age in displayed minutes or fail if it is unavailable."""
    age_s = record.offline_s
    if age_s is None and record.last_ping_ts is not None:
        age_s = round((record.ts - record.last_ping_ts).total_seconds())
    if age_s is None:
        raise ValueError("stale wording requires offline_s or last_ping_ts")
    return max(0, round(age_s / 60))


def _reason_label(record: StatusRecord, language: str) -> str | None:
    """Return only a confirmed or directly signal-derived reason label."""
    code = record.reason_code
    if code not in _REASONS:
        return None
    if code == "breakdown_suspected" and record.reason_source != "confirmed":
        return None
    if record.reason_source != "confirmed" and code not in record.signals:
        return None
    return _REASONS[code][0 if language == "en" else 1]


def _reason_sentence(record: StatusRecord, language: str) -> str:
    label = _reason_label(record, language)
    if label is None:
        if language == "en":
            return "We're checking the cause."
        return "हम इसकी जांच कर रहे हैं।"
    if language == "en":
        if record.reason_source == "auto":
            return f"Likely cause: {label}."
        return f"Cause: {label}."
    if record.reason_source == "auto":
        return f"संभावित कारण: {label}।"
    return f"कारण: {label}।"


def _next_update(record: StatusRecord, language: str, *, required: bool = False) -> str:
    """Render the next update time, requiring it for delay and escalation alerts."""
    if record.next_update_ts is None:
        if required:
            raise ValueError("delay and escalation templates require next_update_ts")
        return ""
    time_text = _format_time(record.next_update_ts)
    if language == "en":
        return f" Next update at {time_text}."
    return f" अगला अपडेट {time_text} पर।"


def _stale_note(record: StatusRecord, language: str) -> str:
    if record.data_state != "stale":
        return ""
    minutes = _stale_minutes(record)
    if language == "en":
        return f" Last updated {minutes} min ago."
    return f" आखिरी अपडेट {minutes} मिनट पहले था।"


def _delay_statement(record: StatusRecord, minutes_late: int, language: str) -> str:
    if record.data_state == "stale":
        minutes_old = _stale_minutes(record)
        if language == "en":
            return (
                f"The bus was about {minutes_late} minutes late as of the last update, "
                f"{minutes_old} min ago."
            )
        return (
            f"आखिरी अपडेट ({minutes_old} मिनट पहले) के अनुसार बस "
            f"लगभग {minutes_late} मिनट देर से थी।"
        )
    if language == "en":
        return f"The bus is running about {minutes_late} minutes late."
    return f"बस लगभग {minutes_late} मिनट देर से चल रही है।"


def _child_status_note(record: StatusRecord, language: str) -> str:
    if record.mode != "afternoon_dropoff":
        return ""
    english, hindi = _CHILD_STATUSES[record.child_status]
    if language == "en":
        return f" Child status: {english}."
    return f" बच्चे की स्थिति: {hindi}।"


def _on_time_text(record: StatusRecord, language: str) -> str:
    arrival = record.eta_p50 or record.scheduled_arrival
    time_text = _format_time(arrival)
    if language == "en":
        return f"The bus is currently expected around {time_text}."
    return f"बस के {time_text} के आसपास पहुंचने की उम्मीद है।"


def _message_for(
    record: StatusRecord,
    language: str,
    template_name: TemplateName,
) -> str:
    if template_name == "status_unknown":
        if language == "en":
            message = "We lost the bus signal, checking now."
        else:
            message = "बस का सिग्नल नहीं मिल रहा है, अभी जांच कर रहे हैं।"
        message += f" {_reason_sentence(record, language)}"
        return message + _next_update(record, language) + _stale_note(record, language)

    if template_name == "on_time":
        message = _on_time_text(record, language)
        return (
            message
            + _next_update(record, language)
            + _stale_note(record, language)
            + _child_status_note(record, language)
        )

    if template_name == "heads_up":
        if language == "en":
            message = "The bus may be delayed. We're checking the cause."
        else:
            message = "बस में देरी हो सकती है। हम इसकी जांच कर रहे हैं।"
        return (
            message
            + _next_update(record, language)
            + _stale_note(record, language)
            + _child_status_note(record, language)
        )

    if record.data_state in {"offline", "suspect"}:
        if language == "en":
            message = "The bus status is being checked."
            if record.data_state == "offline":
                message = "We lost the bus signal, checking now."
            message += f" {_reason_sentence(record, language)}"
            if template_name == "escalate":
                message += " The transport office has been alerted."
        else:
            message = "बस की स्थिति की जांच की जा रही है।"
            if record.data_state == "offline":
                message = "बस का सिग्नल नहीं मिल रहा है, अभी जांच कर रहे हैं।"
            message += f" {_reason_sentence(record, language)}"
            if template_name == "escalate":
                message += " परिवहन कार्यालय को सूचित कर दिया गया है।"
        return (
            message
            + _next_update(record, language, required=True)
        )

    minutes_late = _minutes_late(record)
    if minutes_late is None or minutes_late == 0:
        if template_name == "escalate":
            if language == "en":
                message = f"The bus status is being checked. {_reason_sentence(record, language)}"
                message += " The transport office has been alerted."
            else:
                message = (
                    f"बस की स्थिति की जांच की जा रही है। "
                    f"{_reason_sentence(record, language)}"
                )
                message += " परिवहन कार्यालय को सूचित कर दिया गया है।"
            return (
                message
                + _next_update(record, language, required=True)
                + _stale_note(record, language)
            )
        if minutes_late is None:
            raise ValueError("delay alert template requires an ETA or current delay")
        raise ValueError("delay alert template requires a positive displayed delay")

    delay_statement = _delay_statement(record, minutes_late, language)
    reason_sentence = _reason_sentence(record, language)
    if template_name == "escalate":
        if language == "en":
            message = (
                f"{delay_statement} {reason_sentence} "
                "The transport office has been alerted."
            )
        else:
            message = (
                f"{delay_statement} {reason_sentence} "
                "परिवहन कार्यालय को सूचित कर दिया गया है।"
            )
    else:
        message = f"{delay_statement} {reason_sentence}"
    return (
        message
        + _next_update(record, language, required=True)
        + (_stale_note(record, language) if record.data_state != "stale" else "")
        + _child_status_note(record, language)
    )


def render_template(
    record: StatusRecord,
    parent_context: ParentContext,
    template_name: TemplateName | None = None,
) -> str:
    """Render a localized plain template without inventing status or reason claims."""
    if template_name is None:
        selected = _ACTION_TEMPLATES[record.action]
    else:
        selected = template_name
    if record.data_state in {"offline", "suspect"} and selected in {"on_time", "heads_up"}:
        selected = "status_unknown"
    return _message_for(record, parent_context.language, selected)
