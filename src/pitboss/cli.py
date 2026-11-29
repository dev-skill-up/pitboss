"""Commands: ``next``, ``act`` (a PR), ``act-ticket`` and ``file-ticket``."""

import argparse
import pathlib
import sys
from collections.abc import Sequence

from . import actions, blocking, briefs, expansion, filing, hub, machine, parse, tickets
from . import states as s

GRADES = {"approved": s.Grade.APPROVED, "changes-needed": s.Grade.CHANGES_NEEDED}
VERDICTS = {"ok": s.Verdict.OK, "refused": s.Verdict.REFUSED}
RULINGS = {"steps": s.Ruling.STEPS, "escalate": s.Ruling.ESCALATE}


def read_pull(
    run: hub.Runner, repo: str, number: int, gates: parse.Gates
) -> s.PullState | s.Unparseable:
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


def read_open(
    run: hub.Runner, repo: str, gates: parse.Gates
) -> Sequence[s.PullState | s.Unparseable]:  # noqa: SLD801
    """Read every open PR into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        Their states.
    """
    found = parse.open_numbers(
        hub.get(run, f"repos/{repo}/pulls?state=open")  # noqa: SLD801
    )  # noqa: SLD801
    return (
        [found]
        if isinstance(found, s.Unparseable)
        else [read_pull(run, repo, n, gates) for n in found]
    )


def listing(run: hub.Runner, repo: str, gates: parse.Gates) -> Sequence[s.State]:
    """Read every open PR and ticket into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        Their states.
    """
    pulls = read_open(run, repo, gates)
    text = hub.get(run, f"repos/{repo}/issues?state=open")  # noqa: SLD801
    return [*pulls, *tickets.ticket_states(text, repo, pulls)]


def read_ticket(run: hub.Runner, repo: str, number: int, gates: parse.Gates) -> s.State:
    """Read one ticket into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the ticket.
        gates: holds and pressure.

    Returns:
        Its state.
    """
    text = hub.get(run, f"repos/{repo}/issues/{number}")
    return tickets.issue(text, repo, number, read_open(run, repo, gates))


READS = {"act": read_pull, "act-ticket": read_ticket}


def number_of(state: s.State) -> int:
    """Say which PR or ticket a state is of.

    Args:
        state: the state.

    Returns:
        Its number.
    """
    match state:
        case (
            s.TicketClosed(number=n)
            | s.Unprioritized(number=n)
            | s.TicketNeedsPr(number=n)
            | s.TicketHasPr(number=n)
        ):
            return n
        case s.Unparseable(number=n):
            return n
        case _:
            return state.pr.number


def lines(found: Sequence[s.State], number: int) -> str:
    """Say each state's next action and brief, or those of one number.

    Args:
        found: the states.
        number: the item, 0 for all.

    Returns:
        One line for each.
    """
    return "\n".join(
        f"{machine.next_rule(x).do.name}: {briefs.brief(x)}"
        for x in found
        if not number or number_of(x) == number
    )


def add_filing(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    """Add ``file-ticket``, whose arguments are the parts of a ticket.

    Args:
        sub: the commands.
    """
    one = sub.add_parser("file-ticket")
    one.add_argument("repo")
    one.add_argument("--title", required=True)
    one.add_argument("--priority", choices=sorted(tickets.PRIORITIES), required=True)
    one.add_argument("--body", default="")
    one.add_argument(
        "--done-when",
        nargs=2,
        action="append",
        default=[],
        metavar=("CLAIM", "COMMAND"),
    )


def add_options(one: argparse.ArgumentParser) -> None:
    """Add what a command may be given besides the repository and the number.

    Args:
        one: the command.
    """
    one.add_argument("--hold", action="store_true")
    one.add_argument("--pressure", action="store_true")
    one.add_argument("--text", default="")
    one.add_argument("--branch", default="")
    one.add_argument("--verdict", choices=VERDICTS, default="ok")
    one.add_argument("--ruling", choices=RULINGS, default="steps")
    one.add_argument("--plan", choices=GRADES, default="approved")
    one.add_argument("--execution", choices=GRADES, action="append", default=[])
    one.add_argument("--on", action="append", default=[])
    one.add_argument("--overlap-check", default="")
    one.add_argument("--quarantine-check", default="")
    one.add_argument("--race-check", default="")


def command_line() -> argparse.ArgumentParser:
    """Build the command line.

    Returns:
        The parser.
    """
    top = argparse.ArgumentParser(prog="pitboss")
    sub = top.add_subparsers(dest="command", required=True)
    sub.add_parser("expand").add_argument("template")
    add_filing(sub)
    for word in REPO_COMMANDS.keys() - {"file-ticket"}:
        one = sub.add_parser(word)
        one.add_argument("repo")
        one.add_argument("number", type=int, nargs="?", default=0)
        add_options(one)
    return top


def next_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """Print the next action and brief of each open PR and ticket.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    gates = parse.Gates(hold=options.hold, pressure=options.pressure)  # noqa: SLD801
    print(lines(listing(call, options.repo, gates), options.number))
    return 0


def file_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """File a new ticket.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    github = hub.Github(_repo=options.repo, _run=call)  # noqa: SLD801
    form = s.TicketForm(
        title=options.title,
        priority=tickets.PRIORITIES[options.priority],
        body=options.body,
        done_when=[s.Claim(claim=c, evidence=e) for c, e in options.done_when],
    )
    print(filing.file_ticket(form, github))
    return 0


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
    github = hub.Github(_repo=options.repo, _run=call)  # noqa: SLD801
    print(actions.block(options.number, asked(options), github))
    return 0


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


def act_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """Run the next action of a PR or a ticket.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        1 when the action was refused or failed, else 0.
    """
    gates = parse.Gates(hold=options.hold, pressure=options.pressure)  # noqa: SLD801
    state = READS[options.command](call, options.repo, options.number, gates)
    step = machine.next_rule(state).do
    github = hub.Github(_repo=options.repo, _run=call)  # noqa: SLD801
    edge = {s.Action.PUSH: hub.Git(_run=git)}.get(step, github)
    outcome = actions.run(step, state, asked(options), edge)
    print(outcome)
    return int(isinstance(outcome, actions.Refused | actions.Failed))


def asked(options: argparse.Namespace) -> actions.Ask:
    """Read what the caller gives besides the state.

    Args:
        options: the command line.

    Returns:
        The ask.
    """
    return actions.Ask(
        text=options.text,
        verdict=VERDICTS[options.verdict],
        ruling=RULINGS[options.ruling],
        plan=GRADES[options.plan],
        execution=tuple(GRADES[g] for g in options.execution),
        branch=options.branch,
        on=tuple(items_of(options.on, options.repo)),
        overlap_check=options.overlap_check.strip(),
        quarantine_check=options.quarantine_check.strip(),
        race_check=options.race_check.strip(),
    )


def items_of(said: Sequence[str], repo: str) -> Sequence[s.Ref]:
    """Read the items of ``--on``: ``owner/name#n``, or ``#n`` in the repository.

    Args:
        said: what the caller wrote.
        repo: ``owner/name`` for a bare ``#n``.

    Returns:
        The items.
    """
    return [
        r for x in said for r in blocking.stated(f"cannot be worked on until {x}", repo)
    ]


REPO_COMMANDS = {
    "next": next_command,
    "file-ticket": file_command,
    "block": block_command,
    "act": act_command,
    "act-ticket": act_command,
}
COMMANDS = {**REPO_COMMANDS, "expand": expand_command}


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
    options = command_line().parse_args(argv)
    options.shell = shell
    return COMMANDS[options.command](options, call, git)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
