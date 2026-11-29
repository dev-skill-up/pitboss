"""The edge: GitHub over ``gh api`` and git. The only I/O. It reads text and writes; the
parser reads the text."""

import dataclasses
import subprocess
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol

from . import actions, parse
from .states import Action as A


class Runner(Protocol):
    """Runs a program."""

    def __call__(self, args: Sequence[str]) -> str:
        """Run with arguments.

        Args:
            args: the arguments after the program.

        Returns:
            Standard output.
        """


def call_program(program: str, args: Sequence[str]) -> str:
    """Run a program and return what it printed.

    Args:
        program: ``gh`` or ``git``.
        args: the arguments after the program.

    Returns:
        Standard output.
    """
    done = subprocess.run([program, *args], check=True, capture_output=True, text=True)
    return done.stdout


def call_gh(args: Sequence[str]) -> str:
    """Run ``gh``.

    Args:
        args: the arguments after ``gh``.

    Returns:
        Standard output.
    """
    return call_program("gh", args)


def call_git(args: Sequence[str]) -> str:
    """Run ``git``.

    Args:
        args: the arguments after ``git``.

    Returns:
        Standard output.
    """
    return call_program("git", args)


def get(run: Runner, path: str) -> str:
    """Read one REST path, every page, as text.

    Args:
        run: runs ``gh``.
        path: the path under the API root.

    Returns:
        What ``gh`` printed.
    """
    return run(["api", "--paginate", "--slurp", path])


def fetch(run: Runner, repo: str, number: int) -> parse.Texts:
    """Read one PR.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the PR.

    Returns:
        The text of each answer; the checks are of the PR's head.
    """
    root = f"repos/{repo}"
    pull = get(run, f"{root}/pulls/{number}")
    head = parse.head_of(pull)
    return parse.Texts(
        tickets=[
            (r, get(run, f"repos/{r.repo}/issues/{r.number}"))
            for r in parse.refs_of(pull, repo)
        ],
        pull=pull,
        comments=get(run, f"{root}/issues/{number}/comments"),
        checks=get(run, f"{root}/commits/{head}/check-runs") if head else "[]",
        files=get(run, f"{root}/pulls/{number}/files"),
    )


Route = tuple[str, str, Sequence[str]]
ROUTES: Mapping[A, Route] = {
    A.MERGE: ("PUT", "pulls/{n}/merge", ("merge_method=merge",)),
    A.UPDATE_BRANCH: ("PUT", "pulls/{n}/update-branch", ()),
    A.REVIEW: ("POST", "issues/{n}/comments", ("body={text}",)),
    A.PLAN_CHECK: ("POST", "issues/{n}/comments", ("body={text}",)),
    A.RULING: ("POST", "issues/{n}/comments", ("body={text}",)),
    A.PR_CREATE: (
        "POST",
        "pulls",
        ("head={branch}", "base=main", "title={text}", "draft=true"),
    ),
    A.FILE_TICKET: ("POST", "issues", ("title={text}",)),
    A.DISPATCH: (
        "POST",
        "actions/workflows/check.yml/dispatches",
        ("ref={branch}",),
    ),
}
READY = (
    "mutation($id:ID!){markPullRequestReadyForReview"
    "(input:{pullRequestId:$id}){clientMutationId}}"
)


def send(run: Runner, repo: str, route: Route, w: actions.Write) -> None:
    """Write one REST call.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        route: the method, the path under the repository and the ``key=value`` fields.
        w: the write that fills the route.
    """
    method, path, fields = route
    base = ["api", "-X", method, f"repos/{repo}/{path.format(n=w.number)}"]
    filled = [f.format(text=w.text, branch=w.branch) for f in fields]
    run([*base, *[x for f in filled for x in ("-f", f)]])


def routed(run: Runner, repo: str, w: actions.Write) -> None:
    """Write an action that is one REST call.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.

    """
    send(run, repo, ROUTES[w.do], w)


def undraft(run: Runner, repo: str, w: actions.Write) -> None:
    """Mark a PR ready.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.

    """
    run(["api", "graphql", "-f", f"id={w.node}", "-f", f"query={READY}"])


WRITERS: Mapping[A, Callable[[Runner, str, actions.Write], None]] = {
    **{do: routed for do in ROUTES},
    A.UNDRAFT: undraft,
}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Github:
    """The ``gh`` writes of one repository."""

    _repo: str
    _run: Runner = call_gh

    def write(self, w: actions.Write) -> None:
        """Write one action.

        Args:
            w: the write.
        """
        WRITERS[w.do](self._run, self._repo, w)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Git:
    """The write of ``push``: the checked-out head to the PR's branch, never forced."""

    _run: Runner = call_git

    def write(self, w: actions.Write) -> None:
        """Push the head to the branch.

        Args:
            w: the write.
        """
        self._run(["push", "origin", f"HEAD:{w.branch}"])
