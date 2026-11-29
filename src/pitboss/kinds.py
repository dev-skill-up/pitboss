"""The enumerations the states and the actions name."""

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
    """

    LIST = enum.auto()
    PULL = enum.auto()
    COMMENTS = enum.auto()
    CHECKS = enum.auto()
    FILES = enum.auto()
    ISSUE = enum.auto()
    RUNS = enum.auto()
    STATUSES = enum.auto()


class Action(enum.Enum):
    """What an action does.

    Attributes:
        MERGE: merge a PR.
        UNDRAFT: mark a PR ready.
        UPDATE_BRANCH: merge the base into the branch.
        DISPATCH: start the e2e checks.
        PUSH: push the checked-out head to the PR's branch.
        REVIEW: post a review of the Plan and the Execution.
        REVIEW_PLAN: post a review of the Plan of a draft.
        PLAN_CHECK: post a plan check.
        RULING: post a ruling.
        PR_CREATE: open a draft PR for a ticket.
        FILE_TICKET: file a ticket.
        RERUN: comment, which starts the checks that listen for comments.
        BLOCK: state what a PR cannot be worked on until.
        REPORT: print the brief of the state.
    """

    MERGE = enum.auto()
    UNDRAFT = enum.auto()
    UPDATE_BRANCH = enum.auto()
    DISPATCH = enum.auto()
    PUSH = enum.auto()
    REVIEW = enum.auto()
    REVIEW_PLAN = enum.auto()
    PLAN_CHECK = enum.auto()
    RULING = enum.auto()
    PR_CREATE = enum.auto()
    FILE_TICKET = enum.auto()
    RERUN = enum.auto()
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
