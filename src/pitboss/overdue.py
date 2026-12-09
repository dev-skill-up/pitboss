"""A wait that outlives its bound is a state with an action again (pitboss#611).

A state that waits (``machine.Wait``) names the event and how long it may wait. An
item that has not changed for longer than that is read as ``Overdue``, whose rule is
an action, so no PR or ticket sits until a person reads its line. The item's own
``updated_at`` is when it last changed: the comment the action writes changes it, so
the item is overdue again only after another bound.
"""

import datetime
from collections.abc import Mapping, Sequence

from . import any_state, kinds, machine, numbered
from .bad import Bad, Fields
from .fields import moment, whole
from .any_state import Overdue
from .reading import joined, one

SOURCE = kinds.Source.ISSUE


def time_of_row(row: Fields) -> Mapping[int, datetime.datetime]:
    """Read when an issue or a PR last changed.

    Args:
        row: the issue or PR.

    Returns:
        Its number and its time; nothing for a row that does not say, which then
        never waits too long.
    """
    try:
        return {whole(SOURCE, row, "number"): moment(SOURCE, row, "updated_at")}
    except Bad:
        return {}


def updates(text: str) -> Mapping[int, datetime.datetime]:
    """Read when each issue and PR of a list last changed.

    Args:
        text: the open issues answer.

    Returns:
        Each readable item's time.
    """
    try:
        rows = joined(SOURCE, text)
    except Bad:
        return {}
    return {k: v for x in rows for k, v in time_of_row(x).items()}


def time_of_answer(text: str) -> Mapping[int, datetime.datetime]:
    """Read when one issue or PR last changed.

    Args:
        text: its answer.

    Returns:
        Its time, as ``updates`` gives it.
    """
    try:
        return time_of_row(one(SOURCE, text))
    except Bad:
        return {}


def gate(state: any_state.State, waited: datetime.timedelta) -> any_state.State:
    """Read a state again as ``Overdue`` when it waited longer than its bound.

    Args:
        state: the state.
        waited: how long since the item last changed.

    Returns:
        ``Overdue`` for a state whose rule is a wait that ``waited`` outlives, any
        other state as it is.
    """
    if isinstance(state, kinds.Unparseable | Overdue):
        return state
    match machine.next_rule(state).do:
        case kinds.Wait(on=on, until=until) if waited > until:
            return Overdue(was=state, on=on, until=until, waited=waited)
        case _:
            return state


def gate_all(
    found: Sequence[any_state.State],
    changed: Mapping[int, datetime.datetime],
    now: datetime.datetime,
) -> Sequence[any_state.State]:
    """Read each item's state again by how long it has not changed.

    Args:
        found: the states.
        changed: when each item last changed.
        now: the time.

    Returns:
        The states, those that waited too long as ``Overdue``.
    """
    return [gate(x, now - changed.get(numbered.number_of(x), now)) for x in found]
