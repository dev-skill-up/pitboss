"""The states: closed algebraic types, each with all its action's brief reads."""

import dataclasses
from collections.abc import Sequence

from .kinds import Action as Action  # noqa: F401
from .kinds import Grade as Grade  # noqa: F401
from .kinds import Ruling as Ruling  # noqa: F401
from .handles import CrossRepo as CrossRepo, Handle as Handle, Job as Job
from .handles import Queueable as Queueable, Queued as Queued, Ref as Ref
from .kinds import Form as Form  # noqa: F401
from .kinds import Source as Source  # noqa: F401
from .kinds import Unparseable as Unparseable
from .kinds import Verdict as Verdict  # noqa: F401
from .ticketed import Claim as Claim, Priority as Priority  # noqa: F401
from .ticketed import TicketForm as TicketForm  # noqa: F401
from .ticketed import TicketClosed as TicketClosed
from .ticketed import TicketHasPr as TicketHasPr
from .ticketed import TicketNeedsPr as TicketNeedsPr
from .ticketed import Unprioritized as Unprioritized


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Subject:
    """What a review records of the PR.

    Attributes:
        body_digest: the digest of the whole body.
        plan_digest: the digest of the Plan section.
        tickets: each ticket the body fixes and the digest of its body.
        forms: the forms of review comment to write, in order.
    """

    body_digest: str
    plan_digest: str
    tickets: Sequence[tuple[Ref, str]]
    forms: Sequence[Form] = (Form.INDEPENDENT,)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Blocked:
    """The PR cannot be worked on until open items are done.

    Attributes:
        pr: the PR.
        on: the open items its text or its trusted comments wait for.
    """

    pr: Handle
    on: Sequence[Ref]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class DraftUnreviewed:  # noqa: SLD801
    """A draft that no review grades: its check covers the Plan only.

    Attributes:
        pr: the PR.
        subject: what a review records.
    """

    pr: Handle
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RulingSteps:
    """The newest event is a ruling: the worker does its steps.

    Attributes:
        pr: the PR.
        steps: the words of the ruling.
        body: the digest of the PR body, which the steps-done comment records.
    """

    pr: Handle
    steps: str
    body: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RulingOwner:
    """The newest event is a ruling that escalates to the owner.

    Attributes:
        pr: the PR.
        words: the words of the ruling.
    """

    pr: Handle
    words: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class NoSections:
    """The body lacks a section.

    Attributes:
        pr: the PR.
        missing: the names of the sections it lacks.
    """

    pr: Handle
    missing: Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Conflict:  # noqa: SLD801
    """The PR conflicts with its base.

    Attributes:
        pr: the PR.
    """

    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Behind:
    """The PR's branch is behind its base, which its rules require it not to be.

    Attributes:
        pr: the PR.
        gate: what the gate statuses of the head say, empty with none.
    """

    pr: Handle
    gate: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CheckRed:
    """A check of the head failed.

    Attributes:
        pr: the PR.
        failed: the names of the failed checks.
    """

    pr: Handle
    failed: Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Outdated:
    """A failure older than what it read: it needs a rerun.

    Attributes:
        pr: the PR.
        checks: the statuses that failed before the newest finished check; a
            comment runs them again.
        jobs: the failed jobs that read an input of another repository, or a branch,
            that has changed since they started; each is run again by itself.
    """

    pr: Handle
    checks: Sequence[str]
    jobs: Sequence[Job] = ()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ReviewRefused:  # noqa: SLD801
    """The lint refused the newest review comment: a fresh review replaces it.

    Attributes:
        pr: the PR.
        subject: what a review records.
        reason: what the lint said.
    """

    pr: Handle
    subject: Subject
    reason: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class DraftReviewRefused:  # noqa: SLD801
    """The lint refused a draft's review: a fresh Plan review replaces it.

    Attributes:
        pr: the PR.
        subject: what a review records.
        reason: what the lint said.
    """

    pr: Handle
    subject: Subject
    reason: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PlanUnchecked:  # noqa: SLD801
    """No plan check is recorded for the Plan as it is now.

    Attributes:
        pr: the PR.
        subject: what a check records.
    """

    pr: Handle
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PlanRefused:
    """The newest plan check refused the Plan.

    Attributes:
        pr: the PR.
        grounds: what the plan check says.
        subject: what a check records.
    """

    pr: Handle
    grounds: str
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unreviewed:  # noqa: SLD801
    """No review grades the head.

    Attributes:
        pr: the PR.
        subject: what a review records.
    """

    pr: Handle
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ungated:  # noqa: SLD801
    """The queue approves the head; the gate has no approving review of it.

    Attributes:
        pr: the PR.
        subject: what a review records, with the forms the gate reads.
    """

    pr: Handle
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class DraftPlanEdited:  # noqa: SLD801
    """The Plan of a draft changed since the newest review pinned it.

    Attributes:
        pr: the PR.
        subject: what a review records.
        pinned: the digest the review recorded.
    """

    pr: Handle
    subject: Subject
    pinned: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PlanEdited:  # noqa: SLD801
    """The Plan changed since the newest review pinned it.

    Attributes:
        pr: the PR.
        subject: what a review records.
        pinned: the digest the review recorded.
    """

    pr: Handle
    subject: Subject
    pinned: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Rejected:  # noqa: SLD801
    """The review of the head says changes needed.

    Attributes:
        pr: the PR.
        reasons: what the review says.
    """

    pr: Handle
    reasons: Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RejectedAgain:  # noqa: SLD801
    """The PR was rejected twice.

    Attributes:
        pr: the PR.
        reasons: what each rejecting review says.
        subject: what a ruling records.
    """

    pr: Handle
    reasons: Sequence[str]
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class DraftNeedsE2E:  # noqa: SLD801
    """Approved, a draft, changes e2e files and has no e2e label.

    Attributes:
        pr: the PR.
    """

    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class DraftApproved:  # noqa: SLD801
    """A draft that is approved: the Plan, and the Execution once it is ready.

    Attributes:
        pr: the PR.
    """

    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ChecksPending:
    """Approved and ready, a check is still running.

    Attributes:
        pr: the PR.
        pending: the names of the checks still running.
    """

    pr: Handle
    pending: Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Mergeable:  # noqa: SLD801
    """Approved, ready, every check green.

    Attributes:
        pr: the PR.
    """

    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Held:
    """Approved, and a hold or the runner pressure withholds the write.

    Attributes:
        pr: the PR.
        waiting: the action that waits.
        why: what holds it.
    """

    pr: Handle
    waiting: str
    why: str


PullState = (
    Blocked
    | DraftUnreviewed
    | ReviewRefused
    | Ungated
    | DraftReviewRefused
    | RulingSteps
    | RulingOwner
    | NoSections
    | Conflict
    | Behind
    | CrossRepo
    | CheckRed
    | Outdated
    | PlanUnchecked
    | PlanRefused
    | Unreviewed
    | PlanEdited
    | DraftPlanEdited
    | Rejected
    | RejectedAgain
    | DraftNeedsE2E
    | DraftApproved
    | ChecksPending
    | Mergeable
    | Queueable
    | Queued
    | Held
)
Ready = Mergeable | Queueable | Queued
TicketState = TicketClosed | Unprioritized | TicketNeedsPr | TicketHasPr
State = PullState | TicketState | Unparseable
