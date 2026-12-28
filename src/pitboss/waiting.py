"""What a PR waits for, read from its body, its trusted comments and its tickets."""

from collections.abc import Sequence

from . import blocking
from . import handles
from .bad import Bad
from .fields import text_or_empty, whole
from .kinds import Source
from .reading import joined, one
from .thread import trusted_bodies
from .trust import Commented, vouched


def texts_of(
    pull: str, commented: Commented, tickets: Sequence[tuple[handles.Ref, str]]
) -> Sequence[tuple[str, str]]:
    """Read the body of the PR, of each trusted comment and of each ticket.

    Args:
        pull: the PR answer.
        commented: its comments and their authors' access (keyword: trust).
        tickets: each ticket it fixes and that ticket's answer.

    Returns:
        Each text with the repository its bare ``#N`` means.
    """
    repo = one(Source.PULL, pull)
    own = [
        (t.repo, text_or_empty(Source.ISSUE, one(Source.ISSUE, x), "body"))
        for t, x in tickets
    ]
    writers = vouched(commented.permissions)
    said = trusted_bodies(joined(Source.COMMENTS, commented.comments), writers)
    return [
        ("", text_or_empty(Source.PULL, repo, "body")),
        *[("", x) for x in said],
        *own,
    ]


def wanted(
    pull: str,
    commented: Commented,
    tickets: Sequence[tuple[handles.Ref, str]],
    repo: str,
) -> Sequence[handles.Ref]:
    """Read the items a PR, its trusted comments or its tickets wait for.

    Args:
        pull: the PR answer.
        commented: its comments and their authors' access (keyword: trust).
        tickets: each ticket it fixes and that ticket's answer.
        repo: ``owner/name`` of the PR.

    Returns:
        The items, none when an answer cannot be read (``pull`` then says why);
        never a ticket the PR fixes (pitboss#719) nor the PR itself, however a text
        names it (pitboss#755): it waits on neither.
    """
    try:
        found = texts_of(pull, commented, tickets)
        number = whole(Source.PULL, one(Source.PULL, pull), "number")
    except Bad:
        return []
    own = {handles.ticket_ref(repo, number), *(t for t, _ in tickets)}
    return blocking.ordered(
        r
        for where, x in found
        for r in blocking.stated(x, where or repo)
        if r not in own
    )
