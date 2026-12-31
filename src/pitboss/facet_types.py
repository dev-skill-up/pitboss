"""The closed types of a PR's facets: every independent thing GitHub says of it."""

import dataclasses
import enum


class Life(enum.Enum):
    """Whether the PR is still open, read before anything else of it (pitboss#711).

    Attributes:
        OPEN: it is open.
        MERGED: it merged.
        CLOSED: it was closed unmerged.
    """

    OPEN = enum.auto()
    MERGED = enum.auto()
    CLOSED = enum.auto()


class Waiting(enum.Enum):
    """Whether the PR waits for an item that is still open.

    Attributes:
        FREE: it waits for nothing.
        BLOCKED: it waits for an item that is open.
    """

    FREE = enum.auto()
    BLOCKED = enum.auto()


class Wording(enum.Enum):
    """A wording in which a text states what it cannot be worked on until.

    Each was found on an open ticket of a repository of bats-lang (the census of
    pitboss#559); a text that states a dependency in none of them states none.

    Attributes:
        CANNOT_BE_WORKED_ON_UNTIL: "cannot be worked on until", in any person.
        UNTIL_CANNOT_BE_WORKED_ON: "Until X is done this ticket cannot be worked on".
        DEPENDS_ON: "Depends on", also as a heading.
        DEPENDENCY: "Dependency:".
        WORKED_AFTER: "Worked after".
        DO_AFTER: "Do, after".
        NOT_STARTED_WHILE: "Not started while".
        NOT_STARTED_BEFORE: "Not started before".
        NOT_STARTED_UNTIL: "Not started until".
        NOT_BEFORE: "Not before", also as a heading.
        WAITS_FOR: "Waits for".
        BLOCKED_BY: "Blocked by", also as a heading.
        BLOCKED_ON: "Blocked on", also as a heading.
        BLOCKED_UNTIL: "Blocked until".
        HELD_BY: "Held by", or "is held by".
        ONCE_MERGED: "once X has merged".
    """

    CANNOT_BE_WORKED_ON_UNTIL = enum.auto()
    UNTIL_CANNOT_BE_WORKED_ON = enum.auto()
    DEPENDS_ON = enum.auto()
    DEPENDENCY = enum.auto()
    WORKED_AFTER = enum.auto()
    DO_AFTER = enum.auto()
    NOT_STARTED_WHILE = enum.auto()
    NOT_STARTED_BEFORE = enum.auto()
    NOT_STARTED_UNTIL = enum.auto()
    NOT_BEFORE = enum.auto()
    WAITS_FOR = enum.auto()
    BLOCKED_BY = enum.auto()
    BLOCKED_ON = enum.auto()
    BLOCKED_UNTIL = enum.auto()
    HELD_BY = enum.auto()
    ONCE_MERGED = enum.auto()


class Ruling(enum.Enum):
    """What the newest trusted event says of a ruling.

    Attributes:
        NONE: no ruling is the newest event.
        STEPS_OPEN: a ruling gave steps and the PR is as it saw it.
        STEPS_DONE: a ruling gave steps and the head or the body moved.
        OWNER: a ruling escalates to the owner.
    """

    NONE = enum.auto()
    STEPS_OPEN = enum.auto()
    STEPS_DONE = enum.auto()
    OWNER = enum.auto()


class Sections(enum.Enum):
    """Whether the body has its Plan and Execution sections.

    Attributes:
        COMPLETE: it has Plan and Execution.
        MISSING: one is missing.
        RELOCK: it is the daily relock's, which has neither and is asked for none.
        PUBLISHED: it is the publish workflow's, which has neither and is asked for
            none: its checks alone stand between it and its merge (pitboss#663).
    """

    COMPLETE = enum.auto()
    MISSING = enum.auto()
    RELOCK = enum.auto()
    PUBLISHED = enum.auto()


class Tree(enum.Enum):
    """Whether the head merges cleanly into its base.

    Attributes:
        CLEAN: it merges cleanly.
        CONFLICT: it conflicts with its base.
    """

    CLEAN = enum.auto()
    CONFLICT = enum.auto()


class Base(enum.Enum):
    """Whether the branch is up to date where its rules require it.

    Attributes:
        CURRENT: up to date, or under a merge queue that takes it.
        BEHIND: behind a base its rules require it be up to date with.
        STALLED: behind a base whose merge queue does not take it: a required check
            failed at its head and the queue has no branch of it (pitboss#716).
    """

    CURRENT = enum.auto()
    BEHIND = enum.auto()
    STALLED = enum.auto()


class Failure(enum.Enum):
    """Why the head's checks are not all well, in the order they are met.

    Attributes:
        NONE: nothing is wrong.
        CROSS_REPO: a file of another repository fails a check.
        NO_SECRETS: a Dependabot PR's check failed for a secret its run is not given.
        FAILED: a check failed for good.
        BODY_REFUSED: the lint refused the PR's body.
        OUTDATED: a failure before a change it read.
        REFUSED: the lint refused the newest review comment.
    """

    NONE = enum.auto()
    CROSS_REPO = enum.auto()
    NO_SECRETS = enum.auto()
    FAILED = enum.auto()
    BODY_REFUSED = enum.auto()
    OUTDATED = enum.auto()
    REFUSED = enum.auto()


class PlanCheck(enum.Enum):
    """What the newest plan check of the current Plan says.

    Attributes:
        UNCHECKED: no check of this Plan.
        REFUSED: the newest check refused it.
        PASSED: the newest check passed it.
    """

    UNCHECKED = enum.auto()
    REFUSED = enum.auto()
    PASSED = enum.auto()


class Review(enum.Enum):
    """What the newest review of the head says.

    Attributes:
        NONE: no review of the head.
        PLAN_EDITED: the Plan is not the one it recorded.
        REJECTED: it asked for changes.
        REJECTED_AGAIN: a second review asked for changes.
        REJECTED_AFTER_RULING: it asked for changes after a ruling's steps were done.
        APPROVED: it approves.
        UNGRADED: it grades nothing that decides.
    """

    NONE = enum.auto()
    PLAN_EDITED = enum.auto()
    REJECTED = enum.auto()
    REJECTED_AGAIN = enum.auto()
    REJECTED_AFTER_RULING = enum.auto()
    APPROVED = enum.auto()
    UNGRADED = enum.auto()


class Draft(enum.Enum):
    """Whether the PR is a draft.

    Attributes:
        DRAFT: a draft.
        READY: ready for review.
    """

    DRAFT = enum.auto()
    READY = enum.auto()


class PlanWait(enum.Enum):
    """Whether the plan check of the PR waits for the run of its head.

    Attributes:
        NONE: it waits for nothing: not a draft, or no check of its head runs.
        RUN: a draft whose head has a check running (``plan_waits.py``).
    """

    NONE = enum.auto()
    RUN = enum.auto()


class E2E(enum.Enum):
    """Whether an e2e run is wanted and missing.

    Attributes:
        WANTED: an e2e run is wanted and missing.
        RUNNING: one is wanted and a dispatched run of the head is not done (#767).
        NOT_WANTED: none is wanted, or one succeeded.
    """

    WANTED = enum.auto()
    RUNNING = enum.auto()
    NOT_WANTED = enum.auto()


class Gate(enum.Enum):
    """Whether the repository's gate has approved the head.

    Attributes:
        OPEN: no gate, or it approved the head.
        MISSING: a gate has not approved the head.
    """

    OPEN = enum.auto()
    MISSING = enum.auto()


class Checks(enum.Enum):
    """Whether every check of the head is green.

    Attributes:
        PENDING: a check is not green, and one is running or none is required.
        GREEN: every check is green.
        RECHECK: the newest run of a job failed with no verdict on the PR as it is,
            in a workflow run that is done: ``check-ready`` started before the PR
            was ready (keyword: check-ready) or before another check passed, with
            none red now (pitboss#742), or a first attempt was cancelled or lost
            its runner (pitboss#595); GitHub runs it again only on a push or by
            hand.
        READY_RED: the newest run of ``check-ready`` failed in a done workflow run
            that started after the newest trusted comment in a form and after the
            newest other check passed, or with another check red: its failure
            stands.
        MISSING: no check is running and a check the base requires has no run
            or status at the head (pitboss#595).
    """

    PENDING = enum.auto()
    GREEN = enum.auto()
    RECHECK = enum.auto()
    READY_RED = enum.auto()
    MISSING = enum.auto()


class Arming(enum.Enum):
    """Whether auto-merge is on, and whether GitHub would turn it on (undraft-arms).

    Attributes:
        ARMED: it is on, or the merge queue has the PR.
        UNARMED: it is off and GitHub blocks the merge, so it can be turned on.
        REFUSED: it is off and GitHub refuses to turn it on: it could merge the PR
            now (a skipped required check counts as passed), or has not said.
    """

    ARMED = enum.auto()
    UNARMED = enum.auto()
    REFUSED = enum.auto()


class Hold(enum.Enum):
    """What withholds the writes of the PR, with the words that say so.

    Attributes:
        NONE: nothing holds it.
        LABEL: a hold label.
        HOLD: the caller says hold.
        PRESSURE: runner pressure.
    """

    NONE = ""
    LABEL = "hold label"
    HOLD = "hold"
    PRESSURE = "runner pressure"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Standing:
    """Where the PR stands in its repository.

    Attributes:
        waiting: whether it waits for open items.
        ruling: what the newest event says of a ruling.
        sections: whether its body has both sections.
        tree: whether it conflicts.
        base: whether it is behind.
        failure: why its checks are not well.
    """

    waiting: Waiting
    ruling: Ruling
    sections: Sections
    tree: Tree
    base: Base
    failure: Failure


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Grading:
    """What the reviews and plan checks say of the PR.

    Attributes:
        plan: what the newest plan check of the current Plan says.
        review: what the newest review of the head says.
        draft: whether it is a draft.
        wait: whether its plan check waits for the run of its head.
    """

    plan: PlanCheck
    review: Review
    draft: Draft
    wait: PlanWait


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Readiness:
    """What stands between an approved PR and its merge.

    Attributes:
        e2e: whether an e2e run is wanted, or going.
        gate: whether the gate approved the head.
        checks: whether every check is green.
        hold: what withholds its writes.
        arming: whether its auto-merge is on.
    """

    e2e: E2E
    gate: Gate
    checks: Checks
    hold: Hold
    arming: Arming


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Facets:
    """Every independent fact of a PR, each a closed type.

    Attributes:
        standing: where it stands in its repository.
        grading: what its reviews say.
        readiness: what stands between it and its merge.
    """

    standing: Standing
    grading: Grading
    readiness: Readiness
