"""The enumerations the states and the actions name, and the unread input."""

import dataclasses
import datetime
import enum
from typing import ClassVar, Literal

EPOCH = datetime.datetime.min.replace(tzinfo=datetime.UTC)


class Source(enum.Enum):
    """The input a parser could not classify.

    Attributes:
        LIST: a list of PRs or tickets.
        PULL: a PR.
        COMMENTS: the comments of a PR.
        CHECKS: the check runs of a head.
        FILES: the files a PR changes.
        ISSUE: a ticket.
        RUNS: the workflow runs of a head, and a job of one.
        STATUSES: the commit statuses of a head.
        RULES: the rules that apply to a branch.
        WORKFLOW: a workflow file.
        COMMITS: a commit of a branch.
        TREE: the files of a branch.
        ANNOTATIONS: what a check run says of the lines that failed.
        REPOS: the repositories of an owner.
        BRANCHES: the remote branches of a repository.
        RUNNERS: the workflow runs of a repository, which say its runner pressure.
        PERMISSIONS: a commenter's permission on a repository (keyword: trust).
        QUEUE: the merge queue branches of a PR (keyword: merge-queue-entry).
        LOGS: the log of a job of Actions.
        SLOTS: a row of the ledger of the worker slots (keyword: idle-slot).
        LABELS: the labels of a repository, which say whether it keeps one PR in
            flight (keyword: in-flight).
    """

    LIST = enum.auto()
    PULL = enum.auto()
    COMMENTS = enum.auto()
    CHECKS = enum.auto()
    FILES = enum.auto()
    ISSUE = enum.auto()
    RUNS = enum.auto()
    STATUSES = enum.auto()
    RULES = enum.auto()
    WORKFLOW = enum.auto()
    COMMITS = enum.auto()
    TREE = enum.auto()
    ANNOTATIONS = enum.auto()
    REPOS = enum.auto()
    BRANCHES = enum.auto()
    RUNNERS = enum.auto()
    PERMISSIONS = enum.auto()
    QUEUE = enum.auto()
    LOGS = enum.auto()
    SLOTS = enum.auto()
    LABELS = enum.auto()


class Action(enum.Enum):
    """What an action does.

    Attributes:
        MERGE: merge a PR.
        ENQUEUE: say how to put a PR in the merge queue.
        UNDRAFT: mark a PR ready.
        UPDATE_BRANCH: merge the base into the branch.
        DISPATCH: start the e2e checks.
        PUSH: push the checked-out head to the PR's branch.
        REVIEW: post a review of the Plan and the Execution.
        REVIEW_PLAN: post a review of the Plan of a draft.
        PLAN_CHECK: post a plan check.
        RULING: post a ruling.
        STEPS_DONE: post that the steps of a ruling are done.
        PR_CREATE: open a draft PR for a ticket.
        FILE_TICKET: file a ticket.
        RERUN: comment, which starts the checks that listen for comments.
        RERUN_JOB: run one job of a workflow run again.
        BLOCK: state what a PR cannot be worked on until.
        BLOCK_TICKET: state what a ticket cannot be worked on until, in its body.
        DELETE_BRANCH: delete a remote branch.
        MERGE_RELOCK: run ``bats pins-check`` on the daily relock's PR and merge it.
        PINS_CHECK: run ``bats pins-check`` on a PR (the write of ``MERGE_RELOCK``).
        GATE_RELOCK: run ``bats pins-check`` on a relock; at 0, post the gate review.
        SPLIT: file each step a parent lists and close the parent, ``Broken into``.
        NOTE: comment on a ticket.
        CLOSE: close a ticket.
        FILE_BUG: file a ticket in pitboss for an input the parser could not read.
        IMPOSSIBLE: say that only the owner can act, with the owner's ruling.
        STALLED: say that a wait outlived its bound.
        READ_REFUSED: say the path ``gh`` refused to read and its words; write nothing.
        REMOVE_WORKTREE: remove a directory of worktrees that nothing keeps.
        ASSIGN: give an idle worker slot the head of ``next`` (keyword: idle-slot).
    """

    MERGE = enum.auto()
    ENQUEUE = enum.auto()
    UNDRAFT = enum.auto()
    UPDATE_BRANCH = enum.auto()
    DISPATCH = enum.auto()
    PUSH = enum.auto()
    REVIEW = enum.auto()
    REVIEW_PLAN = enum.auto()
    PLAN_CHECK = enum.auto()
    RULING = enum.auto()
    STEPS_DONE = enum.auto()
    PR_CREATE = enum.auto()
    FILE_TICKET = enum.auto()
    RERUN = enum.auto()
    RERUN_JOB = enum.auto()
    BLOCK = enum.auto()
    BLOCK_TICKET = enum.auto()
    DELETE_BRANCH = enum.auto()
    MERGE_RELOCK = enum.auto()
    PINS_CHECK = enum.auto()
    GATE_RELOCK = enum.auto()
    SPLIT = enum.auto()
    NOTE = enum.auto()
    CLOSE = enum.auto()
    FILE_BUG = enum.auto()
    IMPOSSIBLE = enum.auto()
    STALLED = enum.auto()
    READ_REFUSED = enum.auto()
    REMOVE_WORKTREE = enum.auto()
    ASSIGN = enum.auto()


class Awaited(enum.Enum):
    """The event a waiting state waits on: one pitboss can read.

    Attributes:
        CHECK_RUN: a check run of the head.
        MERGE_QUEUE: the entry of the PR in the merge queue.
        PULL: a PR.
        ITEMS: the open items a text names.
        RUNNERS: a runner for a queued run.
        HOLD: the hold label, the caller's hold or runner pressure lifting.
        WORKFLOW_RUN: the run of a job of the head.
        NEW_HEAD: a push to the PR's branch.
        OTHER_REPOSITORY: a change of a file of another repository.
        BODY_EDIT: the PR's body gaining the sections it lacks: every look parses
            the body again, so the state ends when the sections are there (pitboss#694).
    """

    CHECK_RUN = enum.auto()
    MERGE_QUEUE = enum.auto()
    PULL = enum.auto()
    ITEMS = enum.auto()
    RUNNERS = enum.auto()
    HOLD = enum.auto()
    WORKFLOW_RUN = enum.auto()
    NEW_HEAD = enum.auto()
    OTHER_REPOSITORY = enum.auto()
    BODY_EDIT = enum.auto()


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


class Ruling(enum.Enum):
    """What a ruling says.

    Attributes:
        STEPS: the worker does the steps.
        ESCALATE: the owner decides.
    """

    STEPS = enum.auto()
    ESCALATE = enum.auto()


class Form(enum.Enum):
    """A form of review comment a repository reads.

    Attributes:
        INDEPENDENT: the form the queue reads: grades, digests and tickets.
        ADVERSARIAL: the form of the ``adversarial-review`` gate of a repository.
    """

    INDEPENDENT = enum.auto()
    ADVERSARIAL = enum.auto()


class Tag(enum.Enum):
    """Every state, closed: the machine reads only this.

    Attributes:
        BLOCKED: the PR waits for open items.
        DRAFT_UNREVIEWED: a draft no review grades yet.
        REVIEW_REFUSED: the lint refused the newest review.
        UNGATED: approved, the gate has no review of the head.
        DRAFT_REVIEW_REFUSED: the lint refused a draft's review.
        RULING_STEPS: a ruling whose steps the worker does.
        RULING_OWNER: a ruling that goes to the owner.
        NO_SECTIONS: the body lacks a section.
        RELOCK: the daily relock's PR, whose review is ``bats pins-check``.
        RELOCK_QUEUEABLE: a relock whose base keeps a merge queue (pitboss#709).
        RELOCK_UNGATED: a relock whose gate has not approved the head.
        RELOCK_RED: a relock whose check failed: its next run replaces its head (#702).
        CONFLICT: the PR conflicts with its base.
        BEHIND: the branch is behind its base.
        CROSS_REPO: a file of another repository fails a check.
        NO_SECRETS: a Dependabot PR's check failed for a secret its run is not given.
        CHECK_RED: a check of the head failed.
        BODY_REFUSED: the lint refused the PR's body: a push does not fix it (#681).
        OUTDATED: a failure older than what it read.
        PLAN_UNCHECKED: no plan check of the Plan as it is.
        PLAN_REFUSED: the newest plan check refused the Plan.
        DRAFT_CHECKS_PENDING: a draft's plan check waits for its head's run (#604).
        UNREVIEWED: no review grades the head.
        PLAN_EDITED: the Plan changed since the review pinned it.
        DRAFT_PLAN_EDITED: the Plan of a draft changed since the review pinned it.
        REJECTED: the review says changes needed.
        REJECTED_AGAIN: the PR was rejected twice.
        REJECTED_AFTER_RULING: rejected after a ruling's steps: paused for the owner.
        DRAFT_NEEDS_E2E: an approved draft that needs the e2e label.
        DRAFT_APPROVED: a draft that is approved.
        CHECKS_PENDING: approved and ready, a check is running.
        UNARMED: as ``CHECKS_PENDING``, and its auto-merge is off (pitboss#748).
        RECHECK_READY: approved and ready, and the newest run of a job at the head
            ended with no verdict on the PR as it is: ``check-ready`` started
            before the PR was ready or before another check passed, with none red
            now (pitboss#742), or a first attempt was cancelled or lost its runner.
        MERGEABLE: approved, ready, every check green.
        QUEUEABLE: mergeable, and the base requires a queue.
        QUEUED: the merge queue has the PR, or auto-merge is on and its base keeps one.
        HELD: a hold withholds the write.
        UNPRIORITIZED: the ticket carries no priority label.
        TICKET_LOW_PRIORITY: the ticket is labeled p3: filed, never worked.
        TICKET_NEEDS_PR: the ticket is open and no PR fixes it.
        TICKET_HAS_PR: the ticket is open and a PR fixes it.
        TICKET_REOPENED: the ticket is open again after a merged PR that fixes it.
        TICKET_BLOCKED: the ticket states a dependency on items that are open.
        TICKET_CONDITIONAL: the ticket states a dependency that names no item.
        TICKET_SPLIT: the ticket is a step that an open item lists.
        TICKET_PIECE: the ticket is a piece of an open item that does not list it.
        TICKET_PRESSED: a ticket to start now; its push and PR wait for the runners.
        BRANCH_STALE: a remote branch whose every PR is merged or closed.
        WORKTREE_STALE: a directory of the worktrees' directory that is no link, has
            no process in it, is named by no file given to --keep-env-file and holds
            the gitdir of no kept linked worktree (no kept worktree depends on it).
        SLOT_IDLE: a worker slot holds nothing live while work is ready (idle-slot).
        PRESSURE_QUEUE: jobs of merge queue runs wait for a runner.
        PRESSURE_BACKLOG: runs of other events wait and none is running.
        RUN_WAITING: a queued run that waits for a runner.
        RUN_NEVER_STARTED: a queued run GitHub never started (no job, its head ran).
        RECHECK_FINISHED: the newest run of a job of a head, not skipped, is done.
        RECHECK_RUNNING: the newest run of a job of a head is in a run not done.
        RECHECK_MISSING: no run of a job of a head; of a PR, approved and ready,
            no check running and a check its base requires has no run at the head.
        RECHECK_PASSED: the newest run of a job of a head passed, its run done.
        RECHECK_SKIPPED: the newest run of a job of a head is skipped, its run done.
        OVERDUE: a state that waits and has waited longer than its bound.
        UNPARSEABLE: an input the parser could not classify.
        UNREAD: an input ``gh`` refused to read: no parse failed (pitboss#690).
    """

    BLOCKED = enum.auto()
    DRAFT_UNREVIEWED = enum.auto()
    REVIEW_REFUSED = enum.auto()
    UNGATED = enum.auto()
    DRAFT_REVIEW_REFUSED = enum.auto()
    RULING_STEPS = enum.auto()
    RULING_OWNER = enum.auto()
    NO_SECTIONS = enum.auto()
    RELOCK = enum.auto()
    RELOCK_QUEUEABLE = enum.auto()
    RELOCK_UNGATED = enum.auto()
    RELOCK_RED = enum.auto()
    CONFLICT = enum.auto()
    BEHIND = enum.auto()
    CROSS_REPO = enum.auto()
    NO_SECRETS = enum.auto()
    CHECK_RED = enum.auto()
    BODY_REFUSED = enum.auto()
    OUTDATED = enum.auto()
    PLAN_UNCHECKED = enum.auto()
    PLAN_REFUSED = enum.auto()
    DRAFT_CHECKS_PENDING = enum.auto()
    UNREVIEWED = enum.auto()
    PLAN_EDITED = enum.auto()
    DRAFT_PLAN_EDITED = enum.auto()
    REJECTED = enum.auto()
    REJECTED_AGAIN = enum.auto()
    REJECTED_AFTER_RULING = enum.auto()
    DRAFT_NEEDS_E2E = enum.auto()
    DRAFT_APPROVED = enum.auto()
    CHECKS_PENDING = enum.auto()
    UNARMED = enum.auto()
    RECHECK_READY = enum.auto()
    MERGEABLE = enum.auto()
    QUEUEABLE = enum.auto()
    QUEUED = enum.auto()
    HELD = enum.auto()
    UNPRIORITIZED = enum.auto()
    TICKET_LOW_PRIORITY = enum.auto()
    TICKET_NEEDS_PR = enum.auto()
    TICKET_HAS_PR = enum.auto()
    TICKET_REOPENED = enum.auto()
    TICKET_BLOCKED = enum.auto()
    TICKET_CONDITIONAL = enum.auto()
    TICKET_SPLIT = enum.auto()
    TICKET_PIECE = enum.auto()
    TICKET_PRESSED = enum.auto()
    BRANCH_STALE = enum.auto()
    WORKTREE_STALE = enum.auto()
    SLOT_IDLE = enum.auto()
    PRESSURE_QUEUE = enum.auto()
    PRESSURE_BACKLOG = enum.auto()
    RUN_WAITING = enum.auto()
    RUN_NEVER_STARTED = enum.auto()
    RECHECK_FINISHED = enum.auto()
    RECHECK_RUNNING = enum.auto()
    RECHECK_MISSING = enum.auto()
    RECHECK_PASSED = enum.auto()
    RECHECK_SKIPPED = enum.auto()
    OVERDUE = enum.auto()
    UNPARSEABLE = enum.auto()
    UNREAD = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Wait:
    """A state that waits for an event pitboss can read, and for no longer than a bound.

    A wait that outlives ``until`` is read again as ``Tag.OVERDUE``, a state with an
    action (``overdue.py``), so no item sits.

    Attributes:
        on: the event.
        until: how long it may wait.
        name: what the rule is called in a line.
    """

    on: Awaited
    until: datetime.timedelta
    name: ClassVar[str] = "WAIT"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Owner:
    """A state only the owner can act on, with the owner's ruling that says so.

    Attributes:
        ruling: the link to the ruling.
        paused: whether it waits on the owner; a ruling already made does not.
        name: what the rule is called in a line.
    """

    ruling: str
    paused: bool = True
    name: ClassVar[str] = "OWNER"


Do = Action | Wait | Owner


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unparseable:
    """An input the parser could not classify: a state like any other.

    Attributes:
        number: the PR or ticket, 0 when unknown.
        source: the input.
        field: the field.
        value: what it held, cut short; the path, for a read ``gh`` refused.
        said: what ``gh`` said of a read it refused.
        tag: its tag: ``UNREAD`` for a read ``gh`` refused.
    """

    number: int
    source: Source
    field: str
    value: str
    said: str = ""
    tag: Literal[Tag.UNPARSEABLE, Tag.UNREAD] = Tag.UNPARSEABLE
