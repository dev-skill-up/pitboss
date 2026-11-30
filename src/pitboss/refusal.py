"""The state of an input that could not be classified."""

from . import kinds


def unparseable(bad: Exception, number: int) -> kinds.Unparseable:
    """Say an exception as the state.

    Args:
        bad: the exception.
        number: the PR or ticket asked for.

    Returns:
        The ``Unparseable`` that names its input and field.
    """
    source, field, value = bad.args
    return kinds.Unparseable(
        number=number, source=source, field=field, value=repr(value)[:80]
    )
