"""The lights of a head: the newest run of each check, and each commit status."""

import datetime
import enum
import re
from collections.abc import Mapping, Sequence

from . import states as s
from .bad import Fields
from .fields import moment, one_of, text_of, text_or_empty, whole
from .kinds import Form
from .reading import joined, object_of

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
GATES = {"adversarial-review": Form.ADVERSARIAL}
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
    """

    GREEN = enum.auto()
    RED = enum.auto()
    PENDING = enum.auto()
    OUTDATED = enum.auto()
    REFUSED = enum.auto()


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
        text_of(s.Source.CHECKS, check, "status"),  # noqa: SLD801
        PENDING | {"completed"},
    )
    if status != "completed":
        return Light.PENDING
    said = text_of(s.Source.CHECKS, check, "conclusion")  # noqa: SLD801
    one_of(s.Source.CHECKS, "conclusion", said, GREEN | RED)
    return Light.GREEN if said in GREEN else Light.RED


def newest(source: s.Source, found: Sequence[Fields], name: str) -> Sequence[Fields]:
    """Keep the newest row of each name, by its id.

    Args:
        source: the input.
        found: check runs or statuses.
        name: the field that names a check.

    Returns:
        One row for each name: the one with the highest id.
    """
    best: dict[str, Fields] = {}
    for row in found:
        each = text_of(source, row, name)
        if each not in best or whole(source, row, "id") > whole(
            source, best[each], "id"
        ):
            best[each] = row
    return list(best.values())


def newest_checks(checks: str) -> Sequence[Fields]:
    """Read the newest run of each check.

    Args:
        checks: the check runs.

    Returns:
        One run for each name.
    """
    return newest(s.Source.CHECKS, joined(s.Source.CHECKS, checks), "name")


def newest_statuses(statuses: str) -> Sequence[Fields]:
    """Read the newest commit status of each context.

    Args:
        statuses: the commit statuses.

    Returns:
        One status for each context.
    """
    return newest(s.Source.STATUSES, joined(s.Source.STATUSES, statuses), "context")


def status_light(row: Fields) -> Light:
    """Say what a commit status says.

    Args:
        row: a commit status.

    Returns:
        Its light.
    """
    said = one_of(
        s.Source.STATUSES,
        "state",
        text_of(s.Source.STATUSES, row, "state"),  # noqa: SLD801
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
        moment(s.Source.CHECKS, c, "completed_at")  # noqa: SLD801
        for c in runs
        if text_or_empty(s.Source.CHECKS, c, "completed_at")  # noqa: SLD801
    ]
    return max(done, default=None)


def status_state(row: Fields, last: datetime.datetime | None) -> Light:
    """Say what a commit status says, and whether a comment would change it.

    Args:
        row: a commit status.
        last: when the newest check run finished.

    Returns:
        Its light; ``OUTDATED`` when it is red, listens for a comment, and is older
        than ``last``.
    """
    light = status_light(row)
    name = text_of(s.Source.STATUSES, row, "context")  # noqa: SLD801
    if light is not Light.RED or name not in RERUN_BY_COMMENT:
        return light
    older = last is not None and moment(s.Source.STATUSES, row, "updated_at") < last
    if older:
        return Light.OUTDATED
    return Light.REFUSED if refusal_of(row) else light


def refusal_of(row: Fields) -> str:
    """Read what the lint said when it refused a review comment.

    The lint writes the first finding as the description, and a finding of the
    review begins ``review:``.

    Args:
        row: a red commit status.

    Returns:
        The description, empty when it is not about the review.
    """
    said = text_or_empty(s.Source.STATUSES, row, "description")  # noqa: SLD801
    return said if said.startswith(REVIEW_REFUSED) else ""


def refused_by(statuses: str) -> str:
    """Say why the lint refused the newest review comment.

    Args:
        statuses: the commit statuses of the head.

    Returns:
        What the lint said, empty when it did not refuse a review.
    """
    reasons = [  # noqa: SLD801
        refusal_of(x)
        for x in newest_statuses(statuses)
        if named_by(s.Source.STATUSES, x, "context") in RERUN_BY_COMMENT  # noqa: SLD801
        and status_light(x) is Light.RED
    ]
    return " ".join(reasons).strip()


def forms_of(statuses: str) -> Sequence[Form]:
    """Read the forms of review comment the repository reads.

    The queue's own form always; a gate adds its own, and it shows as a commit
    status of the head, which the gate sets on every pull request event.

    Args:
        statuses: the commit statuses of the head.

    Returns:
        The forms, the queue's first.
    """
    found = {
        GATES[name]
        for x in newest_statuses(statuses)
        if (name := named_by(s.Source.STATUSES, x, "context")) in GATES  # noqa: SLD801
    }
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
            named_by(s.Source.STATUSES, c, "context"),  # noqa: SLD801
            status_state(c, last),
        )  # noqa: SLD801
        for c in newest_statuses(statuses)
    ]


def lights_of(checks: str, statuses: str) -> Sequence[tuple[str, Light]]:
    """Read each check of a head: the newest run of each name, and each status.

    Args:
        checks: the check runs.
        statuses: the commit statuses.

    Returns:
        Each check's name and what it says.
    """
    runs = newest_checks(checks)
    return [
        *[
            (named_by(s.Source.CHECKS, c, "name"), check_light(c))  # noqa: SLD801
            for c in runs  # noqa: SLD801
        ],  # noqa: SLD801
        *read_statuses(statuses, finished(runs)),
    ]


def gates_of(statuses: str) -> str:
    """Say what the gate statuses of a head say.

    Args:
        statuses: the commit statuses.

    Returns:
        Each gate's context, state and description, empty when it has none.
    """
    src = s.Source.STATUSES
    return "; ".join(
        f"{named_by(src, c, 'context')} {text_of(src, c, 'state')}"
        f": {text_or_empty(src, c, 'description')}"
        for c in newest_statuses(statuses)
        if named_by(src, c, "context") in GATES  # noqa: SLD801
    )


def named_by(source: s.Source, row: Fields, field: str) -> str:
    """Read the name of a check run or a status.

    Args:
        source: the input.
        row: the row.
        field: ``name`` or ``context``.

    Returns:
        The name.
    """
    return text_of(source, row, field)


def e2e_succeeded(checks: str) -> bool:
    """Say whether an e2e group succeeded at the head, whenever it ran.

    Args:
        checks: the check runs of the head.

    Returns:
        Whether the newest run of some ``e2e (<group>)`` ended in success.
    """
    return any(
        named_by(s.Source.CHECKS, c, "name").startswith(E2E_PREFIX)  # noqa: SLD801
        and text_or_empty(s.Source.CHECKS, c, "conclusion") == "success"  # noqa: SLD801
        for c in newest_checks(checks)
    )


JOB = re.compile(r"/actions/runs/(\d+)/job/(\d+)")
EPOCH = datetime.datetime.min.replace(tzinfo=datetime.UTC)


def changed_at(answer: str) -> datetime.datetime:
    """Read when the newest commit of an answer was made.

    Args:
        answer: the commits of a branch, or one commit.

    Returns:
        The newest committer date.
    """
    dates = [
        moment(
            s.Source.COMMITS,
            object_of(
                s.Source.COMMITS,
                "committer",
                object_of(s.Source.COMMITS, "commit", c.get("commit")).get("committer"),
            ),
            "date",
        )
        for c in joined(s.Source.COMMITS, answer)
    ]
    return max(dates, default=EPOCH)


def moved_jobs(checks: str, inputs: Sequence[tuple[str, str]]) -> Sequence[s.Job]:
    """Name the failed jobs that started before an input they read changed.

    Args:
        checks: the check runs of the head.
        inputs: the name of a check and the newest commits of an input it reads.

    Returns:
        Each such job, with its number from the run's address; a run with no job
        address cannot be run again by itself and is not one.
    """
    moved: dict[str, datetime.datetime] = {}
    for name, answer in inputs:
        moved[name] = max(moved.get(name, EPOCH), changed_at(answer))
    out: list[s.Job] = []
    for row in newest_checks(checks):
        name = named_by(s.Source.CHECKS, row, "name")
        found = JOB.search(text_or_empty(s.Source.CHECKS, row, "details_url"))
        if (
            found
            and check_light(row) is Light.RED
            and moment(s.Source.CHECKS, row, "started_at") < moved.get(name, EPOCH)
        ):
            out.append(s.Job(name=name, id=int(found.group(2))))
    return out
