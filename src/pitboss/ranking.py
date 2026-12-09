"""The order of work across the repositories of a project (keyword: rank).

Each repository is read by the same parse as ``next``; the open issues answer it
was read from also says each item's priority label and when it was opened. The
items of every repository are then ranked as one list: an action before what waits,
rests or is the owner's, then
p0, p1, p2 and no priority (p3 never), then a PR's step before a ticket's new PR,
then the oldest first.
"""

import argparse
import dataclasses
import datetime
import functools
from collections.abc import Mapping, Sequence

from . import briefs, census, hub, kinds, machine, numbered, tickets
from .any_state import State
from .bad import Bad, Fields
from .readers import StatesReader
from .fields import moment, whole
from .handles import Ref
from .any_state import Overdue
from .reading import joined
from .runner import Command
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
            Ref(repo=repo, number=whole(ISSUE, row, "number")): Order(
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
    """Place one item: its best priority and its own age.

    Args:
        repo: ``owner/name``.
        state: the state.
        known: the order of every item read, of every repository.

    Returns:
        The item in the order.
    """
    own = known.get(Ref(repo=repo, number=numbered.number_of(state)), UNREAD)
    labels = [known[r].priority for r in fixed(state) if r in known]
    best = min([own.priority, *labels], key=PLACES.__getitem__)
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


def rank(found: Sequence[Holding]) -> Sequence[Ranked]:
    """Rank the items of every repository as one list, leaving p3 out.

    Args:
        found: what each repository holds.

    Returns:
        The items, the next one to work first.
    """
    known = {k: v for x in found for k, v in orders(x.issues, x.repo).items()}
    placed = [position(x.repo, s, known) for x in found for s in x.states]
    return sorted([x for x in placed if x.order.priority is not Priority.LOW], key=key)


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


def ticket_of(state: State) -> bool:
    """Say whether a state is a ticket's.

    Args:
        state: the state.

    Returns:
        Whether it is; an input that could not be read is a ticket's, whose row
        then ranks as unread.
    """
    if isinstance(state, Overdue):
        return ticket_of(state.was)
    return isinstance(state, numbered.NUMBERED)


def ticket_key(item: Ranked) -> tuple[int, datetime.datetime]:
    """Say where a ticket goes among the tickets ``next`` prints (pitboss#616).

    Args:
        item: the ticket.

    Returns:
        Its priority, p0 first and p3 last, then its age, oldest first.
    """
    return PLACES[item.order.priority], item.order.created


def ticket_line(item: Ranked) -> str:
    """Say one ticket as ``next`` does: its action, its brief and its priority label.

    Args:
        item: the ticket.

    Returns:
        The line.
    """
    return f"{said(item.state)}; priority {word(item.order.priority)}"


def listed(repo: str, found: Sequence[State], issues: str, number: int) -> str:
    """Say the items of one repository as ``next`` does, or the one of a number.

    Args:
        repo: ``owner/name``.
        found: the state of each open PR and ticket, PRs first.
        issues: the open issues answer, which says each ticket's label and age.
        number: the item, 0 for all.

    Returns:
        A line for each: the PRs as read, then the tickets by ``ticket_key``.
    """
    chosen = [x for x in found if not number or numbered.number_of(x) == number]
    known = orders(issues, repo)
    placed = [position(repo, x, known) for x in chosen if ticket_of(x)]
    pulls = [said(x) for x in chosen if not ticket_of(x)]
    return "\n".join([*pulls, *map(ticket_line, sorted(placed, key=ticket_key))])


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
    run: hub.Runner, repo: str, listing: StatesReader, now: datetime.datetime
) -> Holding:
    """Read every open PR and ticket of a repository by the parse of ``next``.

    Runner pressure is not read: it holds only a write, and is read before one.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        listing: reads the states, given the open issues answer.
        now: the time, which what waits is measured against.

    Returns:
        The states and the answer, read once.
    """
    text = open_issues(run, repo)
    gates = Gates(hold=False, pressure=False, now=now)
    return Holding(repo=repo, states=listing(run, repo, gates, text), issues=text)


def rank_command(
    listing: StatesReader,
    options: argparse.Namespace,
    call: hub.Runner,
    git: hub.Runner,
) -> int:
    """Print the work of every repository of a project as one list, the next first.

    Args:
        listing: reads one repository's states.
        options: the command line; ``repo`` names the project's repositories,
            ``owner/name`` each, as ``census --repo`` does.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    found = rank(
        [read_repository(call, n, listing, options.now()) for n in options.repo]
    )
    print("\n".join(map(line, found)))
    return 0


def commands(
    listing: StatesReader,
) -> Mapping[str, Command]:
    """Name the command of this module, with what it reads a repository by.

    Args:
        listing: reads one repository's states, given its open issues answer.

    Returns:
        The command by its word.
    """
    return {"rank": functools.partial(rank_command, listing)}
