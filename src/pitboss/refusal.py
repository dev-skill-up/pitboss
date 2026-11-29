"""The state of an input that could not be classified."""

from . import states as s


def unparseable(bad: Exception, number: int) -> s.Unparseable:
    """Say an exception as the state.

    Args:
        bad: the exception.
        number: the PR or ticket asked for.

    Returns:
        The ``Unparseable`` that names its input and field.
    """
    source, field, value = bad.args
    return s.Unparseable(
        number=number, source=source, field=field, value=repr(value)[:80]
    )
