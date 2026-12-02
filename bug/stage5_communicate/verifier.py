"""Verification of parent-facing alert text."""

from bug.schema import StatusRecord


def verify(message: str, record: StatusRecord) -> bool:
    """Verify that all times and numbers in a message match the record."""
    ...
