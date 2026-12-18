"""The commands.

``next``, ``pressure``, ``act`` (a PR), ``act-ticket`` and ``file-ticket``.
"""

import argparse
from collections.abc import Mapping, Sequence

from . import (
    actions,
    ambients,
    arguments,
    blocking,
    blocks,
    branch_command,
    census,
    dispatch,
    expand_command,
    filing,
    handles,
    hub,
    in_flight,
    inspecting,
    machine,
    overdue,
    parse,
    pinning,
    pins_cli,
    pressing,
    pressure,
    pull_numbers,
    ranking,
    ready,
    reopening,
    repos,
    slots,
    tickets,
)
from . import states as s
from . import any_state, kinds, outcomes, worktrees


def read_pull(
    run: hub.Runner, repo: str, number: int, gates: parse.Gates
) -> s.PullState | kinds.Unparseable:
    """Read one PR into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the PR.
        gates: holds and pressure.

    Returns:
        Its state.
    """
    return parse.pull(hub.fetch(run, repo, number), repo, number, gates)


def watched_pull(
    run: hub.Runner, repo: str, number: int, gates: parse.Gates
) -> any_state.State:
    """Read one PR into its state, as ``Overdue`` when it waited too long.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the PR.
        gates: holds, pressure and the time.

    Returns:
        Its state.
    """
    texts = hub.fetch(run, repo, number)
    found = parse.pull(texts, repo, number, gates)
    return overdue.gate_all([found], overdue.time_of_answer(texts.pull), gates.now)[0]


def read_open(
    run: hub.Runner, repo: str, gates: parse.Gates
) -> tuple[tickets.Pulls, handles.Listed]:
    """Read every open PR into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        Their states, and the tickets each says it fixes in the list.
    """
    found = pull_numbers.pull_numbers(
        hub.at(run, "repos", repo, "pulls?state=open"), repo
    )
    if isinstance(found, kinds.Unparseable):
        return [found], handles.unlisted()
    return [read_pull(run, repo, n, gates) for n in found], found


def answers_of(run: hub.Runner, text: str, repo: str) -> Mapping[handles.Ref, str]:
    """Read each item the tickets of an answer state they wait for.

    Args:
        run: runs ``gh``.
        text: the issues answer.
        repo: ``owner/name`` of the tickets.

    Returns:
        Each item's issue answer.
    """
    return dict(hub.items(run, tickets.wanted_by(text, repo)))


def known_of(
    run: hub.Runner, text: str, repo: str, listed: handles.Listed
) -> handles.Known:
    """Read what the tickets of an answer name, and what holds them.

    That is the timelines of reopened ones and the repository's labels (in-flight).

    Args:
        run: runs ``gh``.
        text: the issues answer.
        repo: ``owner/name`` of the tickets.
        listed: the tickets each open PR says it fixes in the list.

    Returns:
        What was read.
    """
    return handles.Known(
        answers=answers_of(run, text, repo),
        plans=filing.read_plans(run, tickets.staged_by(text, repo)),
        timelines=dict(hub.under(run, reopening.reopened_in(text, repo), "timeline")),
        listed=listed,
        flight=in_flight.flight_of(hub.at(run, "repos", repo, "labels?per_page=100")),
    )


def listing(
    run: hub.Runner, repo: str, gates: parse.Gates, text: str
) -> Sequence[any_state.State]:
    """Read every open PR and ticket into its state.

    A state that waited longer than its bound is read as ``Overdue``.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds, pressure and the time.
        text: the open issues answer.

    Returns:
        Their states.
    """
    pulls, listed = read_open(run, repo, gates)
    known = known_of(run, text, repo, listed)
    pressed = pressure.GATE[gates.pressure]
    found = [*pulls, *map(pressed, tickets.ticket_states(text, repo, pulls, known))]
    return overdue.gate_all(found, overdue.updates(text), gates.now)


def read_ticket(
    run: hub.Runner, repo: str, number: int, gates: parse.Gates
) -> any_state.State | None:
    """Read one ticket into its state, as ``Overdue`` when it waited too long.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the ticket.
        gates: holds, pressure and the time.

    Returns:
        Its state, none for a closed ticket: it is no work item.
    """
    text = hub.at(run, "repos", repo, f"issues/{number}")
    pulls, listed = read_open(run, repo, gates)
    known = known_of(run, text, repo, listed)
    ref = handles.ticket_ref(repo, number)
    found = tickets.issue(text, ref, pulls, known)
    if found is None:
        return None
    return overdue.gate_all(
        [pressure.GATE[gates.pressure](found)], overdue.time_of_answer(text), gates.now
    )[0]


READS = {
    "act": watched_pull,
    "act-ticket": read_ticket,
    "impossible": watched_pull,
    "impossible-ticket": read_ticket,
}
# The commands that say only the owner's states: the rule decides, not the command.
OWNERS = frozenset({"impossible", "impossible-ticket"})


def holding(
    options: argparse.Namespace, call: hub.Runner, repo: str
) -> tuple[ranking.Holding, str]:
    """Read one repository for ``next``: its runners, then its PRs and tickets.

    The runners are said when they hold, and they make the gates the items are
    read under.

    Args:
        options: the command line.
        call: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        What the repository holds, and the lines of its runners, each ended.
    """
    pressed = pressing.read(options, call, repo)
    said = census.never_started_lines(pressed.never_started)
    if pressed.state is not None:
        said = f"{census.runners_line(repo, pressed.state)}\n{said}"
    return ranking.read_repository(call, repo, listing, pressed.gates), said


def next_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """Print the next action and brief of each open PR and ticket, as one list.

    The items of every repository named by ``--repo`` are in the one order of work,
    ``ranking.ordered`` (pitboss#654); each idle slot of ``--slots`` comes first
    (keyword: idle-slot), then the state of the runners of each repository, when it
    holds.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: runs ``git``, for the worktrees.

    Returns:
        The exit status.
    """
    read = [holding(options, call, repo) for repo in options.repo]
    items = ranking.ordered([found for found, _ in read])
    print(slots.lines(options, ranking.ready(items)), end="")
    print("".join(said for _, said in read), end="")
    print(census.worktree_lines(worktrees.stale_across(options, call, git)), end="")
    for line in map(ranking.line, items):
        print(line)
    return 0


PITBOSS = "dev-skill-up/pitboss"


def owned_only(
    do: kinds.Do, state: any_state.State, ask: actions.Ask, edge: actions.Hub
) -> outcomes.Outcome:
    """Refuse a state that is not the owner's, for the commands that say only those.

    Args:
        do: what the machine named.
        state: unused.
        ask: unused.
        edge: unused.

    Returns:
        ``Refused``.
    """
    return outcomes.Refused(do=do, why="only a state of the owner's is said here")


def edge_of(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> Mapping[kinds.Do, actions.Hub]:
    """Make the edge each action writes through, the GitHub of the repository else.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        ``git`` for a push, the pins-check for a relock's merge, pitboss's own
        repository for the ticket of an input that could not be read.
    """
    github = blocks.github_of(options, call)
    relocking = pinning.relocking(options, github, git)
    return {
        kinds.Action.PUSH: hub.Git(_run=git),
        kinds.Action.MERGE_RELOCK: relocking,
        kinds.Action.GATE_RELOCK: relocking,
        kinds.Action.FILE_BUG: hub.Github(_repo=PITBOSS, _run=call),
    }


def act_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """Run the next action of a PR or a ticket.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        1 when the action was refused or failed, else 0.
    """
    pressed = pressing.read(options, call, options.repo)
    gates = pressed.gates
    state = READS[options.command](call, options.repo, options.number, gates)
    if state is None:
        print("closed: no work item, nothing to do")
        return 0
    step = machine.next_rule(state).do
    edge = edge_of(options, call, git).get(step, blocks.github_of(options, call))
    how = pressing.stepping(step, pressed.state, dispatch.run)
    how = {True: how, False: owned_only}[
        options.command not in OWNERS or isinstance(step, kinds.Owner)
    ]
    outcome = how(step, state, asked(options), edge)
    print(outcome)
    return int(
        isinstance(outcome, outcomes.Refused | outcomes.Failed | outcomes.Unpinned)
    )


def asked(options: argparse.Namespace) -> actions.Ask:
    """Read what the caller gives besides the state.

    Args:
        options: the command line.

    Returns:
        The ask.
    """
    return actions.Ask(
        text=options.text,
        verdict=arguments.VERDICTS.get(options.verdict),
        ruling=arguments.RULINGS.get(options.ruling),
        plan=arguments.GRADES.get(options.plan),
        execution=tuple(arguments.GRADES[g] for g in options.execution),
        branch=options.branch,
        on=tuple(blocking.items_of(options.on, options.repo)),
        overlap_check=options.overlap_check.strip(),
        quarantine_check=options.quarantine_check.strip(),
        race_check=options.race_check.strip(),
    )


REPO_COMMANDS = {
    **blocks.commands(asked),
    "file-ticket": filing.file_command,
    "act": act_command,
    "act-ticket": act_command,
    "impossible": act_command,
    "impossible-ticket": act_command,
}
COMMANDS = {
    **REPO_COMMANDS,
    "expand": expand_command.expand_command,
    "pressure": pressing.pressure_command,
    "stale-branches": branch_command.stale_branches_command,
    "clean-worktrees": worktrees.clean_worktrees_command,
    "act-worktree": worktrees.act_worktree_command,
    **ready.commands(parse.pull, asked, dispatch.run),
    "next": next_command,
    "act-slot": slots.act_slot_command,
    "lint": pins_cli.lint_command,
    **inspecting.commands(
        inspecting.Reading(
            listing=listing, live=repos.live_names, issues=ranking.open_issues
        )
    ),
}


HERE = ambients.Ambient(shell=hub.call_shell)


def main(
    argv: Sequence[str] | None = None,
    call: hub.Runner = hub.call_gh,
    git: hub.Runner = hub.call_git,
    ambient: ambients.Ambient = HERE,
) -> int:
    """Run a command.

    Args:
        argv: the arguments, ``sys.argv`` by default.
        call: runs ``gh``.
        git: runs ``git``.
        ambient: what the process knows besides GitHub and git.

    Returns:
        The exit status.
    """
    options = arguments.command_line(REPO_COMMANDS.keys()).parse_args(argv)
    options.shell = ambient.shell
    options.bats = ambient.bats
    options.bats_in = ambient.bats_in
    options.now = ambient.now
    return COMMANDS[options.command](options, call, git)
