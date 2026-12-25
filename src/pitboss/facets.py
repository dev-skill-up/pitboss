"""The facets of a PR: every independent thing GitHub says of it, each a closed type.

The parser reads a PR into a ``Facets``; the parser's tables are a total function of it
(tables with a row for each value, checked by a test), so every input lands in
exactly one state by construction.
"""

from collections.abc import Sequence

from . import facet_types as ft
from . import kinds, markup
from .bodies import Opener, sections_kind
from .handles import Reds, explained
from .lights import GATES, Light, checks_of, named
from .seen import Dossier as Dossier, Seen
from .states import CheckRed, ChecksPending, RecheckReady
from .marks import checked_plan, gate_head
from .plan_waits import plan_wait_of
from .thread import Event, ReviewNote, rejecting, ruling_marks


def waiting_of(r: Seen) -> ft.Waiting:
    """Read whether the PR waits for an open item.

    Args:
        r: what was read.

    Returns:
        The facet.
    """
    return ft.Waiting.BLOCKED if r.blocked else ft.Waiting.FREE


def ruling_of(r: Seen) -> ft.Ruling:
    """Read what the newest event says of a ruling.

    The steps are done once the head or the body is not the one the ruling names.

    Args:
        r: what was read.

    Returns:
        The facet.
    """
    newest = r.events[-1] if r.events else None
    head, body = ruling_marks(r.texts[-1]) if r.events else ("", "")
    moved = (bool(head) and not r.pr.head.startswith(head)) or (
        bool(body) and body != r.subject.body_digest
    )
    kinds = {
        Event.RULING_OWNER: ft.Ruling.OWNER,
        Event.RULING_STEPS: ft.Ruling.STEPS_DONE if moved else ft.Ruling.STEPS_OPEN,
    }
    return kinds.get(newest, ft.Ruling.NONE) if newest else ft.Ruling.NONE


def checked(r: Seen) -> Sequence[tuple[str, Light]]:
    """Say the lights that are checks of the head (keyword: relock-gate).

    A relock whose gate has not approved the head does not count the gate's own
    status as a check, pending or failed, since no CI run or push ends it and the
    action that posts the review does (pitboss#611, pitboss#643).

    Args:
        r: what was read.

    Returns:
        Each light's name and colour, the gate's left out of such a relock.
    """
    relock = r.flags.sections.opener is Opener.RELOCK
    own = GATES if relock and gate_of(r) is ft.Gate.MISSING else {}
    return [(name, x) for name, x in r.lights if name not in own]


def failure_of(r: Seen) -> ft.Failure:
    """Read why the head's checks are not well.

    A job that started before an input it reads changed is run again by itself, so
    it is not a failure to fix.

    Args:
        r: what was read.

    Returns:
        The first that holds: another repository's file, a secret a Dependabot
        run is not given, a failure for good, a stale one, or a refusal of the lint.
    """
    lights = checked(r)
    # dispatch-again: a draft wanting its e2e run is dispatched again (pitboss#728).
    again = r.flags.reds.again if r.flags.draft and r.flags.e2e else ()
    excused = {*explained(r.flags.reds), *again}
    failed = [n for n, x in lights if x is Light.RED and n not in excused]
    stale = named(lights, Light.OUTDATED)
    refused = [n for n, x in lights if x is Light.REFUSED]
    body = [n for n, x in lights if x is Light.BODY_REFUSED]
    held = [
        (bool(r.flags.reds.causes), ft.Failure.CROSS_REPO),
        (bool(r.flags.reds.secrets), ft.Failure.NO_SECRETS),
        (bool(failed), ft.Failure.FAILED),
        (bool(body), ft.Failure.BODY_REFUSED),
        (bool(stale or r.flags.reds.jobs), ft.Failure.OUTDATED),
        (bool(refused), ft.Failure.REFUSED),
    ]
    return next((f for on, f in held if on), ft.Failure.NONE)


def pairs(r: Seen) -> Sequence[tuple[Event, str]]:
    """Pair each comment's event with its text.

    Args:
        r: what was read.

    Returns:
        Each event and text, in the order read.
    """
    return list(zip(r.events, r.texts, strict=True))


def plan_marks(r: Seen) -> Sequence[tuple[Event, str]]:
    """Read the plan checks of the current Plan, oldest first.

    Args:
        r: what was read.

    Returns:
        Each check's event and text.
    """
    return [
        (e, t)
        for e, t in pairs(r)
        if e in {Event.PLAN_OK, Event.PLAN_REFUSED}
        and checked_plan(t) == r.subject.plan_digest
    ]


def plan_of(r: Seen) -> ft.PlanCheck:
    """Read what the newest plan check of the current Plan says.

    Args:
        r: what was read.

    Returns:
        The facet.
    """
    marks = plan_marks(r)
    checks = {
        Event.PLAN_REFUSED: ft.PlanCheck.REFUSED,
        Event.PLAN_OK: ft.PlanCheck.PASSED,
    }
    return checks[marks[-1][0]] if marks else ft.PlanCheck.UNCHECKED


def last_of(r: Seen) -> ReviewNote | None:
    """Read the newest review that names the head.

    Args:
        r: what was read.

    Returns:
        The review, None with none.
    """
    mine = [
        x
        for x in r.reviews
        if r.pr.head.startswith(x.sha) or x.sha.startswith(r.pr.head)
    ]
    return mine[-1] if mine else None


def graded_of(r: Seen, last: ReviewNote) -> ft.Review:
    """Read what a review of the head grades.

    Args:
        r: what was read.
        last: the newest review of the head.

    Returns:
        The facet, for a review whose Plan is the one in the body. A first review
        that asked for changes of a body that has changed since is no review of the
        head: the fix may be in the body alone, and the same head is reviewed again
        (pitboss#645). A second stays ``REJECTED_AGAIN``, for the ruling; any after
        a ruling's steps are done is ``REJECTED_AFTER_RULING`` (pitboss#619).
    """
    ruled = Event.STEPS_DONE in r.events
    again = len([x for x in r.reviews if rejecting(x)]) >= 2
    moved = last.body not in {r.subject.body_digest, ""}
    ok = last.execution == "approved" or (last.plan == "approved" and r.flags.draft)
    rows = [
        (rejecting(last) and ruled, ft.Review.REJECTED_AFTER_RULING),
        (rejecting(last) and again, ft.Review.REJECTED_AGAIN),
        (rejecting(last) and moved, ft.Review.NONE),
        (rejecting(last), ft.Review.REJECTED),
        (ok, ft.Review.APPROVED),
    ]
    return next((x for on, x in rows if on), ft.Review.UNGRADED)


def review_of(r: Seen) -> ft.Review:
    """Read what the newest review of the head says.

    Args:
        r: what was read.

    Returns:
        The facet; an approval of a diff that adds a .md or .rst line approves
        nothing (``markup.held``, pitboss#635), so the head is reviewed again.
    """
    last = last_of(r)
    if last is None:
        return ft.Review.NONE
    if last.digest not in {*r.flags.digests, ""}:
        return ft.Review.PLAN_EDITED
    graded = graded_of(r, last)
    held = markup.held(r.subject.markup, graded is ft.Review.APPROVED)
    return ft.Review.UNGRADED if held else graded


def gate_of(r: Seen) -> ft.Gate:
    """Read whether the repository's gate has no approving review of the head.

    Args:
        r: what was read.

    Returns:
        ``MISSING`` when the repository has a gate and no comment in its form
        approves the head.
    """
    seen = [gate_head(t) for e, t in pairs(r) if e is Event.GATE_APPROVED]
    on = kinds.Form.ADVERSARIAL in r.subject.forms and r.pr.head not in seen
    return ft.Gate.MISSING if on else ft.Gate.OPEN


def hold_of(r: Seen) -> ft.Hold:
    """Read what withholds the writes of the PR.

    Args:
        r: what was read.

    Returns:
        The facet.
    """
    held = {"hold label": ft.Hold.LABEL, "hold": ft.Hold.HOLD}
    return held.get(r.flags.held, ft.Hold.PRESSURE if r.flags.pressed else ft.Hold.NONE)


def standing_of(r: Seen) -> ft.Standing:
    """Read where a PR stands in its repository.

    Args:
        r: what was read.

    Returns:
        The facets.
    """
    return ft.Standing(
        waiting=waiting_of(r),
        ruling=ruling_of(r),
        sections=sections_kind(r.flags.sections),
        tree=ft.Tree.CONFLICT if r.flags.conflict else ft.Tree.CLEAN,
        base=r.flags.base,
        failure=failure_of(r),
    )


def readiness_of(r: Seen) -> ft.Readiness:
    """Read what stands between a PR and its merge, from its ``checked`` lights.

    Args:
        r: what was read.

    Returns:
        The facets.
    """
    lights = [x for _, x in checked(r)]
    red = ft.Checks.READY_RED if r.flags.reds.failed_ready else checks_of(lights)
    return ft.Readiness(
        e2e=ft.E2E.WANTED if r.flags.e2e else ft.E2E.NOT_WANTED,
        gate=gate_of(r),
        checks=rerun_of(r.flags.reds)
        or (ft.Checks.RECHECK if r.flags.reds.recheck else red),
        hold=hold_of(r),
    )


def rerun_of(reds: Reds) -> ft.Checks | None:
    """Say whether the first job to run again ended with no verdict (before-tree).

    Args:
        reds: why the checks failed; the jobs of runs with no verdict come first.

    Returns:
        ``RERUN`` when that job is one, else none.
    """
    first = list(reds.recheck[:1])
    return ft.Checks.RERUN if first and first[0] in reds.unfinished else None


def reasons(c: Dossier) -> Sequence[str]:
    """Say what each review that asked for changes gave as grounds.

    Args:
        c: the case.

    Returns:
        The grounds, oldest first.
    """
    return [x.grounds for x in c.seen.reviews if rejecting(x)]


def pinned(c: Dossier) -> str:
    """Say the Plan digest the newest review of the head records.

    Args:
        c: the case.

    Returns:
        The digest.
    """
    return [x.digest for x in c.seen.reviews if c.seen.pr.head.startswith(x.sha)][-1]


def pending(case: Dossier) -> ChecksPending:
    """Name the state of an approved PR whose checks are not all green.

    Args:
        case: the case.

    Returns:
        ``ChecksPending`` with the checks that are not green.
    """
    names = [n for n, x in case.seen.lights if x is not Light.GREEN]
    return ChecksPending(pr=case.seen.pr, pending=names)


def missing(case: Dossier) -> ChecksPending:
    """Name the state of an approved PR whose required check has no run.

    Args:
        case: the case, whose checks are ``MISSING``.

    Returns:
        ``RECHECK_MISSING`` with the checks that have no run.
    """
    names = [n for n, x in case.seen.lights if x is Light.MISSING]
    return ChecksPending(pr=case.seen.pr, pending=names, tag=kinds.Tag.RECHECK_MISSING)


def rechecked(case: Dossier) -> RecheckReady:
    """Name the state of an approved PR or draft whose newest job run has no verdict.

    It is read before the state the PR merges in, so a PR whose auto-merge is on
    is rechecked too (keyword: check-ready).

    Args:
        case: the case, whose checks are ``RECHECK`` or ``RERUN``.

    Returns:
        ``RecheckReady`` with the job of that run.
    """
    return RecheckReady(pr=case.seen.pr, job=case.seen.flags.reds.recheck[0])


def ready_red(case: Dossier) -> CheckRed:
    """Name the state of an approved PR whose ``check-ready`` failed reading it.

    Args:
        case: the case, whose checks are ``READY_RED``.

    Returns:
        ``CheckRed`` with that check.
    """
    names = [job.name for job in case.seen.flags.reds.failed_ready]
    return CheckRed(pr=case.seen.pr, failed=names)


def dossier_of(r: Seen) -> Dossier:
    """Read a PR into its dossier.

    Args:
        r: what was read.

    Returns:
        What was read and every facet.
    """
    grading = ft.Grading(
        plan=plan_of(r),
        review=review_of(r),
        draft=ft.Draft.DRAFT if r.flags.draft else ft.Draft.READY,
        wait=plan_wait_of(r.lights, r.flags.draft),
    )
    facets = ft.Facets(
        standing=standing_of(r), grading=grading, readiness=readiness_of(r)
    )
    return Dossier(seen=r, facets=facets)
