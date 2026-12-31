"""The parser: the only code that reads GitHub data, and the state of a PR.

It returns one state, or Unparseable: anything it cannot map to a known value
names the input and the field. No I/O. The state of a PR is a total function of its
facets.

Each stage is a table with a row for each value of one closed facet type, and ``TOTAL``
lists the tables with their types: a test fails for a value with no row, so no PR falls
through. Strings are never read here: they are fields the states carry.
"""

import dataclasses
import enum
from collections.abc import Callable, Mapping, Sequence, Set
from typing import Final

from . import facet_types as fc
from . import facets as rd
from . import states as s
from . import any_state, handles, kinds, machine, overdue, verdicts
from .lights import Light
from .thread import grounds
from .outdated import refused_body, stale
from .bad import Bad, Fields
from .plan_waits import draft_running
from .pulls import landing, life_of
from .reading import one
from .refusal import unparseable
from .seen import Gates as Gates, Texts as Texts, handle_of, look
from .unowned import unowned
from . import stage_rows as rows
from .stage_rows import Stage as Stage, held_or, pr_of, subject_of, table


def refused_plan(c: rd.Dossier) -> s.PullState:
    """Name the state of a Plan the newest check refused.

    Args:
        c: the case.

    Returns:
        ``PlanRefused`` with the check's grounds.
    """
    said = grounds(rd.plan_marks(c.seen)[-1][1])
    return s.PlanRefused(pr=c.seen.pr, grounds=said, subject=c.seen.subject)


def failed(c: rd.Dossier) -> s.PullState:
    """Name the state when a check failed for good.

    Args:
        c: the case.

    Returns:
        ``CheckRed`` with the names of the checks, ``RELOCK_RED`` of a relock (#702).
    """
    skip = handles.explained(c.seen.flags.reds)
    names = [n for n, x in rd.checked(c.seen) if x is Light.RED and n not in skip]
    red = s.CheckRed(pr=c.seen.pr, failed=names)
    relock = dataclasses.replace(red, tag=kinds.Tag.RELOCK_RED)
    return relock if c.facets.standing.sections is fc.Sections.RELOCK else red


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
running: Stage = lambda c: draft_running(c.seen.pr, c.seen.lights)
DRAFTED: Final[Mapping[fc.E2E, Stage]] = {
    fc.E2E.WANTED: lambda c: held_or(
        c, "dispatch", c.facets.readiness.hold, s.DraftNeedsE2E(pr=pr_of(c))
    ),
    fc.E2E.RUNNING: running,
    fc.E2E.NOT_WANTED: rows.undrafting,
}
CHECKED: Final[Mapping[fc.Checks, Stage]] = {
    fc.Checks.PENDING: rd.pending,
    fc.Checks.GREEN: rows.merging,
    fc.Checks.RECHECK: lambda case: held_or(
        case, "rerun", case.facets.readiness.hold, rd.rechecked(case)
    ),
    fc.Checks.READY_RED: rd.ready_red,
    fc.Checks.MISSING: rd.missing,
}
checked: Stage = table(CHECKED, lambda f: f.readiness.checks)
# Only what this parser read as reviewed is armed, and nothing under a hold: a
# relock lands after its pins-check (keyword: undraft-arms, pitboss#748).
UNHELD: Final[Mapping[fc.Hold, Stage]] = {
    fc.Hold.NONE: rd.unarmed,
    fc.Hold.LABEL: rd.pending,
    fc.Hold.HOLD: rd.pending,
    fc.Hold.PRESSURE: rd.pending,
}
ARMING: Final[Mapping[fc.Arming, Stage]] = {
    fc.Arming.ARMED: rd.pending,
    fc.Arming.UNARMED: table(UNHELD, lambda f: f.readiness.hold),
    fc.Arming.REFUSED: rd.pending,
}
REVIEW_CHECKED: Final[Mapping[fc.Checks, Stage]] = {
    **CHECKED,
    fc.Checks.PENDING: table(ARMING, lambda f: f.readiness.arming),
}
GATED: Final[Mapping[fc.Gate, Stage]] = {
    fc.Gate.MISSING: rows.gated,
    fc.Gate.OPEN: table(REVIEW_CHECKED, lambda f: f.readiness.checks),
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
UNCHECKED_WAITS: Final[Mapping[fc.PlanWait, Stage]] = {
    fc.PlanWait.NONE: lambda c: s.PlanUnchecked(pr=pr_of(c), subject=subject_of(c)),
    fc.PlanWait.RUN: running,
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
# pitboss#604, #662: a draft waits for its run; a stale failure is run last.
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
        ``RelockUngated``, else ``landing``'s, held while a hold or pressure is on.
    """
    ungated = c.facets.readiness.gate is fc.Gate.MISSING
    state = s.RelockUngated(pr=pr_of(c)) if ungated else landing(c.seen.ready)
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
    fc.Failure.BODY_REFUSED: lambda c: refused_body(c.seen),
    fc.Failure.OUTDATED: cleared(dict.fromkeys(OWN_BODIES, rerun), stale_planned),
    fc.Failure.REFUSED: table(REFUSAL, lambda f: f.grading.draft),
}
behind: Stage = lambda c: s.Behind(pr=pr_of(c), gate=c.seen.flags.gate)
BASED: Final[Mapping[fc.Base, Stage]] = {
    fc.Base.BEHIND: behind,
    fc.Base.STALLED: behind,
    fc.Base.CURRENT: table(FAILED, lambda f: f.standing.failure),
}
TREED: Final[Mapping[fc.Tree, Stage]] = {
    fc.Tree.CONFLICT: lambda c: s.Conflict(pr=pr_of(c)),
    fc.Tree.CLEAN: table(BASED, lambda f: f.standing.base),
}
treed: Stage = table(TREED, lambda f: f.standing.tree)
SECTIONED: Final[Mapping[fc.Sections, Stage]] = {
    fc.Sections.MISSING: rows.lacking,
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
        pr=pr_of(c), steps=rows.words(c), body=subject_of(c).body_digest
    ),
    fc.Ruling.OWNER: lambda c: s.RulingOwner(pr=pr_of(c), words=rows.words(c)),
    fc.Ruling.STEPS_DONE: table(AFTER_STEPS, lambda f: f.grading.plan),
    fc.Ruling.NONE: table(SECTIONED, lambda f: f.standing.sections),
}
WAITING: Final[Mapping[fc.Waiting, Stage]] = {
    fc.Waiting.BLOCKED: lambda c: s.Blocked(pr=pr_of(c), on=c.seen.blocked),
    fc.Waiting.FREE: table(RULED, lambda f: f.standing.ruling),
}


Found = s.PullState | kinds.Unparseable
Pair = tuple[Found, Found]
Reading = Callable[[Fields, Texts, str, Gates], Pair]


def state_of(case: rd.Dossier) -> Found:
    """Run the tables on a dossier.

    Args:
        case: the dossier.

    Returns:
        The state its facets give.
    """
    return WAITING[case.facets.standing.waiting](case)


def opened(pull: Fields, texts: Texts, repo: str, gates: Gates) -> Pair:
    """Read an open PR into its dossier, and run the tables on it.

    Args:
        pull: the PR.
        texts: what was read.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        The two states ``read`` gives.
    """
    case = rd.dossier_of(unowned(look(pull, texts, repo, gates)))
    aside = verdicts.facets_of(case.seen, case.facets, rd.checked(case.seen))
    return state_of(case), state_of(dataclasses.replace(case, facets=aside))


def both(state: Found) -> Pair:
    """Give one state as the PR's and as its merge verdict's.

    Args:
        state: the state.

    Returns:
        It, twice.
    """
    return state, state


# A PR that ended is terminal, whatever else was read of it (pitboss#711).
LIVES: Final[Mapping[fc.Life, Reading]] = {
    fc.Life.OPEN: opened,
    fc.Life.MERGED: lambda pull, texts, repo, gates: both(
        s.Plain(tag=kinds.Tag.PULL_MERGED, pr=handle_of(pull, repo))
    ),
    fc.Life.CLOSED: lambda pull, texts, repo, gates: both(
        s.Plain(tag=kinds.Tag.PULL_CLOSED, pr=handle_of(pull, repo))
    ),
}


TOTAL: Final[Sequence[tuple[Set[enum.Enum], type[enum.Enum]]]] = [
    (LIVES.keys(), fc.Life),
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
    (UNHELD.keys(), fc.Hold),
    (ARMING.keys(), fc.Arming),
    (REVIEW_CHECKED.keys(), fc.Checks),
    (RELOCKED.keys(), fc.Checks),
]


def read(texts: Texts, repo: str, wanted: int, gates: Gates = Gates()) -> Pair:
    """Read a PR once into its state, and the state its merge verdict is keyed on.

    ``act`` and ``check-ready`` both read here (keyword: one-parse): the second
    state is the same tables run on the same dossier with what is not the PR's own
    set aside (``verdicts.py``).

    Args:
        texts: what was read.
        repo: ``owner/name``.
        wanted: the number asked for, said in an ``Unparseable``.
        gates: holds and pressure.

    Returns:
        Its one state and that state, or ``Unparseable`` for both.
    """
    try:
        found = one(kinds.Source.PULL, texts.pull)
        return LIVES[life_of(found)](found, texts, repo, gates)
    except Bad as bad:
        return both(unparseable(bad, wanted))


def pull(
    texts: Texts, repo: str, wanted: int, gates: Gates = Gates()
) -> s.PullState | kinds.Unparseable:
    """Read a PR into its state.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        wanted: the number asked for, said in an ``Unparseable``.
        gates: holds and pressure.

    Returns:
        Its one state, or ``Unparseable``.
    """
    return read(texts, repo, wanted, gates)[0]


def watched(texts: Texts, repo: str, wanted: int, gates: Gates) -> any_state.Parsed:
    """Read a PR once, as ``Overdue`` when it waited too long, and its verdict.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        wanted: the number asked for, said in an ``Unparseable``.
        gates: holds, pressure and the time.

    Returns:
        Its state, and whether ``check-ready`` passes.
    """
    found, verdict = read(texts, repo, wanted, gates)
    late = overdue.gate_all([found], overdue.time_of_answer(texts.pull), gates.now)
    return any_state.Parsed(state=late[0], ready=machine.merge_ready(verdict))
