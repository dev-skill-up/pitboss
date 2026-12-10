"""The state of an input that could not be classified."""

from . import kinds
from .bad import READ


def unparseable(bad: Exception, number: int) -> kinds.Unparseable:
    """Say an exception as the state.

    Args:
        bad: the exception.
        number: the PR or ticket asked for.

    Returns:
        The ``Unparseable`` that names its input and field; tagged ``UNREAD`` for
        a read gh refused, with the path and gh's words (pitboss#690).
    """
    source, field, value = bad.args
    if field == READ:
        path, said = value
        return kinds.Unparseable(
            number=number,
            source=source,
            field=field,
            value=path,
            said=said,
            tag=kinds.Tag.UNREAD,
        )
    return kinds.Unparseable(
        number=number, source=source, field=field, value=repr(value)[:80]
    )


def described(state: kinds.Unparseable) -> str:
    """Say an input the parser could not classify, with where it failed.

    Args:
        state: the state.

    Returns:
        Its source, field and what it held; the path and gh's words of a read
        gh refused.
    """
    if state.tag is kinds.Tag.UNREAD:
        return (
            f"Unread(source={state.source.name}, path={state.value}, said={state.said})"
        )
    return (
        f"Unparseable(source={state.source.name}, field={state.field}, "
        f"value={state.value})"
    )
