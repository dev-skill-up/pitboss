"""What the process knows besides GitHub and git: a shell and the time."""

import dataclasses
import datetime
from collections.abc import Callable

from . import expansion, hub


def clock() -> datetime.datetime:
    """Read the time.

    Returns:
        Now, in UTC.
    """
    return datetime.datetime.now(datetime.timezone.utc)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ambient:
    """What a command may ask of the process, injected by a test.

    Attributes:
        shell: runs a command line for ``expand``.
        bats: runs ``bats``, for a relock's pins-check.
        bats_in: runs ``bats`` in a directory, for the build of the audit a
            relock's pins-check judges templates with.
        now: reads the time, for the age of what waits for a runner.
    """

    shell: expansion.Shell
    bats: hub.Runner = hub.call_bats
    bats_in: Callable[[str], hub.Runner] = hub.bats_in
    now: Callable[[], datetime.datetime] = clock
