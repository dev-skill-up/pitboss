"""The parser: the only code that reads GitHub data.

It returns one state, or Unparseable. Anything it cannot map to a known value is
an ``Unparseable`` that names the input and the field. No I/O.
"""

from collections.abc import Sequence

from . import states as s
from .classify import named
from .reading import Bad, joined, object_of, one, unparseable
from .fields import text_of, text_or_empty, whole
from .seen import Gates as Gates
from .seen import Texts as Texts
from .seen import look, refs


def pull(
    texts: Texts, repo: str, wanted: int, gates: Gates = Gates()
) -> s.PullState | s.Unparseable:
    """Read a PR into its state.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        wanted: the number asked for, said in an ``Unparseable``.
        gates: holds and pressure.

    Returns:
        Its one state, or ``Unparseable``.
    """
    try:
        return named(look(texts, repo, gates))
    except Bad as bad:
        return unparseable(bad, wanted)


def open_numbers(text: str) -> Sequence[int] | s.Unparseable:
    """Read a list of PRs into their numbers.

    Args:
        text: the answer.

    Returns:
        The numbers, or ``Unparseable``.
    """
    try:
        return [whole(s.Source.LIST, x, "number") for x in joined(s.Source.LIST, text)]
    except Bad as bad:
        return unparseable(bad, 0)


def head_of(text: str) -> str:
    """Read the head sha of a PR answer, for the caller to ask for its checks.

    Args:
        text: the answer.

    Returns:
        The sha, empty when it cannot be read (``pull`` then says why).
    """
    try:
        data = one(s.Source.PULL, text)
        return text_of(
            s.Source.PULL, object_of(s.Source.PULL, "head", data.get("head")), "sha"
        )
    except Bad:
        return ""


def refs_of(text: str, repo: str) -> Sequence[s.Ref]:
    """Read the tickets a PR answer says it fixes, for the caller to read them.

    Args:
        text: the answer.
        repo: ``owner/name``.

    Returns:
        The tickets, none when the answer cannot be read (``pull`` then says why).
    """
    try:
        return refs(
            text_or_empty(s.Source.PULL, one(s.Source.PULL, text), "body"), repo
        )
    except Bad:
        return []
