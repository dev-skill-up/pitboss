"""The state of a ticket: closed, needing a PR, or having one."""

from collections.abc import Mapping, Sequence

from . import states as s
from .refusal import unparseable
from .bad import Bad, Fields
from .fields import one_of, text_of, text_or_empty, whole
from .reading import joined, one

STATES = {"open", "closed"}


def fixes(pulls: Sequence[s.PullState]) -> Mapping[s.Ref, int]:
    """Say which open PR fixes which ticket.

    Args:
        pulls: the open PRs as read.

    Returns:
        Each ticket a PR says it fixes, with that PR's number.
    """
    out: dict[s.Ref, int] = {}
    for each in pulls:
        out.update({ref: each.pr.number for ref in each.pr.fixes})
    return out


def ticket(
    data: Mapping[str, object], repo: str, by: Mapping[s.Ref, int]
) -> s.TicketState:
    """Read a ticket.

    Args:
        data: the issue.
        repo: ``owner/name``.
        by: which open PR fixes which ticket.

    Returns:
        Its state.
    """
    n = whole(s.Source.ISSUE, data, "number")
    state = one_of(
        s.Source.ISSUE, "state", text_of(s.Source.ISSUE, data, "state"), STATES
    )
    title = text_or_empty(s.Source.ISSUE, data, "title")
    fixed = by.get(s.Ref(repo=repo, number=n))
    if state == "closed":
        return s.TicketClosed(number=n)
    if fixed is None:
        return s.TicketNeedsPr(number=n, title=title)
    return s.TicketHasPr(number=n, pull=fixed)


def ticket_states(
    text: str,
    repo: str,
    pulls: Sequence[s.PullState | s.Unparseable],  # noqa: SLD801
) -> Sequence[s.TicketState | s.Unparseable]:
    """Read a list of issues into the states of the tickets among them.

    Args:
        text: the answer.
        repo: ``owner/name``.
        pulls: the open PRs as read; a ticket's state is not known while one is
            unparseable.

    Returns:
        One state for each ticket (an issue that is not a PR).
    """
    try:
        rows = [x for x in joined(s.Source.ISSUE, text) if "pull_request" not in x]
    except Bad as bad:
        return [unparseable(bad, 0)]
    return [one_ticket(x, repo, pulls) for x in rows]


def one_ticket(
    data: Fields,
    repo: str,
    pulls: Sequence[s.PullState | s.Unparseable],  # noqa: SLD801
) -> s.TicketState | s.Unparseable:
    """Read one ticket of a list.

    Args:
        data: the issue.
        repo: ``owner/name``.
        pulls: the open PRs as read.

    Returns:
        Its state, or ``Unparseable``.

    Raises:
        Bad: when the open PRs cannot all be read.
    """
    bad_pulls = [p for p in pulls if isinstance(p, s.Unparseable)]
    good = [p for p in pulls if not isinstance(p, s.Unparseable)]
    try:
        if bad_pulls:
            raise Bad(
                s.Source.PULL, "fixes", f"PR #{bad_pulls[0].number} is unparseable"
            )
        return ticket(data, repo, fixes(good))
    except Bad as bad:
        found = data.get("number")
        n = found if isinstance(found, int) else 0
        return unparseable(bad, n)


def issue(
    text: str,
    repo: str,
    wanted: int,
    pulls: Sequence[s.PullState | s.Unparseable],  # noqa: SLD801
) -> s.TicketState | s.Unparseable:
    """Read one ticket.

    Args:
        text: the answer.
        repo: ``owner/name``.
        wanted: the number asked for.
        pulls: the open PRs as read.

    Returns:
        Its state, or ``Unparseable``.
    """
    try:
        data = one(s.Source.ISSUE, text)
    except Bad as bad:
        return unparseable(bad, wanted)
    return one_ticket(data, repo, pulls)
