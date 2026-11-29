"""The state of a ticket: closed, needing a PR, or having one."""

import re
from collections.abc import Mapping, Sequence

from . import states as s
from .refusal import unparseable
from .ticketed import LABELS
from .bad import Bad, Fields
from .fields import one_of, text_of, text_or_empty, whole
from .reading import items, joined, one

STATES = {"open", "closed"}
PRIORITIES = {label: p for p, label in LABELS.items()}
HEADING = "## Done when"
MARKER = re.compile(r"(?:[-*]|\d+\.)\s+")
EVIDENCE = re.compile(r"(?P<claim>.+?) \(evidence: `(?P<evidence>.+)`\)")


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
        s.Source.ISSUE,
        "state",
        text_of(s.Source.ISSUE, data, "state"),  # noqa: SLD801
        STATES,  # noqa: SLD801
    )
    fixed = by.get(s.Ref(repo=repo, number=n))
    if state == "closed":
        return s.TicketClosed(number=n)
    if fixed is None:
        return unfixed(data, n)
    return s.TicketHasPr(number=n, pull=fixed)


def unfixed(data: Mapping[str, object], n: int) -> s.TicketState:
    """Read an open ticket that no PR fixes.

    Args:
        data: the issue.
        n: its number.

    Returns:
        ``Unprioritized`` when it has no priority label, else ``TicketNeedsPr``.
    """
    priority = priority_of(data)
    if priority is None:
        return s.Unprioritized(number=n)
    return s.TicketNeedsPr(number=n, form=form_of(data, priority))


def priority_of(data: Mapping[str, object]) -> s.Priority | None:
    """Read the priority label of a ticket.

    Args:
        data: the issue.

    Returns:
        The one priority label it carries, none when it carries none.

    Raises:
        Bad: when it carries more than one.
    """
    named = {
        text_of(s.Source.ISSUE, row, "name")  # noqa: SLD801
        for row in items(s.Source.ISSUE, "labels", data.get("labels"))
    }
    found = sorted(named & PRIORITIES.keys())
    if len(found) > 1:
        raise Bad(s.Source.ISSUE, "labels", ",".join(sorted(named)))
    return PRIORITIES[found[0]] if found else None


def claim_of(line: str) -> s.Claim:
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
        return s.Claim(claim=text, evidence="")
    return s.Claim(claim=found["claim"], evidence=found["evidence"])


def body_of(text: str) -> tuple[str, Sequence[s.Claim]]:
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
    after = lines[at + 1 :]
    ends = [i for i, line in enumerate(after) if line.startswith("#") or line == "---"]
    section = after[: ends[0]] if ends else after
    return "\n".join(lines[:at]).strip(), [claim_of(x) for x in section if x.strip()]


def form_of(data: Mapping[str, object], priority: s.Priority) -> s.TicketForm:
    """Read what an open ticket says of itself.

    Args:
        data: the issue.
        priority: the one it carries.

    Returns:
        Its title, priority, text and claims.
    """
    text, claims = body_of(text_or_empty(s.Source.ISSUE, data, "body"))  # noqa: SLD801
    return s.TicketForm(
        title=text_or_empty(s.Source.ISSUE, data, "title"),  # noqa: SLD801
        priority=priority,
        body=text,
        done_when=claims,
    )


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
