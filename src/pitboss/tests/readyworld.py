"""A real PR's answers to ``check-ready``, with one thing changed (``real.py``).

The command is run by the tests, so this module does not import the CLI.
"""

import dataclasses
import json
from collections.abc import Mapping, Sequence

from pitboss import digests, hub, parse
from pitboss.seen import Texts
from .views import View

from . import world
from .doubles import Answering, Table
from .real import PullAnswers, first_page, pull_field, read_answers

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


# When the comments a case adds were written: after the real PRs' own.
ADDED = "2026-12-01T12:00:00Z"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    """One real PR, with what is changed of it.

    Attributes:
        pr: the PR's answers.
        pull: fields of the PR to replace.
        comments: the texts of comments to add after its own.
        association: the author association of the added comments.
        author: the login of the added comments.
        associated: the association its own comments are read with, as they are
            when empty (keyword: trust).
        permissions: each login's permission answer, as ``hub.fetch`` asks it.
        own: whether its own comments are kept.
        checks: its check runs: name, status, conclusion.
        queue: whether its base's rules keep the merge queue.
    """

    pr: PullAnswers
    pull: Mapping[str, object] = dataclasses.field(default_factory=dict)
    comments: Sequence[str] = ()
    association: str = "MEMBER"
    author: str = "someone"
    associated: str = ""
    permissions: Mapping[str, str] = dataclasses.field(default_factory=dict)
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


def thread_of(case: Case) -> str:
    """The comments of a case: its PR's own, read with its association, then its own.

    Args:
        case: the PR and its changes.

    Returns:
        The slurped answer.
    """
    own = first_page(case.pr, "comments") if case.own else []
    kept = [
        {**c, "author_association": case.associated or c["author_association"]}
        for c in own
    ]
    added = [
        {
            "author_association": case.association,
            "user": {"login": case.author},
            "body": b,
            "updated_at": ADDED,
        }
        for b in case.comments
    ]
    return json.dumps([[*kept, *added]])


Status = tuple[str, str] | tuple[str, str, str]


def with_statuses(pr: PullAnswers, *added: Status) -> PullAnswers:
    """A real PR whose head has more commit statuses, as a gate sets its own.

    Args:
        pr: the PR.
        *added: each status to add: its context, its state and, when it has one,
            its description (keyword: gate).

    Returns:
        The PR, its statuses answer with them after its own.
    """
    answer = pr.answers["status"]
    page, *rest = json.loads(answer)
    newest = max((x["id"] for x in page["statuses"]), default=0)
    rows = [
        {
            "id": newest + number,
            "context": context,
            "state": state,
            "description": " ".join(said),
            "updated_at": page["statuses"][-1]["updated_at"],
        }
        for number, (context, state, *said) in enumerate(added, 1)
    ]
    status = json.dumps([{**page, "statuses": [*page["statuses"], *rows]}, *rest])
    return dataclasses.replace(pr, answers={**pr.answers, "status": status})


def answers(case: Case) -> hub.Runner:
    """A ``gh`` that answers as GitHub did for the PR, with the case's changes.

    Args:
        case: the PR and its changes.

    Returns:
        The runner.
    """
    return Answering(inner=Table(answers=table_of(case)))


def read_as(case: Case, sight: View) -> str:
    """Read a case into the state ``act`` prints, or the one check-ready's exit reads.

    Args:
        case: the PR and its changes.
        sight: what of it is looked at.

    Returns:
        The name of the tag of its state.
    """
    texts = hub.fetch(answers(case), case.pr.repo, case.pr.number)
    return viewed(texts, case.pr.repo, case.pr.number, sight).tag.name


def table_of(case: Case) -> Mapping[str, str]:
    """The answers GitHub gave for the PR, with the case's changes.

    Args:
        case: the PR and its changes.

    Returns:
        Each answer, by the part of the path it answers.
    """
    pr = case.pr
    n = pr.number
    rules = [
        x for x in first_page(pr, "rules") if case.queue or x["type"] != "merge_queue"
    ]
    pull = json.loads(pr.answers["pull"])[0]
    return {
        f"pulls/{n}/files": pr.answers["files"],
        f"issues/{n}/comments": thread_of(case),
        "check-runs": world.checks(*case.checks),
        "/status": pr.answers["status"],
        "rules/branches": json.dumps([rules]),
        **{f"issues/{k}": v for k, v in pr.tickets.items()},
        **{f"collaborators/{k}/permission": v for k, v in case.permissions.items()},
        # A recorded PR that has since ended is read as it was while open.
        f"pulls/{n}": json.dumps([{**pull, "state": "open", **case.pull}]),
    }


# quire#1157 as GitHub answered it on 2026-12-01 (``real.py``), plan-checked.
QUIRE_PULL = read_answers("bats-lang/quire", 1157)
QUIRE_1157 = ("bats-lang/quire", "1157")
PLAN = digests.plan_digests(str(pull_field(QUIRE_PULL, "body")))[0]
CHECKED = Case(pr=QUIRE_PULL, comments=(plan_check("ok", PLAN),))
OPEN = dataclasses.replace(CHECKED, pull={"draft": False})


def viewed(texts: Texts, repo: str, number: int, view: View) -> parse.Found:
    """Read a PR once, and give the state ``view`` names.

    Args:
        texts: what was fetched of it.
        repo: ``owner/name``.
        number: the PR.
        view: the state looked at.

    Returns:
        The state.
    """
    return parse.read(texts, repo, number)[view.value]
