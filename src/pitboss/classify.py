"""The state of a PR: the first rule that holds, over what was read."""

import dataclasses
from collections.abc import Sequence

from . import states as s
from .lights import Light
from .seen import Seen
from .thread import (
    Event,
    ReviewNote,
    checked_plan,
    gate_head,
    grounds,
    ruling_marks,
    ruling_words,
)


def ruled(r: Seen) -> s.PullState | None:
    """Name the state when the newest event is a ruling.

    Args:
        r: what was read.

    Returns:
        The state, None when the newest event is not a ruling.
    """
    if not r.events:
        return None
    said = " ".join(x for x in (ruling_words(r.texts[-1]), grounds(r.texts[-1])) if x)
    kinds: dict[Event, s.PullState] = {
        Event.RULING_STEPS: steps_state(r, said),
        Event.RULING_OWNER: s.RulingOwner(pr=r.pr, words=said),
    }
    return kinds.get(r.events[-1])


def steps_state(r: Seen, said: str) -> s.PullState:
    """Name the state after a ruling that gives steps.

    The steps are done once the head or the body is not the one the ruling names.

    Args:
        r: what was read.
        said: the words of the ruling.

    Returns:
        ``RulingSteps`` while the PR is as the ruling saw it, else ``Unreviewed``.
    """
    head, body = ruling_marks(r.texts[-1])
    moved = [
        bool(head) and not r.pr.head.startswith(head),
        bool(body) and body != r.subject.body_digest,
    ]
    if any(moved):
        return planned(r) or unreviewed(r)
    return s.RulingSteps(pr=r.pr, steps=said, body=r.subject.body_digest)


def planned(r: Seen) -> s.PullState | None:
    """Name the state when the plan check asks for something.

    Args:
        r: what was read.

    Returns:
        The state, None when the newest plan check passed.
    """
    marks = [
        (e, t)
        for e, t in zip(r.events, r.texts, strict=True)  # noqa: SLD801
        if e in {Event.PLAN_OK, Event.PLAN_REFUSED}
        and checked_plan(t) == r.subject.plan_digest
    ]
    if not marks:
        return s.PlanUnchecked(pr=r.pr, subject=r.subject)
    if marks[-1][0] is Event.PLAN_REFUSED:
        said = grounds(marks[-1][1])
        return s.PlanRefused(pr=r.pr, grounds=said, subject=r.subject)
    return None


def graded(r: Seen, last: ReviewNote) -> s.PullState:
    """Name the state from the newest review of the head.

    Args:
        r: what was read.
        last: the newest review of the head.

    Returns:
        The state.
    """
    if "changes needed" in (last.plan, last.execution):
        why = [
            x.grounds for x in r.reviews if "changes needed" in (x.plan, x.execution)
        ]
        if len(why) >= 2:
            return s.RejectedAgain(pr=r.pr, reasons=why, subject=r.subject)
        return s.Rejected(pr=r.pr, reasons=why)
    if last.execution == "approved" or (last.plan == "approved" and r.flags.draft):
        return approved(r)
    return unreviewed(r)


def approved(r: Seen) -> s.PullState:
    """Name the state of an approved PR.

    Args:
        r: what was read.

    Returns:
        The state.
    """
    if r.flags.draft:
        what: dict[bool, tuple[s.PullState, str]] = {
            True: (s.DraftNeedsE2E(pr=r.pr), "dispatch"),
            False: (s.DraftApproved(pr=r.pr), "undraft"),
        }
        draft, waiting = what[r.flags.e2e]
        why = r.flags.held or (
            "runner pressure" if r.flags.pressed and r.flags.e2e else ""
        )
        return held_or(r, waiting, why, draft)
    if ungated(r):
        gate = dataclasses.replace(r.subject, forms=[s.Form.ADVERSARIAL])
        return s.Ungated(pr=r.pr, subject=gate)
    pending = [n for n, x in r.lights if x is not Light.GREEN]
    if pending or not r.lights:
        return s.ChecksPending(pr=r.pr, pending=pending)
    why = r.flags.held or ("runner pressure" if r.flags.pressed else "")
    return held_or(r, "merge", why, r.ready)


def ungated(r: Seen) -> bool:
    """Say whether the repository's gate has no approving review of the head.

    Args:
        r: what was read.

    Returns:
        Whether the repository has a gate and no comment in its form approves the
        head.
    """
    seen = [
        gate_head(t)
        for e, t in zip(r.events, r.texts, strict=True)  # noqa: SLD801
        if e is Event.GATE_APPROVED
    ]
    return s.Form.ADVERSARIAL in r.subject.forms and r.pr.head not in seen


def held_or(r: Seen, waiting: str, why: str, free: s.PullState) -> s.PullState:
    """Name a write as held when something holds it.

    Args:
        r: what was read.
        waiting: the action that waits.
        why: what holds it, empty with nothing.
        free: the state when nothing holds it.

    Returns:
        ``Held`` or the state as it is.
    """
    return s.Held(pr=r.pr, waiting=waiting, why=why) if why else free


def reds(r: Seen) -> tuple[Sequence[str], Sequence[str], Sequence[str]]:
    """Name the checks that failed for good, the stale ones and the refused ones.

    A job that started before an input it reads changed is run again by itself, so
    it is not a failure to fix.

    Args:
        r: what was read.

    Returns:
        The names that failed, the names that are stale (a comment reruns them)
        and the names the lint refused.
    """
    again = {j.name for j in r.flags.reds.jobs}
    crossed = {c.check for c in r.flags.reds.causes}
    failed = [n for n, x in r.lights if x is Light.RED and n not in again | crossed]
    stale = [n for n, x in r.lights if x is Light.OUTDATED]
    return failed, stale, [n for n, x in r.lights if x is Light.REFUSED]


def gated(r: Seen) -> s.PullState | None:
    """Name the state when the PR is not ready to be checked or reviewed.

    Args:
        r: what was read.

    Returns:
        The state, None when nothing stands in the way.
    """
    missing = [n for n in ("Plan", "Execution") if n not in r.flags.sections]
    failed, stale, refused = reds(r)
    held: list[tuple[bool, s.PullState]] = [
        (bool(missing), s.NoSections(pr=r.pr, missing=missing)),
        (r.flags.conflict, s.Conflict(pr=r.pr)),
        (r.flags.behind, s.Behind(pr=r.pr, gate=r.flags.gate)),
        (bool(r.flags.reds.causes), s.CrossRepo(pr=r.pr, causes=r.flags.reds.causes)),
        (bool(failed), s.CheckRed(pr=r.pr, failed=failed)),
        (bool(stale or r.flags.reds.jobs), outdated(r, stale)),
        (bool(refused), refusal(r)),
    ]
    return next((state for on, state in held if on), None)


def outdated(r: Seen, stale: Sequence[str]) -> s.PullState:
    """Name the state of failures that were before a change they read.

    Args:
        r: what was read.
        stale: the statuses that failed before the newest finished check.

    Returns:
        ``Outdated``.
    """
    return s.Outdated(pr=r.pr, checks=stale, jobs=r.flags.reds.jobs)


def refusal(r: Seen) -> s.PullState:
    """Name the state when the lint refused the newest review comment.

    A draft's review grades the Plan only, so its fresh review does too.

    Args:
        r: what was read.

    Returns:
        ``DraftReviewRefused`` for a draft, else ``ReviewRefused``.
    """
    if r.flags.draft:
        return s.DraftReviewRefused(pr=r.pr, subject=r.subject, reason=r.refusal)
    return s.ReviewRefused(pr=r.pr, subject=r.subject, reason=r.refusal)


def blocked(r: Seen) -> s.PullState | None:
    """Name the state when the PR waits for an item that is still open.

    Args:
        r: what was read.

    Returns:
        ``Blocked`` with the open items, None when it waits for none.
    """
    return s.Blocked(pr=r.pr, on=r.blocked) if r.blocked else None


def unreviewed(r: Seen) -> s.PullState:
    """Name the state of a PR no review grades.

    A draft's check covers the Plan only (quire's ``ci.md``, keyword: draft), so
    a draft gets a Plan review and its Execution is reviewed once it is ready.

    Args:
        r: what was read.

    Returns:
        ``DraftUnreviewed`` for a draft, else ``Unreviewed``.
    """
    if r.flags.draft:
        return s.DraftUnreviewed(pr=r.pr, subject=r.subject)
    return s.Unreviewed(pr=r.pr, subject=r.subject)


def named(r: Seen) -> s.PullState:
    """Name the state of a PR.

    Args:
        r: what was read.

    Returns:
        The one state, the first rule that holds.
    """
    mine = [
        x
        for x in r.reviews
        if r.pr.head.startswith(x.sha) or x.sha.startswith(r.pr.head)
    ]
    first = blocked(r) or ruled(r) or gated(r) or planned(r)
    if first is not None:
        return first
    if not mine:
        return unreviewed(r)
    if mine[-1].digest and mine[-1].digest not in r.flags.digests:
        edited = s.DraftPlanEdited if r.flags.draft else s.PlanEdited
        return edited(pr=r.pr, subject=r.subject, pinned=mine[-1].digest)
    return graded(r, mine[-1])
