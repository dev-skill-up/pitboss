"""The state of a ticket: closed, needing a PR, or having one."""

import re
from collections.abc import Mapping, Sequence

from . import states as s
from .ticket_states import (
    TicketConditional,
    TicketBlocked,
    LowPriority,
    TicketHasPr,
    TicketState,
    Unprioritized,
)
from . import handles
from . import kinds
from . import blocking
from . import splitting
from . import in_flight, priorities, reopening, ticketed
from .refusal import unparseable
from .bad import Bad, Fields
from .fields import one_of, text_of, text_or_empty, whole
from .reading import joined, one

Pulls = Sequence[s.PullState | kinds.Unparseable]
STATES = {"open", "closed"}
PRIORITIES = priorities.PRIORITIES
priority_of = priorities.priority_of
HEADING = "## Done when"
MARKER = re.compile(r"(?:[-*]|\d+\.)\s+")
EVIDENCE = re.compile(r"(?P<claim>.+?) \(evidence: `(?P<evidence>.+)`\)")


def issue_text(data: Mapping[str, object], field: str) -> str:
    """Read a string field of an issue.

    Args:
        data: the issue.
        field: the field.

    Returns:
        The string.
    """
    return text_of(kinds.Source.ISSUE, data, field)


def issue_empty(data: Mapping[str, object], field: str) -> str:
    """Read a string field of an issue that GitHub leaves null when empty.

    Args:
        data: the issue.
        field: the field.

    Returns:
        The string, empty for null.
    """
    return text_or_empty(kinds.Source.ISSUE, data, field)


def fixes(pulls: Sequence[s.PullState]) -> Mapping[handles.Ref, int]:
    """Say which open PR fixes which ticket.

    Args:
        pulls: the open PRs as read.

    Returns:
        Each ticket a PR says it fixes, with that PR's number.
    """
    out: dict[handles.Ref, int] = {}
    for each in pulls:
        out.update({ref: each.pr.number for ref in each.pr.fixes})
    return out


def ticket(
    data: Mapping[str, object],
    repo: str,
    by: Mapping[handles.Ref, int],
    known: handles.Known = handles.Known(),
) -> TicketState | None:
    """Read a ticket.

    Args:
        data: the issue.
        repo: ``owner/name``.
        by: which open PR fixes which ticket.
        known: what was read of the items the ticket names.

    Returns:
        Its state, none for a closed ticket: it is no work item.
    """
    n = whole(kinds.Source.ISSUE, data, "number")
    state = one_of(kinds.Source.ISSUE, "state", issue_text(data, "state"), STATES)
    ref = handles.ticket_ref(repo, n)
    fixed = by.get(ref)
    if state == "closed":
        return None
    if fixed is None:
        return unfixed(data, ref, known)
    return TicketHasPr(number=n, pull=fixed)


def unfixed(data: Fields, ref: handles.Ref, known: handles.Known) -> TicketState:
    """Read an open ticket that no PR fixes, by its priority label.

    Args:
        data: the issue.
        ref: the ticket.
        known: what was read of the items the ticket names.

    Returns:
        ``Unprioritized`` unlabeled, ``LowPriority`` for p3, else ``worked``'s state.
    """
    match priority_of(data):
        case None:
            return Unprioritized(number=ref.number)
        case ticketed.Priority.LOW:
            return LowPriority(number=ref.number)
        case priority:
            return worked(data, ref, priority, known)


def worked(
    data: Fields, ref: handles.Ref, priority: ticketed.Priority, known: handles.Known
) -> TicketState:
    """Read an open ticket that no PR fixes, labeled p0, p1 or p2.

    Args:
        data: the issue.
        ref: the ticket.
        priority: its priority label.
        known: what was read of the items the ticket names.

    Returns:
        A step (``TicketSplit``), a piece (``TicketPiece``), waiting for open items
        (``TicketBlocked``) or for words (``TicketConditional``), else ``reopening``'s.
    """
    split = splitting.split_of(ref.number, form_of(data, priority), ref.repo, known)
    if split:
        return split
    named = wanted(data, ref.repo)
    waits = blocking.open_among(known.answers, named)
    if waits:
        return TicketBlocked(number=ref.number, refs=waits)
    said = [] if named else blocking.conditions(issue_empty(data, "body"))
    if said:
        return TicketConditional(number=ref.number, conditions=said)
    return reopening.state_of(data, ref, known, form_of(data, priority))


def body_text(text: str) -> str:
    """Read the body of one ticket.

    Args:
        text: the issue answer.

    Returns:
        Its body, empty when it has none.
    """
    return issue_empty(one(kinds.Source.ISSUE, text), "body")


def wanted(data: Mapping[str, object], repo: str) -> Sequence[handles.Ref]:
    """Read the items a ticket states it cannot be worked on until.

    Args:
        data: the issue.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        The items, none when its body cannot be read.
    """
    try:
        return blocking.stated(issue_empty(data, "body"), repo)
    except Bad:
        return []


def pieces_of(data: Mapping[str, object], repo: str) -> Sequence[handles.Ref]:
    """Read the items a ticket says it is a piece of.

    Args:
        data: the issue.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        The items, none when its body cannot be read.
    """
    try:
        return splitting.parents(issue_empty(data, "body"), repo)
    except Bad:
        return []


def rows_of(text: str) -> Sequence[Fields]:
    """Read an answer into its issues that are not PRs.

    Args:
        text: the answer.

    Returns:
        The tickets.
    """
    return [x for x in joined(kinds.Source.ISSUE, text) if "pull_request" not in x]


def wanted_by(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the items the open tickets of a list state they wait for.

    Args:
        text: the answer.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        The items, once each; none when the answer cannot be read.
    """
    try:
        return blocking.ordered(
            r for x in rows_of(text) for r in (*wanted(x, repo), *pieces_of(x, repo))
        )
    except Bad:
        return []


def staged_of(data: Mapping[str, object], repo: str) -> Sequence[handles.Ref]:
    """Read the items a ticket says it is a numbered step of.

    Args:
        data: the issue.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        The items, none when its body cannot be read.
    """
    try:
        return splitting.staged(issue_empty(data, "body"), repo)
    except Bad:
        return []


def staged_by(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the items the open tickets of a list say they are a numbered step of.

    Args:
        text: the answer.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        The items, once each; none when the answer cannot be read.
    """
    try:
        return blocking.ordered(r for x in rows_of(text) for r in staged_of(x, repo))
    except Bad:
        return []


def claim_of(line: str) -> ticketed.Claim:
    """Read one line of the Done-when.

    A line may open with a list marker, and ends with its evidence command in the
    form the composer writes; a line with no evidence has none.

    Args:
        line: the line.

    Returns:
        The claim and its evidence command, empty when the line gives none.
    """
    text = MARKER.sub("", line.strip(), count=1)
    found = EVIDENCE.fullmatch(text)
    if found is None:
        return ticketed.Claim(claim=text, evidence="")
    return ticketed.Claim(claim=found["claim"], evidence=found["evidence"])


def body_of(text: str) -> tuple[str, Sequence[ticketed.Claim]]:
    """Split a ticket's body into its text and its Done-when claims.

    Args:
        text: the body.

    Returns:
        The text before the Done-when and the claims under it, up to the next
        heading or rule; none when it has no Done-when.
    """
    lines = text.splitlines()
    marks = [i for i, line in enumerate(lines) if line == HEADING]
    if not marks:
        return text.strip(), []
    at = marks[-1]
    after = lines[slice(at + 1, None)]
    ends = [i for i, line in enumerate(after) if line.startswith("#") or line == "---"]
    section = after[: ends[0]] if ends else after
    return "\n".join(lines[:at]).strip(), [claim_of(x) for x in section if x.strip()]


def form_of(
    data: Mapping[str, object], priority: ticketed.Priority
) -> ticketed.TicketForm:
    """Read what an open ticket says of itself.

    Args:
        data: the issue.
        priority: the one it carries.

    Returns:
        Its title, priority, text and claims.
    """
    text, claims = body_of(issue_empty(data, "body"))
    return ticketed.TicketForm(
        title=issue_empty(data, "title"),
        priority=priority,
        body=text,
        done_when=claims,
    )


def ticket_states(
    text: str,
    repo: str,
    pulls: Pulls,
    known: handles.Known = handles.Known(),
) -> Sequence[TicketState | kinds.Unparseable]:
    """Read a list of issues into the states of the tickets among them.

    Args:
        text: the answer.
        repo: ``owner/name``.
        pulls: the open PRs as read; a ticket's state is not known while the
            list of them is unparseable.
        known: what was read of the items the tickets name.

    Returns:
        One state for each ticket (an issue that is not a PR).
    """
    try:
        rows = rows_of(text)
    except Bad as bad:
        return [unparseable(bad, 0)]
    read = [one_ticket(x, repo, pulls, known) for x in rows]
    return [x for x in read if x is not None]


def one_ticket(
    data: Fields,
    repo: str,
    pulls: Pulls,
    known: handles.Known = handles.Known(),
) -> TicketState | kinds.Unparseable | None:
    """Read one ticket of a list; an unparseable PR holds only those it names.

    Args:
        data: the issue.
        repo: ``owner/name``.
        pulls: the open PRs as read.
        known: what was read of the items the ticket names.

    Returns:
        Its state, or ``Unparseable``; none for a closed ticket.

    Raises:
        Bad: when the list of open PRs cannot be read.
    """
    unread = [p.number for p in pulls if isinstance(p, kinds.Unparseable)]
    good = [p for p in pulls if not isinstance(p, kinds.Unparseable)]
    named = {ref: n for n in unread for ref in known.listed.get(n, ())}
    try:
        if 0 in unread:
            raise Bad(kinds.Source.PULL, "fixes", "the open PRs are unparseable")
        state = ticket(data, repo, {**named, **fixes(good)}, known)
        return in_flight.held(state, in_flight.flights(known.labels, repo, pulls))
    except Bad as bad:
        found = data.get("number")
        n = found if isinstance(found, int) else 0
        return unparseable(bad, n)


def issue(
    text: str,
    asked: handles.Ref,
    pulls: Pulls,
    known: handles.Known = handles.Known(),
) -> TicketState | kinds.Unparseable | None:
    """Read one ticket.

    Args:
        text: the answer.
        asked: the ticket asked for.
        pulls: the open PRs as read.
        known: what was read of the items the ticket names.

    Returns:
        Its state, or ``Unparseable``; none for a closed ticket.
    """
    try:
        data = one(kinds.Source.ISSUE, text)
    except Bad as bad:
        return unparseable(bad, asked.number)
    return one_ticket(data, asked.repo, pulls, known)
