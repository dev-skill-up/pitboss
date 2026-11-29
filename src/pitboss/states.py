"""The states: a closed, written-down set of algebraic types.

Each state carries everything the brief of its action reads. Some fields are strings;
nothing downstream parses them. The parser makes states, the machine reads their types,
the actions and the briefs read their fields.
"""

import dataclasses
import enum
from collections.abc import Sequence


class Source(enum.Enum):
    """The input a parser could not classify.

    Attributes:
        LIST: a list of PRs or tickets.
        PULL: a PR.
        COMMENTS: the comments of a PR.
        CHECKS: the check runs of a head.
        FILES: the files a PR changes.
        ISSUE: a ticket.
        RUNS: the workflow runs of a head.
    """

    LIST = enum.auto()
    PULL = enum.auto()
    COMMENTS = enum.auto()
    CHECKS = enum.auto()
    FILES = enum.auto()
    ISSUE = enum.auto()
    RUNS = enum.auto()


class Action(enum.Enum):
    """What an action does.

    Attributes:
        MERGE: merge a PR.
        UNDRAFT: mark a PR ready.
        UPDATE_BRANCH: merge the base into the branch.
        DISPATCH: start the e2e checks.
        PUSH: push the checked-out head to the PR's branch.
        REVIEW: post a review.
        PLAN_CHECK: post a plan check.
        RULING: post a ruling.
        PR_CREATE: open a draft PR for a ticket.
        FILE_TICKET: file a ticket.
        REPORT: print the brief of the state.
    """

    MERGE = enum.auto()
    UNDRAFT = enum.auto()
    UPDATE_BRANCH = enum.auto()
    DISPATCH = enum.auto()
    PUSH = enum.auto()
    REVIEW = enum.auto()
    PLAN_CHECK = enum.auto()
    RULING = enum.auto()
    PR_CREATE = enum.auto()
    FILE_TICKET = enum.auto()
    REPORT = enum.auto()


class Grade(enum.IntEnum):
    """What a review grades, worst first.

    Attributes:
        CHANGES_NEEDED: changes needed.
        APPROVED: approved.
    """

    CHANGES_NEEDED = 0
    APPROVED = 1


class Verdict(enum.Enum):
    """What a plan check says.

    Attributes:
        OK: the Plan passed.
        REFUSED: the Plan was refused.
    """

    OK = enum.auto()
    REFUSED = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ref:
    """A ticket named in full.

    Attributes:
        repo: ``owner/name``.
        number: the ticket.
    """

    repo: str
    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Handle:
    """What names a PR and what it says it fixes.

    Attributes:
        number: its number.
        head: its head sha.
        branch: its branch.
        node: its node id.
        fixes: the tickets its body fixes.
    """

    number: int
    head: str
    branch: str
    node: str
    fixes: Sequence[Ref]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Subject:
    """What a review records of the PR.

    Attributes:
        body_digest: the digest of the whole body.
        plan_digest: the digest of the Plan section.
        tickets: each ticket the body fixes and the digest of its body.
    """

    body_digest: str
    plan_digest: str
    tickets: Sequence[tuple[Ref, str]]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RulingSteps:
    """The newest event is a ruling: the worker does its steps.

    Attributes:
        pr: the PR.
        steps: the words of the ruling.
    """

    pr: Handle
    steps: str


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
class Conflict:
    """The PR conflicts with its base.

    Attributes:
        pr: the PR.
    """

    pr: Handle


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
class PlanUnchecked:
    """No plan check is recorded.

    Attributes:
        pr: the PR.
    """

    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PlanRefused:
    """The newest plan check refused the Plan.

    Attributes:
        pr: the PR.
        grounds: what the plan check says.
    """

    pr: Handle
    grounds: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unreviewed:
    """No review grades the head.

    Attributes:
        pr: the PR.
        subject: what a review records.
    """

    pr: Handle
    subject: Subject


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PlanEdited:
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
class PlanApproved:
    """The Plan is approved and the Execution is not.

    Attributes:
        pr: the PR.
        issues: what the review says of the Execution.
    """

    pr: Handle
    issues: Sequence[str]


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
class RejectedAgain:
    """The PR was rejected twice.

    Attributes:
        pr: the PR.
        reasons: what each rejecting review says.
    """

    pr: Handle
    reasons: Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class DraftNeedsE2E:
    """Approved, a draft, changes e2e files and has no e2e label.

    Attributes:
        pr: the PR.
    """

    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class DraftApproved:
    """Approved and a draft.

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
class Mergeable:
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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketClosed:
    """The ticket is closed.

    Attributes:
        number: the ticket.
    """

    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketNeedsPr:
    """The ticket is open and no open PR fixes it.

    Attributes:
        number: the ticket.
        title: its title.
    """

    number: int
    title: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketHasPr:
    """The ticket is open and an open PR fixes it.

    Attributes:
        number: the ticket.
        pull: the PR.
    """

    number: int
    pull: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unparseable:
    """An input the parser could not classify: a state like any other.

    Attributes:
        number: the PR or ticket, 0 when unknown.
        source: the input.
        field: the field.
        value: what it held, cut short.
    """

    number: int
    source: Source
    field: str
    value: str


PullState = (
    RulingSteps
    | RulingOwner
    | NoSections
    | Conflict
    | CheckRed
    | PlanUnchecked
    | PlanRefused
    | Unreviewed
    | PlanEdited
    | PlanApproved
    | Rejected
    | RejectedAgain
    | DraftNeedsE2E
    | DraftApproved
    | ChecksPending
    | Mergeable
    | Held
)
TicketState = TicketClosed | TicketNeedsPr | TicketHasPr
State = PullState | TicketState | Unparseable
