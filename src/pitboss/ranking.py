"""The order of work across the repositories of a project (keyword: rank).

Each repository is read by the parse of ``next``; the open issues answer it
was read from also says each item's priority label and when it was opened. The
items of every repository are then ordered as one list: an action before what waits,
rests or is the owner's, then
p0, p1, p2 and no priority (p3 never), then a PR's step before a ticket's new PR,
then the oldest first.
"""

import dataclasses
import datetime
from collections.abc import Mapping, Sequence

from . import briefs, census, hub, kinds, machine, numbered, tickets
from .any_state import State
from .bad import Bad, Fields
from .readers import StatesReader
from .fields import moment, whole
from .handles import Ref, ticket_ref
from .any_state import Overdue
from .reading import joined
from .seen import Gates
from .ticketed import LABELS, Priority

# An item with no label ranks after p2; p3 is filed, never worked (keyword: rank).
PLACES: Mapping[Priority | None, int] = {
    Priority.HIGHEST: 0,
    Priority.HIGH: 1,
    Priority.NORMAL: 2,
    None: 3,
    Priority.LOW: 4,
}
ISSUE = kinds.Source.ISSUE
# An open relock holds the next relock of every pin, so its step ranks at p0 (#674).
RELOCKS = {kinds.Action.MERGE_RELOCK, kinds.Action.GATE_RELOCK}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """What an issue or PR says of its place in the order of work.

    Attributes:
        priority: its priority label, none when it carries none.
        created: when it was opened.
    """

    priority: Priority | None
    created: datetime.datetime


# An item whose row the issues answer lacks ranks last of its kind.
UNREAD = Order(
    priority=None, created=datetime.datetime.max.replace(tzinfo=datetime.UTC)
)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Holding:
    """What one repository holds: its items' states and the answer they came from.

    Attributes:
        repo: ``owner/name``.
        states: the state of each open PR and ticket.
        issues: the open issues answer, which also says each item's label and age.
    """

    repo: str
    states: Sequence[State]
    issues: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ranked:
    """One item in the order of work.

    Attributes:
        repo: ``owner/name``.
        state: its state.
        order: its priority, the best of its own and of the tickets it fixes, and
            when it was opened.
    """

    repo: str
    state: State
    order: Order


def order_of(row: Fields, repo: str) -> Mapping[Ref, Order]:
    """Read the priority label and the age of one open issue or PR.

    A PR's own labels are not read, as ``next`` reads none: it takes the
    priority of the tickets it fixes.

    Args:
        row: the issue or PR, a row of the open issues answer.
        repo: ``owner/name``.

    Returns:
        Its order; nothing for a row that cannot be read, which then ranks alone
        as unread (the ticket parse already reports a ticket's bad row).
    """
    try:
        found = None if "pull_request" in row else tickets.priority_of(row)
        created = moment(ISSUE, row, "created_at")
        return {
            ticket_ref(repo, whole(ISSUE, row, "number")): Order(
                priority=found, created=created
            )
        }
    except Bad:
        return {}


def orders(text: str, repo: str) -> Mapping[Ref, Order]:
    """Read the priority label and the age of each open issue and PR, row by row.

    Args:
        text: the open issues answer, whose rows hold the PRs too.
        repo: ``owner/name``.

    Returns:
        Each readable item's order; nothing when the answer cannot be read, which
        the ticket parse already reports.
    """
    try:
        rows = joined(ISSUE, text)
    except Bad:
        return {}
    return {k: v for x in rows for k, v in order_of(x, repo).items()}


def fixed(state: State) -> Sequence[Ref]:
    """Say the tickets whose priority a state takes besides its own.

    Args:
        state: the state.

    Returns:
        The tickets a PR fixes; none for a ticket.
    """
    if isinstance(state, Overdue):
        return fixed(state.was)
    if isinstance(state, numbered.NUMBERED):
        return []
    return state.pr.fixes


def position(repo: str, state: State, known: Mapping[Ref, Order]) -> Ranked:
    """Place one item: its best priority and its own age; a relock's step is p0.

    Args:
        repo: ``owner/name``.
        state: the state.
        known: the order of every item read, of every repository.

    Returns:
        The item in the order.
    """
    own = known.get(ticket_ref(repo, numbered.number_of(state)), UNREAD)
    labels = [known[r].priority for r in fixed(state) if r in known]
    relock = [Priority.HIGHEST] if machine.next_rule(state).do in RELOCKS else []
    best = min([own.priority, *relock, *labels], key=PLACES.__getitem__)
    return Ranked(
        repo=repo, state=state, order=Order(priority=best, created=own.created)
    )


def key(item: Ranked) -> tuple[bool, int, bool, datetime.datetime]:
    """Say where an item goes: work first, by priority, PR steps first, oldest first.

    Args:
        item: the item.

    Returns:
        What it is sorted by.
    """
    do = machine.next_rule(item.state).do
    return (
        not isinstance(do, kinds.Action),
        PLACES[item.order.priority],
        do is kinds.Action.PR_CREATE,
        item.order.created,
    )


def ordered(found: Sequence[Holding]) -> Sequence[Ranked]:
    """Order the items of every repository as one list by ``key``, leaving p3 out.

    It is the one order of work: ``next`` prints this list and nothing else orders
    one (pitboss#654).

    Args:
        found: what each repository holds.

    Returns:
        The items, the next one to work first.
    """
    known = {k: v for x in found for k, v in orders(x.issues, x.repo).items()}
    placed = [position(x.repo, s, known) for x in found for s in x.states]
    return sorted([x for x in placed if x.order.priority is not Priority.LOW], key=key)


def worked(state: machine.Tagged) -> bool:
    """Say whether a worker acts on a state: its rule is an action that is no note.

    Args:
        state: the state; only its tag is read.

    Returns:
        Whether it does; a wait, the owner's and ``machine.NOTES`` do not.
    """
    do = machine.next_rule(state).do
    return isinstance(do, kinds.Action) and do not in machine.NOTES


def ready(items: Sequence[Ranked]) -> Sequence[str]:
    """Say the items a worker acts on, as a ledger of slots names them.

    Args:
        items: the order of work.

    Returns:
        Each ``owner/name#number`` whose rule is an action that is no note, in the
        same order (keyword: idle-slot).
    """
    acting = [x for x in items if worked(x.state)]
    return [f"{x.repo}#{numbered.number_of(x.state)}" for x in acting]


def word(priority: Priority | None) -> str:
    """Say a priority as its label.

    Args:
        priority: the priority, none for an item that carries none.

    Returns:
        The label, or ``none``.
    """
    match priority:
        case None:
            return "none"
        case _:
            return LABELS[priority]


def said(state: State) -> str:
    """Say one item's action and brief.

    Args:
        state: its state.

    Returns:
        The words.
    """
    return census.reported(state, briefs.brief(state))


def line(item: Ranked) -> str:
    """Say one item: its priority, its repository, its action and its brief.

    Args:
        item: the item.

    Returns:
        The line.
    """
    return f"{word(item.order.priority)} {item.repo} {said(item.state)}"


def open_issues(run: hub.Runner, repo: str) -> str:
    """Ask for the open issues of a repository, its PRs among them.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        The answer.
    """
    return hub.at(run, "repos", repo, "issues?state=open")


def read_repository(
    run: hub.Runner, repo: str, listing: StatesReader, gates: Gates
) -> Holding:
    """Read every open PR and ticket of a repository by the parse of ``next``.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        listing: reads the states, given the open issues answer.
        gates: holds, the runner pressure of the repository and the time.

    Returns:
        The states and the answer, read once.
    """
    text = open_issues(run, repo)
    return Holding(repo=repo, states=listing(run, repo, gates, text), issues=text)
