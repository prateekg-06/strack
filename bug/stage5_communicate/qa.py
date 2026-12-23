"""Optional LLM Q&A with verifier fallback."""

import json
import logging
from dataclasses import asdict
from datetime import datetime
from typing import Protocol

from bug.config import BugConfig
from bug.schema import ParentContext, StatusRecord
from bug.stage5_communicate.templates import render_template
from bug.stage5_communicate.verifier import verify

logger = logging.getLogger(__name__)


class LLMClient(Protocol):
    """A pluggable interface for LLM text generation."""

    def generate(self, prompt: str) -> str:
        """Generate text for a prompt."""
        ...


def _json_default(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Unsupported value type for QA prompt: {type(value).__name__}")


def _build_prompt(question: str, record: StatusRecord) -> str:
    """Build a prompt grounded solely in StatusRecord fields and the parent question."""
    record_json = json.dumps(asdict(record), default=_json_default, sort_keys=True)
    return (
        "Answer the parent's question using ONLY the StatusRecord JSON below. "
        "Do not invent times, numbers, or causes. If unsure, say status is being checked.\n"
        f"StatusRecord: {record_json}\n"
        f"Question: {question}"
    )


def answer(
    question: str,
    record: StatusRecord,
    client: LLMClient | None = None,
    parent_context: ParentContext | None = None,
    cfg: BugConfig | None = None,
) -> str:
    """Answer a parent question, falling back to a template if disabled, unsafe, or failing."""
    if parent_context is None:
        raise ValueError("parent_context is required for a parent-facing response")
    fallback = render_template(record, parent_context)
    if client is None or (cfg is not None and not cfg.stage5.llm_enabled):
        return fallback

    prompt = _build_prompt(question, record)
    try:
        message = client.generate(prompt)
    except Exception:
        logger.exception("Stage 5 LLM Q&A failed; falling back to template")
        return fallback

    if isinstance(message, str) and verify(message, record):
        return message
    return fallback
