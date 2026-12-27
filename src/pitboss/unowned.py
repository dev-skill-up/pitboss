"""The run of ``check-ready`` is not one of the checks a PR is read by (check-ready).

It is the plan check's own light, which the stage ``PLANNED`` of the parser already
reads from the comments. Read as a failure, it would put a PR whose Plan is
unchecked before the plan check. A required ``check-ready`` with no run at the head
is read: no comment says that (pitboss#595). Its failed runs are read as jobs to
run again or as a failure that stands (``ready_runs.py``).
"""

import dataclasses
from collections.abc import Sequence, Set

from .lights import Light
from .ready_runs import OWN
from .seen import Seen

# No run of the check at the head: it is missing, or its newest run ran no job.
ABSENT = {Light.MISSING, Light.UNRUN}


def kept(r: Seen, lights: Set[Light]) -> Sequence[tuple[str, Light]]:
    """Keep the lights of some kinds, and of ``check-ready`` only its absence.

    Args:
        r: what was read.
        lights: the kinds kept.

    Returns:
        The lights kept.
    """
    return [(n, x) for n, x in r.lights if x in lights and (n != OWN or x in ABSENT)]


def unowned(r: Seen) -> Seen:
    """Read a PR without the run of the check ``check-ready``.

    Args:
        r: what was read.

    Returns:
        The same, less that check's run and its stale jobs.
    """
    reds = dataclasses.replace(
        r.flags.reds, jobs=[j for j in r.flags.reds.jobs if j.name != OWN]
    )
    return dataclasses.replace(
        r,
        lights=kept(r, set(Light)),
        flags=dataclasses.replace(r.flags, reds=reds),
    )
