"""The parser: the only code that reads GitHub data, and the state of a PR.

It returns one state, or Unparseable: anything it cannot map to a known value
names the input and the field. No I/O. The state of a PR is a total function of its
facets.

Each stage is a table with a row for each value of one closed facet type, and
``TOTAL`` lists the tables with their types: a test fails for a value with no row,
so no PR falls through. Strings are never read here: they are fields the states
carry.
"""

import dataclasses
import enum
from collections.abc import Callable, Mapping, Sequence, Set
from typing import Final

from . import facet_types as fc
from . import facets as rd
from . import states as s
from . import handles
from . import kinds
from . import sights
from .lights import Light
from .outdated import stale
from .bad import Bad
from .plan_waits import draft_running
from .refusal import unparseable
from .seen import Gates as Gates
from .seen import Texts as Texts
from .seen import look
from .thread import grounds, ruling_words

Stage = Callable[[rd.Dossier], s.PullState]


def words(c: rd.Dossier) -> str:
    """Say the words of the newest comment, a ruling.

    Args:
        c: the case.

    Returns:
        Its ruling line and its grounds.
    """
    text = c.seen.texts[-1]
    return " ".join(x for x in (ruling_words(text), grounds(text)) if x)


def refused_plan(c: rd.Dossier) -> s.PullState:
    """Name the state of a Plan the newest check refused.

    Args:
        c: the case.

    Returns:
        ``PlanRefused`` with the check's grounds.
    """
    said = grounds(rd.plan_marks(c.seen)[-1][1])
    return s.PlanRefused(pr=c.seen.pr, grounds=said, subject=c.seen.subject)


def held_or(c: rd.Dossier, waiting: str, hold: fc.Hold, ok: s.PullState) -> s.PullState:
    """Name a write as held when something holds it.

    Args:
        c: the case.
        waiting: the action that waits.
        hold: what holds it.
        ok: the state when nothing holds it.

    Returns:
        ``Held`` or the state as it is.
    """
    return {fc.Hold.NONE: ok}.get(
        hold, s.Held(pr=c.seen.pr, waiting=waiting, why=hold.value)
    )


def gated(c: rd.Dossier) -> s.PullState:
    """Name the state of an approved PR the gate has not approved.

    Args:
        c: the case.

    Returns:
        ``Ungated``, reviewed in the gate's form.
    """
    gate = dataclasses.replace(c.seen.subject, forms=[kinds.Form.ADVERSARIAL])
    return s.Ungated(pr=c.seen.pr, subject=gate)


def merging(c: rd.Dossier) -> s.PullState:
    """Name the state of an approved PR with green checks.

    Args:
        c: the case.

    Returns:
        The state it is ready in, held while a hold or runner pressure is on.
    """
    return held_or(c, "merge", c.facets.readiness.hold, c.seen.ready)


def undrafting(c: rd.Dossier) -> s.PullState:
    """Name the state of an approved draft that wants no e2e run.

    Args:
        c: the case.

    Returns:
        ``DraftApproved``, held while a hold is on (pressure holds only dispatch).
    """
    kept = {fc.Hold.PRESSURE: fc.Hold.NONE}.get(
        c.facets.readiness.hold, c.facets.readiness.hold
    )
    return held_or(c, "undraft", kept, s.DraftApproved(pr=c.seen.pr))


def failed(c: rd.Dossier) -> s.PullState:
    """Name the state when a check failed for good.

    Args:
        c: the case.

    Returns:
        ``CheckRed`` with the names of the checks.
    """
    skip = handles.explained(c.seen.flags.reds)
    names = [n for n, x in rd.checked(c.seen) if x is Light.RED and n not in skip]
    return s.CheckRed(pr=c.seen.pr, failed=names)


def body_refused(c: rd.Dossier) -> s.PullState:
    """Name the state when the lint refused the PR's body (pitboss#681).

    A push does not fix a body, so it is not ``CheckRed``: the PR waits for the lint
    to run again on the edited body, read as ``act`` and ``check-ready`` both read it.

    Args:
        c: the case.

    Returns:
        ``ChecksPending``, tagged ``BODY_REFUSED``, with the names of the lints.
    """
    names = [n for n, x in rd.checked(c.seen) if x is Light.BODY_REFUSED]
    return s.ChecksPending(pr=c.seen.pr, pending=names, tag=kinds.Tag.BODY_REFUSED)


def lacking(c: rd.Dossier) -> s.PullState:
    """Name the state of a PR whose body lacks a section.

    Args:
        c: the case.

    Returns:
        ``NoSections`` with the sections it lacks.
    """
    names = [n for n in ("Plan", "Execution") if n not in c.seen.flags.sections.names]
    return s.NoSections(pr=c.seen.pr, missing=names)


def pr_of(c: rd.Dossier) -> handles.Handle:
    """Say which PR a case is of.

    Args:
        c: the case.

    Returns:
        Its handle.
    """
    return c.seen.pr


def subject_of(c: rd.Dossier) -> s.Subject:
    """Say what a review of a case records.

    Args:
        c: the case.

    Returns:
        The subject.
    """
    return c.seen.subject


def table[K: enum.Enum](
    rows: Mapping[K, Stage], facet: Callable[[fc.Facets], K]
) -> Stage:
    """Make a stage that reads one facet and runs the row for its value.

    Args:
        rows: the row for each value.
        facet: reads the facet.

    Returns:
        The stage.
    """
    return lambda c: rows[facet(c.facets)](c)


UNREVIEWED: Final[Mapping[fc.Draft, Stage]] = {
    fc.Draft.DRAFT: lambda c: s.DraftUnreviewed(pr=pr_of(c), subject=subject_of(c)),
    fc.Draft.READY: lambda c: s.Unreviewed(pr=pr_of(c), subject=subject_of(c)),
}
unreviewed: Stage = table(UNREVIEWED, lambda f: f.grading.draft)
REFUSAL: Final[Mapping[fc.Draft, Stage]] = {
    fc.Draft.DRAFT: lambda c: s.DraftReviewRefused(
        pr=pr_of(c), subject=subject_of(c), reason=c.seen.refusal
    ),
    fc.Draft.READY: lambda c: s.ReviewRefused(
        pr=pr_of(c), subject=subject_of(c), reason=c.seen.refusal
    ),
}
PLAN_EDITED: Final[Mapping[fc.Draft, Stage]] = {
    fc.Draft.DRAFT: lambda c: s.DraftPlanEdited(
        pr=pr_of(c), subject=subject_of(c), pinned=rd.pinned(c)
    ),
    fc.Draft.READY: lambda c: s.PlanEdited(
        pr=pr_of(c), subject=subject_of(c), pinned=rd.pinned(c)
    ),
}
DRAFTED: Final[Mapping[fc.E2E, Stage]] = {
    fc.E2E.WANTED: lambda c: held_or(
        c, "dispatch", c.facets.readiness.hold, s.DraftNeedsE2E(pr=pr_of(c))
    ),
    fc.E2E.NOT_WANTED: undrafting,
}
CHECKED: Final[Mapping[fc.Checks, Stage]] = {
    fc.Checks.PENDING: rd.pending,
    fc.Checks.GREEN: merging,
    fc.Checks.RECHECK: lambda case: held_or(
        case, "rerun", case.facets.readiness.hold, rd.rechecked(case)
    ),
    fc.Checks.READY_RED: rd.ready_red,
    fc.Checks.MISSING: rd.missing,
}
checked: Stage = table(CHECKED, lambda f: f.readiness.checks)
GATED: Final[Mapping[fc.Gate, Stage]] = {
    fc.Gate.MISSING: gated,
    fc.Gate.OPEN: checked,
}
APPROVED: Final[Mapping[fc.Draft, Stage]] = {
    fc.Draft.DRAFT: table(DRAFTED, lambda f: f.readiness.e2e),
    fc.Draft.READY: table(GATED, lambda f: f.readiness.gate),
}
REVIEWED: Final[Mapping[fc.Review, Stage]] = {
    fc.Review.NONE: unreviewed,
    fc.Review.UNGRADED: unreviewed,
    fc.Review.PLAN_EDITED: table(PLAN_EDITED, lambda f: f.grading.draft),
    fc.Review.REJECTED: lambda c: s.Rejected(pr=pr_of(c), reasons=rd.reasons(c)),
    fc.Review.REJECTED_AFTER_RULING: lambda c: s.Rejected(
        pr=pr_of(c), reasons=rd.reasons(c), tag=kinds.Tag.REJECTED_AFTER_RULING
    ),
    fc.Review.REJECTED_AGAIN: lambda c: s.RejectedAgain(
        pr=pr_of(c), reasons=rd.reasons(c), subject=subject_of(c)
    ),
    fc.Review.APPROVED: table(APPROVED, lambda f: f.grading.draft),
}
# pitboss#604: a draft's plan check waits for the run of its head.
UNCHECKED_WAITS: Final[Mapping[fc.PlanWait, Stage]] = {
    fc.PlanWait.NONE: lambda c: s.PlanUnchecked(pr=pr_of(c), subject=subject_of(c)),
    fc.PlanWait.RUN: lambda c: draft_running(c.seen.pr, c.seen.lights),
}
REFUSED_WAITS: Final[Mapping[fc.PlanWait, Stage]] = {
    **UNCHECKED_WAITS,
    fc.PlanWait.NONE: refused_plan,
}
PLANNED: Final[Mapping[fc.PlanCheck, Stage]] = {
    fc.PlanCheck.UNCHECKED: table(UNCHECKED_WAITS, lambda f: f.grading.wait),
    fc.PlanCheck.REFUSED: table(REFUSED_WAITS, lambda f: f.grading.wait),
    fc.PlanCheck.PASSED: table(REVIEWED, lambda f: f.grading.review),
}
planned: Stage = table(PLANNED, lambda f: f.grading.plan)
rerun: Stage = lambda c: stale(c.seen)
# pitboss#662: a stale failure is run again after its plan check and review.
STALE_REVIEWED: Final[Mapping[fc.Review, Stage]] = {
    **REVIEWED,
    fc.Review.APPROVED: rerun,
}
STALE_PLANNED: Final[Mapping[fc.PlanCheck, Stage]] = {
    **PLANNED,
    fc.PlanCheck.PASSED: table(STALE_REVIEWED, lambda f: f.grading.review),
}
stale_planned: Stage = table(STALE_PLANNED, lambda f: f.grading.plan)


def relocking(c: rd.Dossier) -> s.PullState:
    """Name the state of a relock PR whose checks are green.

    Args:
        c: the case.

    Returns:
        ``Relock``, held while a hold or runner pressure is on.
    """
    ungated = c.facets.readiness.gate is fc.Gate.MISSING
    state = (s.RelockUngated if ungated else s.Relock)(pr=pr_of(c))
    return held_or(c, "merge", c.facets.readiness.hold, state)


RELOCKED: Final[Mapping[fc.Checks, Stage]] = {
    **CHECKED,
    fc.Checks.GREEN: relocking,
}
relocked: Stage = table(RELOCKED, lambda f: f.readiness.checks)


def cleared(own: Mapping[fc.Sections, Stage], plan: Stage) -> Stage:
    """Make the stage of a PR that is clean, current and has no failure for good.

    A workflow's body has no Plan or review: its checks follow the failure stage
    (pitboss#605, #611, #663). Any other body goes on from its plan check.

    Args:
        own: the stage of each workflow's body.
        plan: the stage of any other body, which starts at the plan check.

    Returns:
        The stage.
    """
    return lambda c: own.get(c.facets.standing.sections, plan)(c)


# The stage of each workflow's body once it is clean and current.
OWN_BODIES = {fc.Sections.RELOCK: relocked, fc.Sections.PUBLISHED: checked}
FAILED: Final[Mapping[fc.Failure, Stage]] = {
    fc.Failure.NONE: cleared(OWN_BODIES, planned),
    fc.Failure.CROSS_REPO: lambda c: s.CrossRepo(
        pr=pr_of(c), causes=c.seen.flags.reds.causes
    ),
    fc.Failure.NO_SECRETS: lambda c: held_or(
        c, "dispatch", c.facets.readiness.hold, s.NoSecrets(pr=pr_of(c))
    ),
    fc.Failure.FAILED: failed,
    fc.Failure.BODY_REFUSED: body_refused,
    fc.Failure.OUTDATED: cleared(dict.fromkeys(OWN_BODIES, rerun), stale_planned),
    fc.Failure.REFUSED: table(REFUSAL, lambda f: f.grading.draft),
}
BASED: Final[Mapping[fc.Base, Stage]] = {
    fc.Base.BEHIND: lambda c: s.Behind(pr=pr_of(c), gate=c.seen.flags.gate),
    fc.Base.CURRENT: table(FAILED, lambda f: f.standing.failure),
}
TREED: Final[Mapping[fc.Tree, Stage]] = {
    fc.Tree.CONFLICT: lambda c: s.Conflict(pr=pr_of(c)),
    fc.Tree.CLEAN: table(BASED, lambda f: f.standing.base),
}
treed: Stage = table(TREED, lambda f: f.standing.tree)
SECTIONED: Final[Mapping[fc.Sections, Stage]] = {
    fc.Sections.MISSING: lacking,
    fc.Sections.RELOCK: treed,
    fc.Sections.PUBLISHED: treed,
    fc.Sections.COMPLETE: treed,
}
AFTER_STEPS: Final[Mapping[fc.PlanCheck, Stage]] = {
    **PLANNED,
    fc.PlanCheck.PASSED: unreviewed,
}
RULED: Final[Mapping[fc.Ruling, Stage]] = {
    fc.Ruling.STEPS_OPEN: lambda c: s.RulingSteps(
        pr=pr_of(c), steps=words(c), body=subject_of(c).body_digest
    ),
    fc.Ruling.OWNER: lambda c: s.RulingOwner(pr=pr_of(c), words=words(c)),
    fc.Ruling.STEPS_DONE: table(AFTER_STEPS, lambda f: f.grading.plan),
    fc.Ruling.NONE: table(SECTIONED, lambda f: f.standing.sections),
}
WAITING: Final[Mapping[fc.Waiting, Stage]] = {
    fc.Waiting.BLOCKED: lambda c: s.Blocked(pr=pr_of(c), on=c.seen.blocked),
    fc.Waiting.FREE: table(RULED, lambda f: f.standing.ruling),
}

TOTAL: Final[Sequence[tuple[Set[enum.Enum], type[enum.Enum]]]] = [
    (sights.SIGHTS.keys(), fc.Sight),
    (WAITING.keys(), fc.Waiting),
    (RULED.keys(), fc.Ruling),
    (SECTIONED.keys(), fc.Sections),
    (TREED.keys(), fc.Tree),
    (BASED.keys(), fc.Base),
    (FAILED.keys(), fc.Failure),
    (PLANNED.keys(), fc.PlanCheck),
    (STALE_PLANNED.keys(), fc.PlanCheck),
    (STALE_REVIEWED.keys(), fc.Review),
    (UNCHECKED_WAITS.keys(), fc.PlanWait),
    (REFUSED_WAITS.keys(), fc.PlanWait),
    (AFTER_STEPS.keys(), fc.PlanCheck),
    (REVIEWED.keys(), fc.Review),
    (UNREVIEWED.keys(), fc.Draft),
    (REFUSAL.keys(), fc.Draft),
    (PLAN_EDITED.keys(), fc.Draft),
    (APPROVED.keys(), fc.Draft),
    (DRAFTED.keys(), fc.E2E),
    (GATED.keys(), fc.Gate),
    (CHECKED.keys(), fc.Checks),
    (RELOCKED.keys(), fc.Checks),
]


def pull(
    texts: Texts, repo: str, wanted: int, gates: Gates = Gates()
) -> s.PullState | kinds.Unparseable:
    """Read a PR into its state.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        wanted: the number asked for, said in an ``Unparseable``.
        gates: holds, pressure and what of the PR is looked at.

    Returns:
        Its one state, or ``Unparseable``.
    """
    try:
        seen = sights.seen_as(gates.sight, look(texts, repo, gates))
        case = rd.dossier_of(seen, gates.sight)
        return WAITING[case.facets.standing.waiting](case)
    except Bad as bad:
        return unparseable(bad, wanted)
