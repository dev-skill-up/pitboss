"""The order of work across the repositories of a project (keyword: rank).

Each repository is read by the same parse as ``next``; the open issues answer it
was read from also says each item's priority label and when it was opened. The
items of every repository are then ranked as one list: work before reports, then
p0, p1, p2 and no priority (p3 never), then a PR's step before a ticket's new PR,
then the oldest first.
"""

import argparse
import dataclasses
import datetime
import functools
import pathlib
from collections.abc import Callable, Mapping, Sequence

from . import briefs, census, hub, kinds, machine, tickets
from . import ticket_states as t
from .any_state import State
from .bad import Bad
from .fields import moment, whole
from .handles import Ref
from .reading import joined
from .refusal import unparseable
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


StatesReader = Callable[[hub.Runner, str, Gates, str], Sequence[State]]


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


def orders(text: str, repo: str) -> Mapping[Ref, Order] | kinds.Unparseable:
    """Read the priority label and the age of each open issue and PR.

    Args:
        text: the open issues answer, whose rows hold the PRs too.
        repo: ``owner/name``.

    Returns:
        Each item's order, or ``Unparseable``.
    """
    try:
        return {
            Ref(repo=repo, number=whole(ISSUE, x, "number")): Order(
                priority=tickets.priority_of(x), created=moment(ISSUE, x, "created_at")
            )
            for x in joined(ISSUE, text)
        }
    except Bad as bad:
        return unparseable(bad, 0)


def fixed(state: State) -> Sequence[Ref]:
    """Say the tickets whose priority a state takes besides its own.

    Args:
        state: the state.

    Returns:
        The tickets a PR fixes; none for a ticket.
    """
    match state:
        case (
            t.Numbered()
            | t.TicketNeedsPr()
            | t.TicketHasPr()
            | t.TicketBlocked()
            | t.TicketConditional()
            | t.TicketSplit()
            | t.TicketPressed()
            | kinds.Unparseable()
        ):
            return []
        case _:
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
    own = known.get(Ref(repo=repo, number=census.number_of(state)), UNREAD)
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
        do is kinds.Action.REPORT,
        PLACES[item.order.priority],
        do is kinds.Action.PR_CREATE,
        item.order.created,
    )


def rank(found: Sequence[Holding]) -> Sequence[Ranked]:
    """Rank the items of every repository as one list, leaving p3 out.

    Args:
        found: what each repository holds.

    Returns:
        The items, the next one to work first; an issues answer that cannot be
        read adds its ``Unparseable``.
    """
    read = [(x.repo, orders(x.issues, x.repo)) for x in found]
    known = {
        k: v
        for _, m in read
        if not isinstance(m, kinds.Unparseable)
        for k, v in m.items()
    }
    items: list[tuple[str, State]] = [
        *((x.repo, s) for x in found for s in x.states),
        *((r, m) for r, m in read if isinstance(m, kinds.Unparseable)),
    ]
    placed = [position(r, s, known) for r, s in items]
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


def line(item: Ranked) -> str:
    """Say one item: its priority, its repository, its action and its brief.

    Args:
        item: the item.

    Returns:
        The line.
    """
    brief = census.reported(item.state, briefs.brief(item.state))
    return f"{word(item.order.priority)} {item.repo} {brief}"


def open_issues(run: hub.Runner, repo: str) -> str:
    """Ask for the open issues of a repository, its PRs among them.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        The answer.
    """
    return hub.at(run, "repos", repo, "issues?state=open")


def read_repository(run: hub.Runner, repo: str, listing: StatesReader) -> Holding:
    """Read every open PR and ticket of a repository by the parse of ``next``.

    Runner pressure is not read: it holds only a write, and is read before one.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        listing: reads the states, given the open issues answer.

    Returns:
        The states and the answer, read once.
    """
    text = open_issues(run, repo)
    gates = Gates(hold=False, pressure=False)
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
        options: the command line; ``project`` is a file naming the project's
            repositories, ``owner/name`` each.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    names = pathlib.Path(options.project).read_text().split()
    found = rank([read_repository(call, n, listing) for n in names])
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
