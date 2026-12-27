"""What ``check-ready``'s verdict reads of the one parse of a PR (keyword: one-parse).

``act`` and ``check-ready`` read a PR once, the same way (``parse.read``), and print
its one state and action (pitboss#728, #730). Before #730 ``check-ready`` parsed the
PR a second way, without its CI, and named another state.

Its exit status is not that state's. The stages CI and the runners decide come
before the plan check and the review, so the state of a red PR says nothing of
whether it was reviewed: ``CHECK_RED`` is the state of an unreviewed PR too, and an
exit keyed on it would either fail ``check-ready`` while CI is red (a failure that
stands once a rerun turns CI green, and act reads ``READY_RED -> PUSH`` without end)
or pass an unreviewed PR. So the verdict is keyed on the state the same tables give
the same dossier with what is not the PR's own set aside (``facets_of``): its CI's
failures, the base it is behind, its own failed runs of ``check-ready``, the wait
for a draft's run, runner pressure and the caller's hold. Each is read as it was before
#730: a conflict (pitboss#662), a base the merge queue leaves it behind (#716), a
body the lint refused (#681), a relock's failed check (#702) and a hold label stay.
A red, unreviewed PR is ``UNREVIEWED`` there, so it never may merge; a red,
reviewed one may, its red check holding the merge itself.
"""

import dataclasses
from collections.abc import Mapping, Sequence, Set
from typing import Final

from . import facet_types as ft
from .bodies import Opener
from .lights import Light, checks_of
from .seen import Seen

# What the verdict reads of the lights: green, running, missing, not run and the
# lint's refusal of a body, and of the daily relock's PR its failures too (pitboss#702).
UNFAILED: Final = frozenset(
    {Light.GREEN, Light.PENDING, Light.MISSING, Light.UNRUN, Light.BODY_REFUSED}
)
KEPT: Final[Mapping[Opener, Set[Light]]] = {Opener.RELOCK: UNFAILED | {Light.RED}}
# What the verdict reads of the base: where the merge queue leaves it (pitboss#716).
STILL_BEHIND: Final[Mapping[ft.Base, ft.Base]] = {ft.Base.STALLED: ft.Base.STALLED}
# What the verdict reads of a hold: the PR's own label, not the runners or the caller.
OWN_HOLD: Final[Mapping[ft.Hold, ft.Hold]] = {ft.Hold.LABEL: ft.Hold.LABEL}


def kept_lights(r: Seen, checked: Sequence[tuple[str, Light]]) -> Set[Light]:
    """Say the lights of a PR's checks the verdict reads.

    Args:
        r: what was read.
        checked: the lights that are checks of its head (``facets.checked``).

    Returns:
        The kinds of those of its checks it reads.
    """
    kinds = KEPT.get(r.flags.sections.opener, UNFAILED)
    return {x for _, x in checked if x in kinds}


def failure_of(lights: Set[Light]) -> ft.Failure:
    """Read the failure the verdict reads: a relock's failed check or a refused body.

    Args:
        lights: the kinds of the checks it reads.

    Returns:
        The facet.
    """
    held = [
        (Light.RED in lights, ft.Failure.FAILED),
        (Light.BODY_REFUSED in lights, ft.Failure.BODY_REFUSED),
    ]
    return next((f for on, f in held if on), ft.Failure.NONE)


def checks_of_own(r: Seen, lights: Set[Light]) -> ft.Checks:
    """Read the checks the verdict reads: a bound PR's failed runs to run again.

    Args:
        r: what was read.
        lights: the kinds of the checks it reads.

    Returns:
        The facet.
    """
    queued = bool(r.flags.reds.queued)
    return ft.Checks.RECHECK if queued else checks_of(list(lights))


def facets_of(
    r: Seen, whole: ft.Facets, checked: Sequence[tuple[str, Light]]
) -> ft.Facets:
    """Set aside the facets that are not the PR's own.

    Args:
        r: what was read.
        whole: its facets.
        checked: the lights that are checks of its head (``facets.checked``).

    Returns:
        The same, with the base, the failure, the checks, the hold and the wait
        read as the verdict reads them.
    """
    lights = kept_lights(r, checked)
    standing = dataclasses.replace(
        whole.standing,
        base=STILL_BEHIND.get(whole.standing.base, ft.Base.CURRENT),
        failure=failure_of(lights),
    )
    readiness = dataclasses.replace(
        whole.readiness,
        checks=checks_of_own(r, lights),
        hold=OWN_HOLD.get(whole.readiness.hold, ft.Hold.NONE),
    )
    grading = dataclasses.replace(whole.grading, wait=ft.PlanWait.NONE)
    return dataclasses.replace(
        whole, standing=standing, readiness=readiness, grading=grading
    )
