"""The edge as a test double that records what is written."""

import dataclasses
from collections.abc import Sequence

from pitboss import actions
from pitboss import states as s
from pitboss.states import Action as Verb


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
