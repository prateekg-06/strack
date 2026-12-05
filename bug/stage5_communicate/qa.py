"""Optional LLM Q&A with verifier fallback."""

from typing import Protocol

from bug.schema import ParentContext, StatusRecord
from bug.stage5_communicate.templates import render_template
from bug.stage5_communicate.verifier import verify


class LLMClient(Protocol):
    """A pluggable interface for LLM text generation."""

    def generate(self, prompt: str) -> str:
        """Generate text for a prompt."""
        ...


def answer(
    question: str,
    record: StatusRecord,
    client: LLMClient | None = None,
    parent_context: ParentContext | None = None,
) -> str:
    """Answer a parent question, falling back to a template if unsafe."""
    if parent_context is None:
        raise ValueError("parent_context is required for a parent-facing response")
    if client is None:
        return render_template(record, parent_context)

    message = client.generate(question)
    if verify(message, record):
        return message
    return render_template(record, parent_context)
