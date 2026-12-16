"""What of a PR the parser looks at (keyword: check-ready).

The parser reads every PR the same way; the sight only takes inputs away from what
was read before its facets are made, so a PR still has one state.

* The run of the check ``check-ready`` is never read: it is the plan check's own
  light, which the stage ``PLANNED`` of the parser already reads from the comments.
  Read as a failure, it would put a PR whose Plan is unchecked before the plan
  check. A required ``check-ready`` with no run at the head is read: no comment
  says that (pitboss#595).
* ``WITHOUT_CI`` is how ``check-ready`` reads the PR it runs for: no failure of a
  check run or status (its own run is one of them, still running) and not behind
  its base, so the stages before the plan check that CI and the base decide are not
  reached and the state is the one the comments, the body and the review give. A
  conflict with the base is read, as the sweep and ``act`` read it: a PR that
  conflicts cannot merge, and its action is UPDATE_BRANCH, not a review of a head
  that must change (pitboss#662). So is a base the PR is behind whose merge queue
  does not take it, a required check having failed at its head: nothing brings it
  up to date but UPDATE_BRANCH, which both commands name (pitboss#716). A failed
  run of ``check-ready`` is not read, except
  one of a PR bound for the merge queue (auto-merge on, no queue entry), which the
  sweep reads the same way: its job is to run again (pitboss#660). Which
  checks are green, running or missing is read, so the state it names past the
  review is the one CI is in (pitboss#595); none of them is a failure.
  A body the lint refused is read too (pitboss#681): no push fixes it, so it is
  not a failure of CI but a state of its own that both commands name.
  A failed check of the daily relock's PR is read too (pitboss#702): a relock has no
  Plan or review, its checks are what it merges on, so both commands name it.
"""

import dataclasses
from collections.abc import Callable, Mapping, Sequence, Set
from typing import Final

from . import facet_types as fc
from .bodies import Opener
from .handles import Reds
from .lights import Light
from .ready_runs import OWN
from .seen import Seen

# What ``without_ci`` keeps: green, running, missing and the lint's refusal of a body,
# and of the daily relock's PR its failures too (pitboss#702).
UNFAILED: Final = frozenset(
    {Light.GREEN, Light.PENDING, Light.MISSING, Light.BODY_REFUSED}
)
KEPT: Final[Mapping[Opener, Set[Light]]] = {Opener.RELOCK: UNFAILED | {Light.RED}}
# What ``without_ci`` keeps of the base: where the merge queue leaves it (pitboss#716).
STILL_BEHIND: Final[Mapping[fc.Base, fc.Base]] = {fc.Base.STALLED: fc.Base.STALLED}


def kept(r: Seen, lights: Set[Light]) -> Sequence[tuple[str, Light]]:
    """Keep the lights of some kinds, and of ``check-ready`` only its absence.

    Args:
        r: what was read.
        lights: the kinds kept.

    Returns:
        The lights kept.
    """
    return [
        (n, x) for n, x in r.lights if x in lights and (n != OWN or x is Light.MISSING)
    ]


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


def without_ci(r: Seen) -> Seen:
    """Read a PR as if its CI's failures and its base were not looked at.

    Args:
        r: what was read.

    Returns:
        The same, with only its green, running and missing checks (and a relock's
        failed ones), no failure explained, not behind and no failed run of
        ``check-ready`` but a bound PR's; a conflict is kept (pitboss#662), and so is
        a base the merge queue leaves it behind (pitboss#716).
    """
    reds = Reds(jobs=(), causes=(), secrets=(), recheck=r.flags.reds.queued)
    base = STILL_BEHIND.get(r.flags.base, fc.Base.CURRENT)
    flags = dataclasses.replace(r.flags, base=base, reds=reds)
    unfailed = kept(r, KEPT.get(r.flags.sections.opener, UNFAILED))
    return dataclasses.replace(r, lights=unfailed, flags=flags)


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
