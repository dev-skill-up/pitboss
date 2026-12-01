"""What an action writes, the edge that writes it, and saying so."""

import dataclasses
from typing import Protocol

from .outcomes import Done
from .kinds import Action as Verb


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Write:
    """One write, with what the edge needs.

    Attributes:
        do: the action.
        number: the PR or ticket, 0 for a new ticket.
        text: the comment or title.
        branch: the PR's branch.
        head: the PR's head sha.
        job: the job of a workflow run.
        body: the text of a new ticket.
        label: the label of a new ticket.
    """

    do: Verb
    number: int = 0
    text: str = ""
    branch: str = ""
    head: str = ""
    job: int = 0
    body: str = ""
    label: str = ""


class Hub(Protocol):
    """The edge that writes."""

    def write(self, w: Write) -> None:
        """Write one action.

        Args:
            w: the write.
        """


def written(hub: Hub, w: Write) -> Done:
    """Write, and say it was sent.

    A failed write raises; ``outcomes.settled`` says it once, where the command runs
    the action. The next parse shows what GitHub holds, and the machine acts again.

    Args:
        hub: the edge that writes.
        w: the write.

    Returns:
        ``Done``: the write returned.
    """
    hub.write(w)
    return Done(do=w.do)
