"""One state of every tag, made from its fields' types.

Each state class is found in the modules that hold them, so a new state has a
sample without a test naming it (pitboss#648: no printed brief is a field).
"""

import collections.abc as abc
import dataclasses
import datetime
import enum
import importlib
import types
import typing
from collections.abc import Iterator, Mapping, Sequence

from pitboss import kinds

# The modules that hold the states.
MODULES = [
    importlib.import_module(f"pitboss.{name}")
    for name in """states ticket_states any_state kinds pressure_states branch_states
    unstarted recheck_states worktree_states slot_states""".split()
]
PLAIN: Mapping[object, object] = {
    str: "words",
    bool: True,
    int: 9,
    datetime.timedelta: datetime.timedelta(hours=2),
    datetime.datetime: datetime.datetime(2026, 12, 9, tzinfo=datetime.UTC),
}
ARMS = (types.UnionType, typing.Union, typing.Literal)
MANY = (abc.Sequence, list, abc.Set, set, frozenset)


def sample(kind: object) -> object:
    """Make a value of a type.

    Args:
        kind: the type.

    Returns:
        The value: its first arm, member or literal, one item of a collection.
    """
    origin = typing.get_origin(kind)
    args = typing.get_args(kind)
    if origin in ARMS:
        return args[0] if origin is typing.Literal else sample(args[0])
    if origin in MANY:
        return [sample(args[0])]
    if origin is tuple:
        return tuple(sample(a) for a in args)
    if isinstance(kind, type) and issubclass(kind, enum.Enum):
        return next(iter(kind))
    if isinstance(kind, type) and dataclasses.is_dataclass(kind):
        return made(kind, {})
    return PLAIN[kind]


def made(kind: type, over: Mapping[str, object]) -> object:
    """Make a state of a class, each field a sample of its type.

    Args:
        kind: the class.
        over: the fields to set instead.

    Returns:
        The state.
    """
    hints = typing.get_type_hints(kind)
    fields = {f.name: sample(hints[f.name]) for f in dataclasses.fields(kind)}
    return kind(**{**fields, **over})


def tags_of(kind: type) -> Sequence[kinds.Tag]:
    """Say the tags a class's states can have.

    Args:
        kind: a class.

    Returns:
        Its ``tag``, or each tag its ``tag`` field may hold; none for a class
        that is no state.
    """
    hint = typing.get_type_hints(kind).get("tag")
    if typing.get_origin(hint) is typing.Literal:
        return typing.get_args(hint)
    held = getattr(kind, "tag", None)
    return [held] if isinstance(held, kinds.Tag) else []


def every() -> Iterator[tuple[kinds.Tag, object]]:
    """Make one state of every tag.

    Yields:
        Each tag and its state.
    """
    found = {
        kind: None
        for module in MODULES
        for kind in vars(module).values()
        if isinstance(kind, type) and dataclasses.is_dataclass(kind)
    }
    for kind in found:
        literal = "tag" in {f.name for f in dataclasses.fields(kind)}
        for tag in tags_of(kind):
            yield tag, made(kind, {"tag": tag} if literal else {})
