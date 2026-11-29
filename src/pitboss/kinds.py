"""The enumerations the states and the actions name, and the unread input."""

import dataclasses
import enum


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
        STATUSES: the commit statuses of a head.
        RULES: the rules that apply to a branch.
        WORKFLOW: a workflow file.
        COMMITS: a commit of a branch.
        TREE: the files of a branch.
        ANNOTATIONS: what a check run says of the lines that failed.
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
        REPORT: print the brief of the state.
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
