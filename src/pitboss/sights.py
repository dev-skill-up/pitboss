"""What of a PR the parser looks at (keyword: check-ready).

The parser reads every PR the same way; the sight only takes inputs away from what
was read before its facets are made, so a PR still has one state.

* The check ``check-ready`` is never read: it is the plan check's own light, which
  the stage ``PLANNED`` of the parser already reads from the comments. Read as a
  failure, it would put a PR whose Plan is unchecked before the plan check.
* ``WITHOUT_CI`` is how ``check-ready`` reads the PR it runs for: no check run or
  status (its own run is one of them, still running), no conflict with the base and
  not behind it, so the stages before the plan check that CI and the base decide
  are not reached and the state is the one the comments, the body and the review
  give, and a failed run of ``check-ready`` is not read either.
"""

import dataclasses
from collections.abc import Callable, Mapping
from typing import Final

from . import facet_types as fc
from .handles import Reds
from .ready_runs import OWN
from .seen import Seen


def unowned(r: Seen) -> Seen:
    """Read a PR without the check ``check-ready``.

    Args:
        r: what was read.

    Returns:
        The same, less that check's light and its stale jobs.
    """
    reds = dataclasses.replace(
        r.flags.reds, jobs=[j for j in r.flags.reds.jobs if j.name != OWN]
    )
    return dataclasses.replace(
        r,
        lights=[(n, x) for n, x in r.lights if n != OWN],
        flags=dataclasses.replace(r.flags, reds=reds),
    )


def without_ci(r: Seen) -> Seen:
    """Read a PR as if its CI and its base were not looked at.

    Args:
        r: what was read.

    Returns:
        The same, with no check run or status, no failure explained, no conflict,
        not behind and no failed run of ``check-ready``.
    """
    flags = dataclasses.replace(
        r.flags,
        conflict=False,
        behind=False,
        reds=Reds(jobs=(), causes=(), secrets=()),
    )
    return dataclasses.replace(r, lights=(), flags=flags)


SIGHTS: Final[Mapping[fc.Sight, Callable[[Seen], Seen]]] = {
    fc.Sight.WHOLE: unowned,
    fc.Sight.WITHOUT_CI: without_ci,
}


def seen_as(sight: fc.Sight, r: Seen) -> Seen:
    """Take away from what was read what the sight does not look at.

    Args:
        sight: what is looked at.
        r: what was read.

    Returns:
        What the facets are made of.
    """
    return SIGHTS[sight](r)
