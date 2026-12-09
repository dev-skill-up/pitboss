"""The commands that state what a PR or a ticket cannot be worked on until."""

import argparse
import functools
from collections.abc import Callable, Mapping

from . import actions, census, hub, kinds, outcomes, taking, tickets
from .asks import Ask
from .bad import Bad
from .refusal import unparseable
from .runner import Command

Asked = Callable[[argparse.Namespace], Ask]


def github_of(options: argparse.Namespace, call: hub.Runner) -> actions.Hub:
    """Make the GitHub edge of the repository the command names.

    Args:
        options: the command line.
        call: runs ``gh``.

    Returns:
        The edge.
    """
    return hub.Github(_repo=options.repo, _run=call)


def blocked(
    do: kinds.Action, ask: Ask, act: Callable[[], outcomes.Outcome]
) -> outcomes.Outcome:
    """Run a block action unless the caller gave what it does not take or lacks.

    Args:
        do: the action.
        ask: what the caller gives.
        act: the action, run with no arguments.

    Returns:
        ``Refused`` with the reason, else what the action gave.
    """
    why = taking.refusal(do, ask)
    return outcomes.Refused(do=do, why=why) if why else outcomes.settled(do, act)


def block_command(
    asked: Asked,
    options: argparse.Namespace,
    call: hub.Runner,
    git: hub.Runner,
) -> int:
    """State what a PR cannot be worked on until.

    Args:
        asked: reads what the caller gives from the command line.
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        The exit status.
    """
    github = github_of(options, call)
    outcome = blocked(
        kinds.Action.BLOCK,
        asked(options),
        lambda: actions.block(options.number, asked(options), github),
    )
    print(outcome)
    return 0


def block_ticket_command(
    asked: Asked,
    options: argparse.Namespace,
    call: hub.Runner,
    git: hub.Runner,
) -> int:
    """State what a ticket cannot be worked on until, in its body.

    Args:
        asked: reads what the caller gives from the command line.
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
    outcome = blocked(
        kinds.Action.BLOCK_TICKET,
        asked(options),
        lambda: actions.block_ticket(options.number, body, asked(options), github),
    )
    print(outcome)
    return 0


def commands(asked: Asked) -> Mapping[str, Command]:
    """Name the commands of this module, with what reads the ask by.

    Args:
        asked: reads what the caller gives from the command line.

    Returns:
        Each command by its word.
    """
    return {
        "block": functools.partial(block_command, asked),
        "block-ticket": functools.partial(block_ticket_command, asked),
    }
