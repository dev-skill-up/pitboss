"""Commands: ``next``, ``act`` (a PR), ``act-ticket`` and ``file-ticket``."""

import argparse
import pathlib
import sys
from collections.abc import Mapping, Sequence

from . import (
    actions,
    arguments,
    branch_command,
    dispatch,
    blocking,
    census,
    expansion,
    filing,
    hub,
    machine,
    parse,
    pressure,
    repos,
    tickets,
)
from . import states as s
from . import any_state, outcomes
from . import handles
from . import kinds
from . import ticketed
from .bad import Bad
from .refusal import unparseable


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


def read_open(run: hub.Runner, repo: str, gates: parse.Gates) -> tickets.Pulls:
    """Read every open PR into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        Their states.
    """
    found = parse.open_numbers(hub.at(run, "repos", repo, "pulls?state=open"))
    return (
        [found]
        if isinstance(found, kinds.Unparseable)
        else [read_pull(run, repo, n, gates) for n in found]
    )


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


def listing(
    run: hub.Runner, repo: str, gates: parse.Gates
) -> Sequence[any_state.State]:
    """Read every open PR and ticket into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        Their states.
    """
    pulls = read_open(run, repo, gates)
    text = hub.at(run, "repos", repo, "issues?state=open")
    answers = answers_of(run, text, repo)
    pressed = pressure.GATE[gates.pressure]
    return [*pulls, *map(pressed, tickets.ticket_states(text, repo, pulls, answers))]


def read_ticket(
    run: hub.Runner, repo: str, number: int, gates: parse.Gates
) -> any_state.State:
    """Read one ticket into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the ticket.
        gates: holds and pressure.

    Returns:
        Its state.
    """
    text = hub.at(run, "repos", repo, f"issues/{number}")
    answers = answers_of(run, text, repo)
    asked = handles.Ref(repo=repo, number=number)
    found = tickets.issue(text, asked, read_open(run, repo, gates), answers)
    return pressure.GATE[gates.pressure](found)


READS = {"act": read_pull, "act-ticket": read_ticket}


def gates_of(options: argparse.Namespace) -> parse.Gates:
    """Read the holds and pressure the caller gives.

    Args:
        options: the command line.

    Returns:
        The gates.
    """
    return parse.Gates(hold=options.hold, pressure=options.pressure)


def github_of(options: argparse.Namespace, call: hub.Runner) -> actions.Hub:
    """Make the GitHub edge of the repository the command names.

    Args:
        options: the command line.
        call: runs ``gh``.

    Returns:
        The edge.
    """
    return hub.Github(_repo=options.repo, _run=call)


def next_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """Print the next action and brief of each open PR and ticket.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    print(
        census.rendered(listing(call, options.repo, gates_of(options)), options.number)
    )
    return 0


def census_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Print the state every open PR and ticket of every live repository is in.

    Args:
        options: the command line; ``owner`` is read for its repositories that
            are not archived, unless ``--repo`` names them.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when any item is ``Unparseable``, else 0.
    """
    found = counted(options, call)
    if isinstance(found, kinds.Unparseable):
        print(census.line(options.owner, found))
        return 1
    print("\n".join([*found.lines, *census.totals(found)]))
    return int(found.unparseable > 0)


def counted(
    options: argparse.Namespace, call: hub.Runner
) -> census.Counted | kinds.Unparseable:
    """Read every open PR and ticket of the repositories the command covers.

    Args:
        options: the command line; ``owner``, or ``--repo`` when given.
        call: runs ``gh``.

    Returns:
        What the census found, or the ``Unparseable`` list of repositories.
    """
    gates = parse.Gates(hold=False, pressure=False)
    names = options.repo or repos.live_names(call, options.owner)
    if isinstance(names, kinds.Unparseable):
        return names
    return census.of_repos(names, lambda n: listing(call, n, gates))


def owner_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Print the count of items paused for the owner, and nothing else.

    Args:
        options: the command line; the repositories as for ``census``.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when an input cannot be read, so the count is not whole, else 0.
    """
    found = counted(options, call)
    print(census.paused_line(found))
    return int(isinstance(found, kinds.Unparseable) or found.unparseable > 0)


def file_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """File a new ticket.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    github = github_of(options, call)
    form = ticketed.TicketForm(
        title=options.title,
        priority=tickets.PRIORITIES[options.priority],
        body=options.body,
        done_when=[ticketed.Claim(claim=c, evidence=e) for c, e in options.done_when],
    )
    outcome = filing.file_ticket(form, github)
    print(outcome)
    return exited(outcome, 0)


def block_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """State what a PR cannot be worked on until.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    github = github_of(options, call)
    outcome = actions.block(options.number, asked(options), github)
    print(outcome)
    return exited(outcome, 0)


def block_ticket_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """State what a ticket cannot be worked on until, in its body.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when the ticket cannot be read, else 0.
    """
    try:
        body = tickets.body_text(
            hub.at(call, "repos", options.repo, f"issues/{options.number}")
        )
    except Bad as bad:
        print(census.line(options.repo, unparseable(bad, options.number)))
        return 1
    github = github_of(options, call)
    outcome = actions.block_ticket(options.number, body, asked(options), github)
    print(outcome)
    return exited(outcome, 0)


def expand_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Run the commands of a template and print it with each one's block.

    Args:
        options: the command line; ``template`` is a path.
        call: unused.
        git: runs ``git``, for the commit the commands ran at.

    Returns:
        The exit status.
    """
    text = pathlib.Path(options.template).read_text()
    head = git(["rev-parse", "HEAD"]).strip()
    print(expansion.expand(text, options.shell, head), end="")
    return 0


def exited(outcome: outcomes.Outcome, status: int) -> int:
    """Say a write GitHub does not show, and give the status of the outcome.

    Args:
        outcome: what the action gave.
        status: the status when GitHub shows the write.

    Returns:
        2 for a write that is not shown (``NOT LANDED`` on standard error), else the
        status.
    """
    if isinstance(outcome, outcomes.NotLanded):
        print(f"NOT LANDED: {outcome}", file=sys.stderr)
        return outcome.exit
    return status


def act_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """Run the next action of a PR or a ticket.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        1 when the action was refused or failed, else 0.
    """
    state = READS[options.command](
        call, options.repo, options.number, gates_of(options)
    )
    step = machine.next_rule(state).do
    github = github_of(options, call)
    edge = {kinds.Action.PUSH: hub.Git(_run=git)}.get(step, github)
    outcome = dispatch.run(step, state, asked(options), edge)
    print(outcome)
    return exited(outcome, int(isinstance(outcome, actions.Refused | outcomes.Failed)))


def asked(options: argparse.Namespace) -> actions.Ask:
    """Read what the caller gives besides the state.

    Args:
        options: the command line.

    Returns:
        The ask.
    """
    return actions.Ask(
        text=options.text,
        verdict=arguments.VERDICTS[options.verdict],
        ruling=arguments.RULINGS[options.ruling],
        plan=arguments.GRADES[options.plan],
        execution=tuple(arguments.GRADES[g] for g in options.execution),
        branch=options.branch,
        on=tuple(blocking.items_of(options.on, options.repo)),
        overlap_check=options.overlap_check.strip(),
        quarantine_check=options.quarantine_check.strip(),
        race_check=options.race_check.strip(),
    )


REPO_COMMANDS = {
    "next": next_command,
    "file-ticket": file_command,
    "block": block_command,
    "block-ticket": block_ticket_command,
    "act": act_command,
    "act-ticket": act_command,
}
COMMANDS = {
    **REPO_COMMANDS,
    "expand": expand_command,
    "census": census_command,
    "owner-count": owner_command,
    "stale-branches": branch_command.stale_branches_command,
}


def main(
    argv: Sequence[str] | None = None,
    call: hub.Runner = hub.call_gh,
    git: hub.Runner = hub.call_git,
    shell: expansion.Shell = hub.call_shell,
) -> int:
    """Run a command.

    Args:
        argv: the arguments, ``sys.argv`` by default.
        call: runs ``gh``.
        git: runs ``git``.
        shell: runs a command line for ``expand``.

    Returns:
        The exit status.
    """
    options = arguments.command_line(REPO_COMMANDS.keys()).parse_args(argv)
    options.shell = shell
    return COMMANDS[options.command](options, call, git)
