"""What a PR waits for, read from its body, its trusted comments and its tickets."""

from collections.abc import Sequence

from . import blocking
from . import handles
from .bad import Bad
from .fields import text_or_empty
from .kinds import Source
from .reading import joined, one
from .thread import trusted_bodies


def texts_of(
    pull: str, comments: str, tickets: Sequence[tuple[handles.Ref, str]]
) -> Sequence[tuple[str, str]]:
    """Read the body of the PR, of each trusted comment and of each ticket.

    Args:
        pull: the PR answer.
        comments: its comments answer.
        tickets: each ticket it fixes and that ticket's answer.

    Returns:
        Each text with the repository its bare ``#N`` means.
    """
    repo = one(Source.PULL, pull)
    own = [
        (t.repo, text_or_empty(Source.ISSUE, one(Source.ISSUE, x), "body"))
        for t, x in tickets
    ]
    said = trusted_bodies(joined(Source.COMMENTS, comments))
    return [
        ("", text_or_empty(Source.PULL, repo, "body")),
        *[("", x) for x in said],
        *own,
    ]


def wanted(
    pull: str, comments: str, tickets: Sequence[tuple[handles.Ref, str]], repo: str
) -> Sequence[handles.Ref]:
    """Read the items a PR, its trusted comments or its tickets wait for.

    Args:
        pull: the PR answer.
        comments: its comments answer.
        tickets: each ticket it fixes and that ticket's answer.
        repo: ``owner/name`` of the PR.

    Returns:
        The items, none when an answer cannot be read (``pull`` then says why).
    """
    try:
        found = texts_of(pull, comments, tickets)
    except Bad:
        return []
    refs = {r for where, x in found for r in blocking.stated(x, where or repo)}
    return sorted(refs, key=lambda r: (r.repo, r.number))
