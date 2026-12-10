"""The states: closed algebraic types, each carrying the tag the machine reads.

A state is one of a few shapes. A shape that several states share is one
class whose ``tag`` says which state it is, and only the states of that shape
are named in the type of its ``tag``; the others carry a tag of their own.
"""

import dataclasses
import functools
from collections.abc import Sequence
from typing import ClassVar, Literal

from .handles import Cause, Handle, Job, Ref
from .kinds import Form, Tag


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Subject:
    """What a review records of the PR.

    Attributes:
        body_digest: the digest of the whole body.
        plan_digest: the digest of the Plan section.
        tickets: each ticket the body fixes and the digest of its body.
        markup: each .md or .rst file the diff adds lines to, and how many.
        forms: the forms of review comment to write, in order.
    """

    body_digest: str
    plan_digest: str
    tickets: Sequence[tuple[Ref, str]]
    markup: Sequence[tuple[str, int]]
    forms: Sequence[Form] = (Form.INDEPENDENT,)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Blocked:
    """The PR cannot be worked on until open items are done.

    Attributes:
        pr: the PR.
        on: the open items its text or its trusted comments wait for.
        tag: its tag.
    """

    pr: Handle
    on: Sequence[Ref]
    tag: ClassVar[Tag] = Tag.BLOCKED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RulingSteps:
    """The newest event is a ruling: the worker does its steps.

    Attributes:
        pr: the PR.
        steps: the words of the ruling.
        body: the digest of the PR body, which the steps-done comment records.
        tag: its tag.
    """

    pr: Handle
    steps: str
    body: str
    tag: ClassVar[Tag] = Tag.RULING_STEPS


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RulingOwner:
    """The newest event is a ruling that escalates to the owner.

    Attributes:
        pr: the PR.
        words: the words of the ruling.
        tag: its tag.
    """

    pr: Handle
    words: str
    tag: ClassVar[Tag] = Tag.RULING_OWNER


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class NoSections:
    """The body lacks a section.

    Attributes:
        pr: the PR.
        missing: the names of the sections it lacks.
        tag: its tag.
    """

    pr: Handle
    missing: Sequence[str]
    tag: ClassVar[Tag] = Tag.NO_SECTIONS


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Behind:
    """The PR's branch is behind its base, which its rules require it not to be.

    Attributes:
        pr: the PR.
        gate: what the gate statuses of the head say, empty with none.
        tag: its tag.
    """

    pr: Handle
    gate: str
    tag: ClassVar[Tag] = Tag.BEHIND


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CheckRed:
    """A check of the head failed.

    Attributes:
        pr: the PR.
        failed: the names of the failed checks.
        tag: its tag.
    """

    pr: Handle
    failed: Sequence[str]
    tag: ClassVar[Tag] = Tag.CHECK_RED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Outdated:
    """A failure older than what it read: it needs a rerun.

    Attributes:
        pr: the PR.
        checks: the statuses that failed before the newest finished check; a
            comment runs them again.
        jobs: the failed jobs that read an input of another repository, or a branch,
            that has changed since they started; each is run again by itself.
        tag: its tag.
    """

    pr: Handle
    checks: Sequence[str]
    jobs: Sequence[Job] = ()
    tag: ClassVar[Tag] = Tag.OUTDATED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PlanRefused:
    """The newest plan check refused the Plan.

    Attributes:
        pr: the PR.
        grounds: what the plan check says.
        subject: what a check records.
        tag: its tag.
    """

    pr: Handle
    grounds: str
    subject: Subject
    tag: ClassVar[Tag] = Tag.PLAN_REFUSED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Rejected:
    """The review of the head says changes needed.

    Attributes:
        pr: the PR.
        reasons: what the review says.
        tag: ``REJECTED_AFTER_RULING`` after a ruling's steps are done (pitboss#619).
    """

    pr: Handle
    reasons: Sequence[str]
    tag: Literal[Tag.REJECTED, Tag.REJECTED_AFTER_RULING] = Tag.REJECTED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RejectedAgain:
    """The PR was rejected twice.

    Attributes:
        pr: the PR.
        reasons: what each rejecting review says.
        subject: what a ruling records.
        tag: its tag.
    """

    pr: Handle
    reasons: Sequence[str]
    subject: Subject
    tag: ClassVar[Tag] = Tag.REJECTED_AGAIN


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ChecksPending:
    """A check is not green and none failed: the PR waits for its checks.

    Attributes:
        pr: the PR.
        pending: the names of the checks waited for.
        tag: ``CHECKS_PENDING`` while a check of an approved PR runs;
            ``RECHECK_MISSING`` when none runs and ``pending`` are the required
            checks with no run (pitboss#595); ``DRAFT_CHECKS_PENDING`` while a
            check of a draft whose plan check is next runs (pitboss#604);
            ``BODY_REFUSED`` while the lint's refusal of the body waits for the
            lint to run again on the edited body (pitboss#681).
    """

    pr: Handle
    pending: Sequence[str]
    tag: Literal[
        Tag.CHECKS_PENDING,
        Tag.RECHECK_MISSING,
        Tag.DRAFT_CHECKS_PENDING,
        Tag.BODY_REFUSED,
    ] = Tag.CHECKS_PENDING


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RecheckReady:
    """Approved and ready, and the newest run of a job at the head has no verdict.

    ``check-ready``'s run read the PR before it was ready (keyword: check-ready), or
    a first attempt was cancelled or lost its runner (pitboss#595); GitHub runs it
    again only on a push or by hand, so its job is run again.

    Attributes:
        pr: the PR.
        job: the job of that run.
        tag: its tag.
    """

    pr: Handle
    job: Job
    tag: ClassVar[Tag] = Tag.RECHECK_READY


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Held:
    """Approved, and a hold or the runner pressure withholds the write.

    Attributes:
        pr: the PR.
        waiting: the action that waits.
        why: what holds it.
        tag: its tag.
    """

    pr: Handle
    waiting: str
    why: str
    tag: ClassVar[Tag] = Tag.HELD


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Queueable:
    """Approved, ready, every check green, and the base branch requires a queue.

    Attributes:
        pr: the PR.
        repo: ``owner/name``, for the brief that enables auto-merge.
        tag: its tag.
    """

    pr: Handle
    repo: str
    tag: ClassVar[Tag] = Tag.QUEUEABLE


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CrossRepo:
    """A check failed because of a file of another repository.

    Attributes:
        pr: the PR.
        causes: each such failure and the file that causes it.
        tag: its tag.
    """

    pr: Handle
    causes: Sequence[Cause]
    tag: ClassVar[Tag] = Tag.CROSS_REPO


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Plain:
    """A state that carries only its PR.

    Attributes:
        tag: which state: the daily relock's PR, a conflict, a Dependabot PR
            whose check lacked a secret,
            a draft waiting for its e2e label, an
            approved draft, a PR ready to merge, or one the queue merges.
        pr: the PR.
    """

    tag: Literal[
        Tag.RELOCK,
        Tag.RELOCK_UNGATED,
        Tag.CONFLICT,
        Tag.NO_SECRETS,
        Tag.DRAFT_NEEDS_E2E,
        Tag.DRAFT_APPROVED,
        Tag.MERGEABLE,
        Tag.QUEUED,
    ]
    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Subjected:
    """A state that carries its PR and what a review records of it.

    Attributes:
        tag: which state: a draft no review grades, a Plan with no check, a
            head no review grades, or an approved head the gate has no review of.
        pr: the PR.
        subject: what a review records.
    """

    tag: Literal[
        Tag.DRAFT_UNREVIEWED,
        Tag.PLAN_UNCHECKED,
        Tag.UNREVIEWED,
        Tag.UNGATED,
    ]
    pr: Handle
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    """The lint refused the newest review: a fresh one replaces it.

    Attributes:
        tag: which state: the review of a PR, or of a draft.
        pr: the PR.
        subject: what a review records.
        reason: what the lint said.
    """

    tag: Literal[Tag.REVIEW_REFUSED, Tag.DRAFT_REVIEW_REFUSED]
    pr: Handle
    subject: Subject
    reason: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Pinned:
    """The Plan changed since the newest review pinned it.

    Attributes:
        tag: which state: a PR, or a draft.
        pr: the PR.
        subject: what a review records.
        pinned: the digest the review recorded.
    """

    tag: Literal[Tag.PLAN_EDITED, Tag.DRAFT_PLAN_EDITED]
    pr: Handle
    subject: Subject
    pinned: str


Relock = functools.partial(Plain, tag=Tag.RELOCK)
RelockUngated = functools.partial(Plain, tag=Tag.RELOCK_UNGATED)
Conflict = functools.partial(Plain, tag=Tag.CONFLICT)
NoSecrets = functools.partial(Plain, tag=Tag.NO_SECRETS)
DraftNeedsE2E = functools.partial(Plain, tag=Tag.DRAFT_NEEDS_E2E)
DraftApproved = functools.partial(Plain, tag=Tag.DRAFT_APPROVED)
Mergeable = functools.partial(Plain, tag=Tag.MERGEABLE)
Queued = functools.partial(Plain, tag=Tag.QUEUED)
DraftUnreviewed = functools.partial(Subjected, tag=Tag.DRAFT_UNREVIEWED)
PlanUnchecked = functools.partial(Subjected, tag=Tag.PLAN_UNCHECKED)
Unreviewed = functools.partial(Subjected, tag=Tag.UNREVIEWED)
Ungated = functools.partial(Subjected, tag=Tag.UNGATED)
ReviewRefused = functools.partial(Refused, tag=Tag.REVIEW_REFUSED)
DraftReviewRefused = functools.partial(Refused, tag=Tag.DRAFT_REVIEW_REFUSED)
PlanEdited = functools.partial(Pinned, tag=Tag.PLAN_EDITED)
DraftPlanEdited = functools.partial(Pinned, tag=Tag.DRAFT_PLAN_EDITED)

PullState = (
    Plain
    | Subjected
    | Refused
    | Pinned
    | Blocked
    | RulingSteps
    | RulingOwner
    | NoSections
    | Behind
    | CrossRepo
    | CheckRed
    | Outdated
    | PlanRefused
    | Rejected
    | RejectedAgain
    | ChecksPending
    | RecheckReady
    | Queueable
    | Held
)
Ready = Plain | Queueable
