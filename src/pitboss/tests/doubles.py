"""The edge as a test double that records what is written."""

import dataclasses
import subprocess
from collections.abc import Sequence

from pitboss import actions
from pitboss import states as s
from pitboss.states import Action as Verb

HEAD = "a" * 40


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Spy:
    """The edge that records each write it is given.

    Attributes:
        recorded: the writes, in order.
    """

    recorded: list[actions.Write] = dataclasses.field(  # noqa: SLD803
        default_factory=list
    )

    def write(self, w: actions.Write) -> None:  # noqa: SLD303
        """Record a write.

        Args:
            w: the write.
        """
        self.recorded.append(w)


def ran(
    do: Verb, state: s.State, ask: actions.Ask = actions.Ask()
) -> tuple[actions.Outcome, Sequence[actions.Write]]:
    """Run an action against a spy.

    Args:
        do: the action.
        state: the state.
        ask: what the caller gives.

    Returns:
        The outcome and the writes.
    """
    spy = Spy()
    return actions.run(do, state, ask, spy), spy.recorded


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Git:
    """A ``git`` that answers each subcommand.

    Attributes:
        branch: what ``rev-parse`` says is checked out.
        base: what ``merge-base`` says, or none when it fails.
        calls: what it was asked.
    """

    branch: str = "branch"
    base: str | None = HEAD
    calls: list[Sequence[str]] = dataclasses.field(  # noqa: SLD801, SLD803
        default_factory=list
    )

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``git``.

        Returns:
            The answer.

        Raises:
            subprocess.CalledProcessError: ``merge-base`` has no answer.
        """
        self.calls.append(args)
        if self.base is None and "merge-base" in args:
            raise subprocess.CalledProcessError(128, "git")
        answers = {"rev-parse": self.branch, "merge-base": self.base}
        return (answers.get(args[0]) or "") + "\n"
