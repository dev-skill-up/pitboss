"""The state of a PR: the first rule that holds, over what was read."""

import dataclasses
import enum
from collections.abc import Mapping, Sequence, Set

from . import states as s
from .reading import one_of, text_of
from .thread import Event, RULING, ReviewNote, grounds

GREEN = {"success", "neutral", "skipped"}
PENDING = {"queued", "in_progress", "waiting", "pending", "requested"}
RED = {
    "failure",
    "cancelled",
    "timed_out",
    "action_required",
    "stale",
    "startup_failure",
}


class Light(enum.Enum):
    """What a check run says.

    Attributes:
        GREEN: passed.
        RED: failed.
        PENDING: not finished.
    """

    GREEN = enum.auto()
    RED = enum.auto()
    PENDING = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Seen:
    """What the parser reads of a PR before it names the state.

    Attributes:
        pr: its handle.
        subject: what a review records.
        events: the trusted comments that are forms, oldest first.
        texts: what each event says, as written, in the same order.
        reviews: its reviews, oldest first.
        lights: each check run, its name and what it says.
        draft: whether it is a draft.
        conflict: whether it conflicts.
        held: what holds its writes, empty with nothing.
        pressed: whether the runner pressure withholds its writes but the undraft.
        e2e: whether it changes e2e files and has no e2e label.
        sections: the names of the sections the body has.
        digests: the Plan digests a review may record.
    """

    pr: s.Handle
    subject: s.Subject
    events: Sequence[Event]
    texts: Sequence[str]
    reviews: Sequence[ReviewNote]
    lights: Sequence[tuple[str, Light]]
    draft: bool
    conflict: bool
    held: str
    pressed: bool
    e2e: bool
    sections: Set[str]
    digests: Sequence[str]


def check_light(check: Mapping[str, object]) -> Light:
    """Say what a check run says.

    Args:
        check: a check run.

    Returns:
        Its light.
    """
    status = one_of(
        s.Source.CHECKS,
        "status",
        text_of(s.Source.CHECKS, check, "status"),
        PENDING | {"completed"},
    )
    if status != "completed":
        return Light.PENDING
    said = text_of(s.Source.CHECKS, check, "conclusion")
    one_of(s.Source.CHECKS, "conclusion", said, GREEN | RED)
    return Light.GREEN if said in GREEN else Light.RED


def ruled(r: Seen) -> s.PullState | None:
    """Name the state when the newest event is a ruling.

    Args:
        r: what was read.

    Returns:
        The state, None when the newest event is not a ruling.
    """
    if not r.events:
        return None
    words = RULING.search(r.texts[-1])
    said = words.group(1) if words else ""
    kinds: dict[Event, s.PullState] = {
        Event.RULING_STEPS: s.RulingSteps(pr=r.pr, steps=said),
        Event.RULING_OWNER: s.RulingOwner(pr=r.pr, words=said),
    }
    return kinds.get(r.events[-1])


def planned(r: Seen) -> s.PullState | None:
    """Name the state when the plan check asks for something.

    Args:
        r: what was read.

    Returns:
        The state, None when the newest plan check passed.
    """
    marks = [
        (e, t)
        for e, t in zip(r.events, r.texts, strict=True)
        if e in {Event.PLAN_OK, Event.PLAN_REFUSED}
    ]
    if not marks:
        return s.PlanUnchecked(pr=r.pr)
    if marks[-1][0] is Event.PLAN_REFUSED:
        return s.PlanRefused(pr=r.pr, grounds=grounds(marks[-1][1]))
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
            return s.RejectedAgain(pr=r.pr, reasons=why)
        return s.Rejected(pr=r.pr, reasons=why)
    if last.execution != "approved":
        if last.plan == "approved":
            return s.PlanApproved(pr=r.pr, issues=[last.grounds])
        return s.Unreviewed(pr=r.pr, subject=r.subject)
    return approved(r)


def approved(r: Seen) -> s.PullState:
    """Name the state of an approved PR.

    Args:
        r: what was read.

    Returns:
        The state.
    """
    if r.draft:
        what: dict[bool, tuple[s.PullState, str]] = {
            True: (s.DraftNeedsE2E(pr=r.pr), "dispatch"),
            False: (s.DraftApproved(pr=r.pr), "undraft"),
        }
        draft, waiting = what[r.e2e]
        why = r.held or ("runner pressure" if r.pressed and r.e2e else "")
        return held_or(r, waiting, why, draft)
    pending = [n for n, x in r.lights if x is not Light.GREEN]
    if pending or not r.lights:
        return s.ChecksPending(pr=r.pr, pending=pending)
    why = r.held or ("runner pressure" if r.pressed else "")
    return held_or(r, "merge", why, s.Mergeable(pr=r.pr))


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


def named(r: Seen) -> s.PullState:
    """Name the state of a PR.

    Args:
        r: what was read.

    Returns:
        The one state, the first rule that holds.
    """
    asked = ruled(r)
    if asked is not None:
        return asked
    missing = [n for n in ("Plan", "Execution") if n not in r.sections]
    failed = [n for n, x in r.lights if x is Light.RED]
    checked = planned(r)
    mine = [
        x
        for x in r.reviews
        if r.pr.head.startswith(x.sha) or x.sha.startswith(r.pr.head)
    ]
    if missing:
        return s.NoSections(pr=r.pr, missing=missing)
    if r.conflict:
        return s.Conflict(pr=r.pr)
    if failed:
        return s.CheckRed(pr=r.pr, failed=failed)
    if checked is not None:
        return checked
    if not mine:
        return s.Unreviewed(pr=r.pr, subject=r.subject)
    if mine[-1].digest and mine[-1].digest not in r.digests:
        return s.PlanEdited(pr=r.pr, subject=r.subject, pinned=mine[-1].digest)
    return graded(r, mine[-1])
