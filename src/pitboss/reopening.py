"""A ticket open again after a PR that fixes it merged (pitboss#634).

A merged PR whose body fixes a ticket closes it; a ticket that is open after that
was reopened, and a ticket is never reopened (the owner's ruling, ``SPLIT_ONLY``
in ``machine.py``), so it is the owner's and no PR is opened for it. Its merged
PRs are read from its timeline, which is read only for a ticket GitHub says was
reopened.
"""

from collections.abc import Sequence

from . import blocking, handles, pulls
from .bad import Bad, Fields
from .fields import text_of, text_or_empty, whole
from .kinds import Source
from .reading import joined, object_at
from .ticket_states import TicketNeedsPr, TicketReopened
from .ticketed import TicketForm

ISSUE = Source.ISSUE


def reopened(data: Fields) -> bool:
    """Say whether GitHub says an issue was reopened.

    Args:
        data: the issue.

    Returns:
        Whether its ``state_reason`` is ``reopened``.
    """
    return text_or_empty(ISSUE, data, "state_reason") == "reopened"


def reopened_in(text: str, repo: str) -> Sequence[handles.Ref]:
    """Say the reopened tickets of an issues answer, whose timeline is read.

    Args:
        text: the issues answer, or one issue's.
        repo: ``owner/name``.

    Returns:
        Each reopened ticket; none when the answer cannot be read, which the
        ticket parse reports.
    """
    try:
        rows = [x for x in joined(ISSUE, text) if "pull_request" not in x]
        return [
            handles.Ref(repo=repo, number=whole(ISSUE, x, "number"))
            for x in rows
            if reopened(x)
        ]
    except Bad:
        return []


def merged_fix(event: Fields, ref: handles.Ref) -> Sequence[handles.Ref]:
    """Say the merged PR one timeline event names, when its body fixes the ticket.

    Args:
        event: the event.
        ref: the ticket.

    Returns:
        The PR, or none: an event that is no cross-reference, a cross-reference
        of an issue or of a PR not merged, or a PR whose body fixes another ticket.
    """
    if text_of(ISSUE, event, "event") != "cross-referenced":
        return []
    issue = object_at(ISSUE, object_at(ISSUE, event, "source"), "issue")
    if "pull_request" not in issue:
        return []
    if not text_or_empty(ISSUE, object_at(ISSUE, issue, "pull_request"), "merged_at"):
        return []
    repo = text_of(ISSUE, object_at(ISSUE, issue, "repository"), "full_name")
    if ref not in pulls.refs(text_or_empty(ISSUE, issue, "body"), repo):
        return []
    return [handles.Ref(repo=repo, number=whole(ISSUE, issue, "number"))]


def merged_fixes(answer: str, ref: handles.Ref) -> Sequence[handles.Ref]:
    """Read the merged PRs whose bodies fix a ticket, from its timeline.

    Args:
        answer: the timeline answer of the ticket.
        ref: the ticket.

    Returns:
        Each such PR once, in the order the timeline names them.
    """
    found = [p for x in joined(ISSUE, answer) for p in merged_fix(x, ref)]
    return list(dict.fromkeys(found))


def state_of(
    data: Fields, ref: handles.Ref, known: handles.Known, form: TicketForm
) -> TicketReopened | TicketNeedsPr:
    """Read an open ticket that no open PR fixes and that waits for nothing.

    Args:
        data: the issue.
        ref: the ticket.
        known: what was read of it.
        form: what it says of itself.

    Returns:
        ``TicketReopened`` for a reopened ticket that a merged PR fixes, else
        ``TicketNeedsPr``.
    """
    if reopened(data):
        fixed = merged_fixes(blocking.read_of(known.timelines, ref, "timeline"), ref)
        if fixed:
            return TicketReopened(number=ref.number, pulls=fixed)
    return TicketNeedsPr(number=ref.number, form=form)
