"""The lights of a head: the newest run of each check, and each commit status.

A check the rules of the base require that has no run and no status at the head
is a light of its own, ``MISSING`` (pitboss#595): no run is coming for it, so it is
neither running nor green.
"""

import datetime
import enum
from collections.abc import Mapping, Sequence, Set

from . import kinds
from .bad import Fields
from .fields import (
    CHECK_TEXT,
    STATUS_TEXT,
    moment,
    newest_of,
    one_of,
    text_or_empty,
    unrun_of,
)
from .facet_types import Checks
from .kinds import Form
from .reading import joined

CHECKS = kinds.Source.CHECKS
STATUSES = kinds.Source.STATUSES
STATUS_LIGHTS = {
    "success": "GREEN",
    "pending": "PENDING",
    "failure": "RED",
    "error": "RED",
}
GREEN = {"success", "neutral", "skipped"}
PENDING = {"queued", "in_progress", "waiting", "pending", "requested"}
E2E_PREFIX = "e2e ("
RERUN_BY_COMMENT = {"guidelines-lint"}
REVIEW_REFUSED = "review:"
BODY_REFUSED = "PR body:"
GATES = {"adversarial-review": Form.ADVERSARIAL}
# The reasons a gate's pending status gives for a review it cannot read (pwa's
# review-gate.yml, ``why_not``): only a new comment ends them (pitboss#686).
GATE_MALFORMED = frozenset(
    {
        "The newest review has a code fence; use inline code",
        "The newest review has HTML; use plain text",
        "The newest review has a link or footnote definition",
        "The newest review has invisible characters",
        "The newest review has non-ASCII letters or marks",
        "The newest review's first line is not exactly ## Adversarial review",
        "The newest review has no single exact Verdict line",
        "Approved, but not with one line Reviewed: <head SHA>",
        "The newest review was edited: a new verdict needs a new comment",
        "The newest review is a formal review: only a comment can approve",
    }
)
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
        OUTDATED: failed before the newest finished check, and a comment reruns it.
        REFUSED: the lint refused the newest review comment.
        BODY_REFUSED: the lint refused the PR's body, which a push does not fix.
        MISSING: the base requires the check and the head has no run or status of it.
        UNRUN: the base requires the check and its newest run ran no job.
    """

    GREEN = enum.auto()
    RED = enum.auto()
    PENDING = enum.auto()
    OUTDATED = enum.auto()
    REFUSED = enum.auto()
    BODY_REFUSED = enum.auto()
    MISSING = enum.auto()
    UNRUN = enum.auto()


def check_light(check: Mapping[str, object]) -> Light:
    """Say what a check run says.

    Args:
        check: a check run.

    Returns:
        Its light.
    """
    status = one_of(
        kinds.Source.CHECKS,
        "status",
        CHECK_TEXT(check, "status"),
        PENDING | {"completed"},
    )
    if status != "completed":
        return Light.PENDING
    said = CHECK_TEXT(check, "conclusion")
    one_of(kinds.Source.CHECKS, "conclusion", said, GREEN | RED)
    return Light.GREEN if said in GREEN else Light.RED


def newest_checks(checks: str) -> Sequence[Fields]:
    """Read the newest run of each check, of the newest workflow run holding it.

    Args:
        checks: the check runs.

    Returns:
        One run for each name.
    """
    return newest_of(CHECKS, joined(CHECKS, checks))


def newest_statuses(statuses: str) -> Sequence[Fields]:
    """Read the newest commit status of each context.

    Args:
        statuses: the commit statuses.

    Returns:
        One status for each context.
    """
    return newest_of(STATUSES, joined(STATUSES, statuses))


def status_light(row: Fields) -> Light:
    """Say what a commit status says.

    Args:
        row: a commit status.

    Returns:
        Its light.
    """
    said = one_of(
        kinds.Source.STATUSES,
        "state",
        STATUS_TEXT(row, "state"),
        set(STATUS_LIGHTS),
    )
    return Light[STATUS_LIGHTS[said]]


def finished(runs: Sequence[Fields]) -> datetime.datetime | None:
    """Say when the newest check run finished.

    Args:
        runs: the newest run of each check.

    Returns:
        The latest completion time, none when no run has finished.
    """
    done = [
        moment(kinds.Source.CHECKS, c, "completed_at")
        for c in runs
        if text_or_empty(CHECKS, c, "completed_at")
    ]
    return max(done, default=None)


def status_state(row: Fields, last: datetime.datetime | None) -> Light:
    """Say what a commit status says, and whether a comment would change it.

    Args:
        row: a commit status.
        last: when the newest check run finished.

    Returns:
        Its light; ``OUTDATED`` when it is red, listens for a comment, and is older
        than ``last``; ``BODY_REFUSED`` when it is red and its description, whatever
        its context, is about the PR's body (pitboss#773); ``REFUSED`` when a gate is
        pending for want of a readable review.
    """
    light = status_light(row)
    name = STATUS_TEXT(row, "context")
    said = text_or_empty(STATUSES, row, "description")
    if light is Light.PENDING and name in GATES and said in GATE_MALFORMED:
        return Light.REFUSED
    if light is not Light.RED:
        return light
    reruns = name in RERUN_BY_COMMENT
    if reruns and last and moment(STATUSES, row, "updated_at") < last:
        return Light.OUTDATED
    if body_refusal_of(row):
        return Light.BODY_REFUSED
    return Light.REFUSED if reruns and refusal_of(row) else light


def refusal_of(row: Fields) -> str:
    """Read what the lint said when it refused a review comment.

    The lint writes the first finding as the description, and a finding of the
    review begins ``review:``.

    Args:
        row: a red commit status.

    Returns:
        The description, empty when it is not about the review.
    """
    said = text_or_empty(STATUSES, row, "description")
    return said if said.startswith(REVIEW_REFUSED) else ""


def body_refusal_of(row: Fields) -> str:
    """Read what the lint said when it refused the PR's body.

    A finding of the body begins ``PR body:``; editing the body runs the lint again.

    Args:
        row: a red commit status.

    Returns:
        The description, empty when it is not about the body.
    """
    said = text_or_empty(STATUSES, row, "description")
    return said if said.startswith(BODY_REFUSED) else ""


def refused_by(statuses: str) -> str:
    """Say why the lint refused the newest review comment.

    Args:
        statuses: the commit statuses of the head.

    Returns:
        What the lint said, empty when it did not refuse a review.
    """
    reasons = [
        refusal_of(x)
        for x in newest_statuses(statuses)
        if STATUS_TEXT(x, "context") in RERUN_BY_COMMENT
        and status_light(x) is Light.RED
    ]
    return " ".join(reasons).strip()


def forms_of(statuses: str, required: Set[str]) -> Sequence[Form]:
    """Read the forms of review comment the repository reads.

    The queue's own form always; a gate adds its own, and it shows as a commit
    status of the head or as a check the rules of the branch require. A gate
    that failed to start has no status, and the rules still name it.

    Args:
        statuses: the commit statuses of the head.
        required: the contexts the rules of the branch require.

    Returns:
        The forms, the queue's first.
    """
    named = {STATUS_TEXT(x, "context") for x in newest_statuses(statuses)} | required
    found = {form for name, form in GATES.items() if name in named}
    return [Form.INDEPENDENT, *sorted(found, key=lambda f: f.value)]


def read_statuses(
    statuses: str, last: datetime.datetime | None
) -> Sequence[tuple[str, Light]]:
    """Read each commit status of a head.

    Args:
        statuses: the commit statuses.
        last: when the newest check run finished.

    Returns:
        Each status's context and what it says.
    """
    return [
        (
            STATUS_TEXT(c, "context"),
            status_state(c, last),
        )
        for c in newest_statuses(statuses)
    ]


def lights_of(
    checks: str, statuses: str, required: Set[str] = frozenset()
) -> Sequence[tuple[str, Light]]:
    """Read each check of a head: its newest runs, statuses and missing checks.

    A check the base requires with no run and no status is ``MISSING``, and one whose
    newest run ran no job is ``UNRUN`` (keyword: unrun).

    Args:
        checks: the check runs.
        statuses: the commit statuses.
        required: the checks the base requires, none by default.

    Returns:
        Each check's name and what it says.
    """
    runs = newest_checks(checks)
    unrun = dict.fromkeys(required & unrun_of(runs), Light.UNRUN)
    ran = {CHECK_TEXT(c, "name"): check_light(c) for c in runs}
    lit = [
        *{**ran, **unrun}.items(),
        *read_statuses(statuses, finished(runs)),
    ]
    there = {name for name, _ in lit}
    missing = sorted(required - there)
    return [*lit, *[(name, Light.MISSING) for name in missing]]


def gates_of(statuses: str) -> str:
    """Say what the gate statuses of a head say.

    Args:
        statuses: the commit statuses.

    Returns:
        Each gate's context, state and description, empty when it has none.
    """
    return "; ".join(
        f"{STATUS_TEXT(c, 'context')} {STATUS_TEXT(c, 'state')}"
        f": {text_or_empty(STATUSES, c, 'description')}"
        for c in newest_statuses(statuses)
        if STATUS_TEXT(c, "context") in GATES
    )


def e2e_succeeded(checks: str) -> bool:
    """Say whether an e2e group succeeded at the head, whenever it ran.

    Args:
        checks: the check runs of the head.

    Returns:
        Whether the newest run of some ``e2e (<group>)`` ended in success.
    """
    return any(
        CHECK_TEXT(c, "name").startswith(E2E_PREFIX)
        and text_or_empty(CHECKS, c, "conclusion") == "success"
        for c in newest_checks(checks)
    )


def checks_of(lights: Sequence[Light]) -> Checks:
    """Read whether the checks of a head are green, running or missing.

    Args:
        lights: what each check says.

    Returns:
        ``GREEN`` when every check is; ``MISSING`` when a required one has no run
        and none is running; else ``PENDING`` (a head with no check at all too).
    """
    rows = [
        (bool(lights) and all(x is Light.GREEN for x in lights), Checks.GREEN),
        (Light.MISSING in lights and Light.PENDING not in lights, Checks.MISSING),
    ]
    return next((x for on, x in rows if on), Checks.PENDING)


def red_runs(checks: str) -> Sequence[Fields]:
    """Read the newest run of each check that failed.

    Args:
        checks: the check runs.

    Returns:
        The runs.
    """
    return [c for c in newest_checks(checks) if check_light(c) is Light.RED]


def named(lights: Sequence[tuple[str, Light]], said: Light) -> Sequence[str]:
    """Name the checks that say one light.

    Args:
        lights: each check, its name and what it says.
        said: the light.

    Returns:
        Their names, in order.
    """
    return [n for n, x in lights if x is said]
