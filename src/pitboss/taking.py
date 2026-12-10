"""What each action takes and needs of what the caller gives."""

import dataclasses
from collections.abc import Mapping, Sequence, Set

from .asks import Ask
from .kinds import Action as Verb

NOTHING = Ask()
CHECKS = ("overlap_check", "quarantine_check", "race_check")
TAKES: Mapping[Verb, Set[str]] = {
    Verb.REVIEW: frozenset({"text", "plan", "execution", *CHECKS}),
    Verb.REVIEW_PLAN: frozenset({"text", "plan", *CHECKS}),
    Verb.PLAN_CHECK: frozenset({"text", "verdict"}),
    Verb.RULING: frozenset({"text", "ruling"}),
    Verb.PR_CREATE: frozenset({"branch"}),
    Verb.BLOCK: frozenset({"on"}),
    Verb.BLOCK_TICKET: frozenset({"on"}),
}


REQUIRES: Mapping[Verb, Sequence[str]] = {
    Verb.REVIEW: ("plan", "execution", *CHECKS),
    Verb.REVIEW_PLAN: ("plan", *CHECKS),
    Verb.PLAN_CHECK: ("verdict",),
    Verb.RULING: ("ruling",),
    Verb.BLOCK: ("on",),
    Verb.BLOCK_TICKET: ("on",),
}


def unsaid(do: Verb, ask: Ask) -> Sequence[str]:
    """Name what ``do`` needs and the caller did not give.

    Args:
        do: the action.
        ask: what the caller gives.

    Returns:
        The fields that are still their defaults.
    """
    return [
        name
        for name in REQUIRES.get(do, ())
        if getattr(ask, name) == getattr(NOTHING, name)
    ]


def unasked(do: Verb, ask: Ask) -> Sequence[str]:
    """Name what the caller gave that ``do`` does not take.

    Args:
        do: the action.
        ask: what the caller gives.

    Returns:
        The fields that differ from their defaults and are not the action's.
    """
    return [
        f.name
        for f in dataclasses.fields(Ask)
        if f.name not in TAKES.get(do, frozenset())
        and getattr(ask, f.name) != getattr(NOTHING, f.name)
    ]


def refusal(do: Verb, ask: Ask) -> str:
    """Say why ``do`` cannot be run on what the caller gave.

    Args:
        do: the action.
        ask: what the caller gives.

    Returns:
        The reason, empty when it can.
    """
    unused = unasked(do, ask)
    absent = unsaid(do, ask)
    return "; ".join(
        [
            *([f"{do.name} does not take {', '.join(unused)}"] if unused else []),
            *([f"{do.name} needs {', '.join(absent)}"] if absent else []),
        ]
    )
