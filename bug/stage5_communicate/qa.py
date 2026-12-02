"""Optional LLM Q&A with verifier fallback."""

from typing import Protocol

from bug.schema import StatusRecord


class LLMClient(Protocol):
    """A pluggable interface for LLM text generation."""

    def generate(self, prompt: str) -> str:
        """Generate text for a prompt."""
        ...


def answer(question: str, record: StatusRecord, client: LLMClient | None = None) -> str:
    """Answer a parent question, falling back to a template if unsafe."""
    ...
