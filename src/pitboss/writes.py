"""What an action writes, the edge that writes it, and saying so."""

import dataclasses
from typing import Protocol

from .outcomes import Done, Failed, Failure, NotLanded, Refusal, Refused, Unlanded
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

    def write(self, w: Write) -> int:
        """Write one action.

        Args:
            w: the write.

        Returns:
            The PR or ticket it made or changed, 0 when it names none.
        """


def written(hub: Hub, w: Write) -> Done | Refused | Failed | NotLanded:
    """Write and say so.

    Args:
        hub: the edge that writes.
        w: the write.

    Returns:
        ``Done``, ``Refused``, ``Failed`` or ``NotLanded``.
    """
    try:
        number = hub.write(w)
    except Refusal as refusal:
        return Refused(do=w.do, why=str(refusal))
    except Unlanded as unlanded:
        return NotLanded(do=w.do, why=str(unlanded))
    except Failure as failure:
        return Failed(do=w.do, status=failure.status, message=failure.message)
    return Done(do=w.do, number=number)
