"""One PR in flight: a ticket waits while a PR of its repository is open (#722).

(keyword: in-flight) A repository declares it with a label of its own named
``one-pr-in-flight`` (the labels of the repository, not of a ticket). Then a ticket
that would open a PR (``TicketNeedsPr``) waits for every open PR of the repository
(``TicketBlocked``), and opens one only when none is open: bats-lang/bats had 20 or
more PRs open, each carrying a regenerated bootstrap/c, so one merge conflicted all
the others. Any other state is as it was.
"""

from collections.abc import Sequence

from . import handles
from .fields import text_of
from .kinds import Source, Unparseable
from .reading import joined
from .states import PullState
from .ticket_states import TicketBlocked, TicketNeedsPr, TicketState

LABEL = "one-pr-in-flight"


def declared(labels: str) -> bool:
    """Say whether a repository declares one PR in flight.

    Args:
        labels: the answer of the repository's labels, every page.

    Returns:
        Whether a label of it is named ``one-pr-in-flight``.
    """
    return any(
        text_of(Source.ISSUE, x, "name") == LABEL for x in joined(Source.ISSUE, labels)
    )


def number_of(pull: PullState | Unparseable) -> int:
    """Name an open PR, read or not.

    Args:
        pull: the PR as read.

    Returns:
        Its number.
    """
    return pull.number if isinstance(pull, Unparseable) else pull.pr.number


def flights(
    labels: str, repo: str, pulls: Sequence[PullState | Unparseable]
) -> Sequence[handles.Ref]:
    """Name the PRs in flight a ticket of the repository waits for.

    Args:
        labels: the answer of the repository's labels.
        repo: ``owner/name``.
        pulls: the open PRs of the repository as read, an unparseable one included.

    Returns:
        Each open PR, by number, when the repository declares one PR in flight;
        none when it does not.
    """
    numbers = sorted({number_of(p) for p in pulls})
    return [handles.ticket_ref(repo, n) for n in numbers] if declared(labels) else []


def held(state: TicketState | None, waits: Sequence[handles.Ref]) -> TicketState | None:
    """Hold a ticket that would open a PR while PRs are in flight.

    Args:
        state: the ticket's state, none for a closed ticket.
        waits: the PRs in flight (``flights``).

    Returns:
        ``TicketBlocked`` on them for ``TicketNeedsPr`` when there are any, else the
        state as it is.
    """
    match state:
        case TicketNeedsPr(number=number) if waits:
            return TicketBlocked(number=number, refs=waits)
        case _:
            return state
