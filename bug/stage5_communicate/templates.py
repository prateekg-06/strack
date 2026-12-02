"""Plain-text templates for Bug alerts."""

from bug.schema import ParentContext, StatusRecord


def render_template(
    record: StatusRecord,
    parent_context: ParentContext,
) -> str:
    """Render a plain template in the parent's configured language."""
    ...
