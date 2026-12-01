"""A real PR's answers to ``check-ready``, with one thing changed (``real.py``).

The command is run by the tests, so this module does not import the CLI.
"""

import dataclasses
import json
from collections.abc import Mapping, Sequence

from pitboss import hub

from . import world
from .doubles import Answering, Table
from .real import PullAnswers, first_page

Runs = Sequence[tuple[str, str, str | None]]
# Checks of quire's CI by name: the ones its base requires, and check-ready.
GREEN_RUNS: Runs = (
    ("check", "completed", "success"),
    ("android / build-android", "completed", "success"),
    ("android / smoke-test", "completed", "success"),
    ("plan", "completed", "success"),
)
RED_RUNS: Runs = (
    ("check", "completed", "failure"),
    ("android / build-android", "completed", "failure"),
    ("plan", "completed", "success"),
)
RUNNING_RUNS: Runs = (
    ("check-ready", "in_progress", None),
    ("check", "queued", None),
    ("android / build-android", "in_progress", None),
)
OWN_RED_RUNS: Runs = (*GREEN_RUNS, ("check-ready", "completed", "failure"))


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    """One real PR, with what is changed of it.

    Attributes:
        pr: the PR's answers.
        pull: fields of the PR to replace.
        comments: the texts of comments to add after its own.
        association: the author association of the added comments.
        own: whether its own comments are kept.
        checks: its check runs: name, status, conclusion.
        queue: whether its base's rules keep the merge queue.
    """

    pr: PullAnswers
    pull: Mapping[str, object] = dataclasses.field(default_factory=dict)
    comments: Sequence[str] = ()
    association: str = "MEMBER"
    own: bool = True
    checks: Runs = GREEN_RUNS
    queue: bool = True


def plan_check(word: str, digest: str) -> str:
    """A plan check in the form ``thread.py`` reads (``PLAN_CHECK``, ``PLAN_DIGEST``).

    Args:
        word: ``ok`` or ``refused``.
        digest: the digest of the Plan it checked.

    Returns:
        The comment.
    """
    return f"Plan check\nPlan check: {word}\nPlan-digest: {digest}\n\ngrounds"


def answers(case: Case) -> hub.Runner:
    """A ``gh`` that answers as GitHub did for the PR, with the case's changes.

    Args:
        case: the PR and its changes.

    Returns:
        The runner.
    """
    pr = case.pr
    n = pr.number
    kept = list(first_page(pr, "comments")) if case.own else []
    added = [{"author_association": case.association, "body": b} for b in case.comments]
    rules = [
        x for x in first_page(pr, "rules") if case.queue or x["type"] != "merge_queue"
    ]
    pull = json.loads(pr.answers["pull"])[0]
    table = {
        f"pulls/{n}/files": pr.answers["files"],
        f"issues/{n}/comments": json.dumps([[*kept, *added]]),
        "check-runs": world.checks(*case.checks),
        "/status": pr.answers["status"],
        "rules/branches": json.dumps([rules]),
        **{f"issues/{k}": v for k, v in pr.tickets.items()},
        f"pulls/{n}": json.dumps([{**pull, **case.pull}]),
    }
    return Answering(inner=Table(answers=table))
