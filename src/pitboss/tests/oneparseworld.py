"""The cases of ``test_one_parse``: one PR for each state (keyword: one-parse).

Each is read with the gates ``act`` reads, from the answers of its runners.
"""

import dataclasses
import json
from collections.abc import Callable, Mapping

from pitboss import handles, runner
from pitboss.seen import Texts

from . import doubles, noted, world
from .doubles import Table

REPO = "o/r"
Changed = Callable[[Texts], Texts]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    """The answers of one PR and of its repository's runners.

    Attributes:
        over: what ``shapes.pull_of`` takes of the PR, a review's fields included.
        changed: what is changed of the texts it builds.
        runs: the answers for the runners, by part of the path.
    """

    over: Mapping[str, object] = dataclasses.field(default_factory=dict)
    changed: Changed = lambda texts: texts
    runs: Mapping[str, str] = dataclasses.field(default_factory=dict)


def gh_of(case: Case) -> runner.Runner:
    """A ``gh`` that answers the runners of a case's repository.

    Args:
        case: the case.

    Returns:
        The runner.
    """
    return Table(answers=case.runs)


def own_run(started: str) -> str:
    """The check runs of a head: one green, and a failed ``check-ready``.

    Args:
        started: when the run of ``check-ready`` started.

    Returns:
        The slurped answer.
    """
    green = ("ci", "completed", "success")
    runs = json.loads(world.checks(green, ("check-ready", "completed", "failure")))
    runs[0]["check_runs"][1]["started_at"] = started
    return json.dumps(runs)


def finished(at: str) -> str:
    """One green check run of the head, finished after the statuses were written.

    Args:
        at: when it finished.

    Returns:
        The slurped answer.
    """
    runs = json.loads(world.checks(("ci", "completed", "success")))
    runs[0]["check_runs"][0]["completed_at"] = at
    return json.dumps(runs)


def blocked(texts: Texts) -> Texts:
    """Make a PR wait for an open ticket.

    Args:
        texts: its texts.

    Returns:
        The same, its body's ticket open.
    """
    open_ticket = json.dumps([{"number": 1, "state": "open", "body": "x"}])
    return dataclasses.replace(texts, blockers=[(BLOCKER, open_ticket)])


def unread(texts: Texts) -> Texts:
    """Make a PR wait for a ticket ``gh`` refused to read.

    Args:
        texts: its texts.

    Returns:
        The same, the read refused.
    """
    path = "repos/o/r/issues/12"
    said = runner.get(lambda args: doubles.fail(1, REFUSED), path)
    return dataclasses.replace(texts, blockers=[(BLOCKER, said)])


def unsecreted(texts: Texts) -> Texts:
    """Give a failed check of a Dependabot PR a line naming a secret it lacks.

    Args:
        texts: its texts.

    Returns:
        The same, the failed run's note saying so.
    """
    lines = ("Process completed.", "No KEYSTORE_BASE64 secret, and it is needed")
    said = json.dumps([[{"message": line} for line in lines]])
    note = handles.Note(
        check="canonical-files", text=said, job=noted.FIRST, log=noted.FAILED_LOG
    )
    return noted.noted_as(texts, [note])


REFUSED = "gh: GitHub access to this repository is not enabled. (HTTP 403)"
LATE = "2026-11-29T22:00:00Z"  # after the comments the tests write
BLOCKER = handles.Ref(repo="o/r", number=12)
WAITING = "Opus note\n\nThis cannot be worked on until #12."
CHANGES = {"execution": "changes needed"}
STEPS = f"Opus ruling at head {world.HEAD}.\nRuling: do these steps"
DONE = f"Ruling steps done at head {world.HEAD}."
RELOCK = {
    "head": {
        "sha": world.HEAD,
        "ref": "relock/2026-12-18",
        "repo": {"full_name": REPO},
    },
    "body": "The daily relock\n",
    "thread": [],
}
RED = [("ci", "completed", "failure")]
RUNNING = [("ci", "in_progress", None)]
DRAFT = {"draft": True}
MERGED = {"state": "closed", "merged": True}
CLOSED = {"state": "closed", "merged": False}
E2E = {"draft": True, "changed": ["e2e/a.spec"]}
EDITED = world.review(digest="ab12")  # a review of another Plan
UNREVIEWED = {"thread": [world.PLAN_OK]}
# Checks running at a PR last changed a day before ``NOW``: past their 3h bound.
LONG_RUNNING = {"run": RUNNING, "updated_at": world.WRITTEN}
