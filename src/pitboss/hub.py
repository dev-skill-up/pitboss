"""The edge: GitHub over ``gh api`` and git. The only I/O."""

import dataclasses
import functools
import subprocess
import urllib.parse
from collections.abc import Mapping, Sequence

from . import based, learn, outcomes, pulls, seen, trust, vouching, waiting, writes
from .runner import Runner as Runner, get as get
from . import handles
from .kinds import Action as Verb


def call_program(program: str, args: Sequence[str], directory: str = ".") -> str:
    """Run a program and return what it printed.

    Args:
        program: ``gh`` or ``git``.
        args: the arguments after the program.
        directory: where it runs, the process's own directory by default.

    Returns:
        Standard output.

    Raises:
        outcomes.Failure: the program exited non-zero; it carries what it said.
    """
    done = subprocess.run(
        [program, *args], check=False, capture_output=True, text=True, cwd=directory
    )
    if done.returncode:
        raise outcomes.Failure.of(
            status=done.returncode, message=done.stderr.strip(), printed=done.stdout
        )
    return done.stdout


def call_shell(command: str) -> str:
    """Run a command line and return what it printed, whatever its status.

    Args:
        command: the command line, run by ``sh -c``.

    Returns:
        Standard output and standard error together.
    """
    done = subprocess.run(
        ["sh", "-c", command],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return done.stdout


call_gh: Runner = functools.partial(call_program, "gh")
call_git: Runner = functools.partial(call_program, "git")
call_bats: Runner = functools.partial(call_program, "bats")


def program_in(program: str, directory: str) -> Runner:
    """Run a program in a directory, as ``bats build`` of the package there needs.

    Args:
        program: the program.
        directory: where it runs.

    Returns:
        The runner.
    """
    return functools.partial(call_program, program, directory=directory)


bats_in = functools.partial(program_in, "bats")


def at(run: Runner, root: str, name: str, tail: str) -> str:
    """Ask GitHub for ``root/name/tail``.

    Args:
        run: runs ``gh``.
        root: ``repos`` or ``orgs``.
        name: the repository or the organization.
        tail: what is asked of it.

    Returns:
        The answer.
    """
    return get(run, f"{root}/{name}/{tail}")


def items(
    run: Runner, refs: Sequence[handles.Ref]
) -> Sequence[tuple[handles.Ref, str]]:
    """Read each issue.

    Args:
        run: runs ``gh``.
        refs: the issues.

    Returns:
        Each issue's address and text.
    """
    return [(r, get(run, f"repos/{r.repo}/issues/{r.number}")) for r in refs]


def under(
    run: Runner, refs: Sequence[handles.Ref], tail: str
) -> Sequence[tuple[handles.Ref, str]]:
    """Read one path under each issue: its comments, or its timeline (pitboss#634).

    Args:
        run: runs ``gh``.
        refs: the issues.
        tail: the path under ``repos/<owner>/<name>/issues/<n>/``.

    Returns:
        Each issue's address and the answer of that path.
    """
    return [(r, get(run, f"repos/{r.repo}/issues/{r.number}/{tail}")) for r in refs]


def permission(run: Runner, repo: str, login: str) -> tuple[str, str]:
    """Read a commenter's permission on the repository (keyword: trust).

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        login: the commenter.

    Returns:
        The login and the answer.
    """
    quoted = urllib.parse.quote(login, safe="")
    return login, get(run, f"repos/{repo}/collaborators/{quoted}/permission")


def asked(run: Runner, repo: str, number: int) -> trust.Commented:
    """Read a PR's comments, and the access of each author not trusted by association.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the PR.

    Returns:
        The comments, with each such login and its answer (keyword: trust).
    """
    comments = get(run, f"repos/{repo}/issues/{number}/comments")
    found = [permission(run, repo, x) for x in vouching.unvouched(comments)]
    return trust.Commented(comments=comments, permissions=found)


def fetch(run: Runner, repo: str, number: int) -> seen.Texts:
    """Read one PR.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the PR.

    Returns:
        The text of each answer.
    """
    pull = get(run, f"repos/{repo}/pulls/{number}")
    commented = asked(run, repo, number)
    tickets = items(run, pulls.refs_of(pull, repo))
    checks, statuses, learned, notes = learn.checked(run, repo, pulls.head_of(pull))
    return seen.Texts(
        tickets=tickets,
        learned=learned,
        notes=notes,
        blockers=items(run, waiting.wanted(pull, commented, tickets, repo)),
        pull=pull,
        commented=commented,
        checks=checks,
        files=get(run, f"repos/{repo}/pulls/{number}/files"),
        statuses=statuses,
        base=based.read(run, repo, number, pull),
    )


Route = tuple[str, str, Sequence[str]]
# What ``gh`` says, with no HTTP status, of a 2xx answer whose body is empty: the
# write was made (pitboss#698). An HTTP error carries its status after the words.
EMPTY_BODY = "unexpected end of JSON input"
ROUTES: Mapping[Verb, Route] = {
    Verb.MERGE: ("PUT", "pulls/{n}/merge", ("merge_method=merge", "sha={head}")),
    Verb.ENQUEUE: ("PUT", "pulls/{n}/ccr/auto_merge", ("merge_method=merge",)),
    Verb.UPDATE_BRANCH: ("PUT", "pulls/{n}/update-branch", ()),
    Verb.UNDRAFT: ("POST", "pulls/{n}/ccr/ready_for_review", ()),
    Verb.REVIEW: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.GATE_RELOCK: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.REVIEW_PLAN: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.STEPS_DONE: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.RERUN: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.RERUN_JOB: ("POST", "actions/jobs/{job}/rerun", ()),
    Verb.BLOCK: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.BLOCK_TICKET: ("PATCH", "issues/{n}", ("body={body}",)),
    Verb.NOTE: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.CLOSE: ("PATCH", "issues/{n}", ("state=closed",)),
    Verb.DELETE_BRANCH: ("DELETE", "git/refs/heads/{branch}", ()),
    Verb.PLAN_CHECK: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.RULING: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.PR_CREATE: (
        "POST",
        "pulls",
        ("head={branch}", "base=main", "title={text}", "draft=true"),
    ),
    Verb.FILE_TICKET: (
        "POST",
        "issues",
        ("title={text}", "body={body}", "labels[]={label}"),
    ),
    Verb.DISPATCH: (
        "POST",
        "actions/workflows/check.yml/dispatches",
        ("ref={branch}",),
    ),
}


def answered(run: Runner, args: Sequence[str]) -> str:
    """Run one REST call; an answer with an empty body is an answer of nothing.

    Args:
        run: runs ``gh``.
        args: the arguments of ``gh``.

    Returns:
        What GitHub answered, an empty text when ``gh`` could only say it read no body.

    Raises:
        outcomes.Failure: ``gh`` failed for any other reason, an HTTP error included.
    """
    try:
        return run(args)
    except outcomes.Failure as failure:
        if failure.message != EMPTY_BODY:
            raise
        return ""


def send(run: Runner, repo: str, route: Route, w: writes.Write) -> str:
    """Write one REST call.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        route: the method, the path under the repository and the ``key=value`` fields.
        w: the write that fills the route.

    Returns:
        What GitHub answered, which names what a write made.
    """
    method, path, fields = route
    tail = path.format(n=w.number, job=w.job, branch=urllib.parse.quote(w.branch, "/"))
    base = ["api", "-X", method, f"repos/{repo}/{tail}"]
    filled = [
        f.format(text=w.text, branch=w.branch, body=w.body, label=w.label, head=w.head)
        for f in fields
    ]
    return answered(run, [*base, *[x for f in filled for x in ("-f", f)]])


def routed(w: writes.Write) -> Route:
    """Find the call of a write.

    Args:
        w: the write.

    Returns:
        The route; a write of an action with none is a bug, not a state.
    """
    return ROUTES[w.do]


def written(run: Runner, repo: str, w: writes.Write) -> None:
    """Make one write: the one way the package changes GitHub.

    Only its success or failure is its result: the answer is not read and nothing is
    read after it.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.
    """
    send(run, repo, routed(w), w)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Github:
    """The ``gh`` writes of one repository."""

    _repo: str
    _run: Runner = call_gh

    def write(self, w: writes.Write) -> None:
        """Write one action.

        Args:
            w: the write.
        """
        written(self._run, self._repo, w)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Dry:
    """The edge of a dry run: it is given each write, keeps it and writes none."""

    _repo: str
    _run: Runner = call_gh
    _held: list[writes.Write] = dataclasses.field(default_factory=list)

    @property
    def kept(self) -> Sequence[writes.Write]:
        """The writes it was given, in order.

        Returns:
            The writes.
        """
        return self._held

    def write(self, w: writes.Write) -> None:
        """Keep the write and make none.

        Args:
            w: the write.
        """
        self._held.append(w)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Git:
    """The write of ``push``: the PR's head and what follows it, never forced."""

    _run: Runner = call_git

    def checked_out(self, w: writes.Write) -> None:
        """Say that the checkout is the PR's branch and holds the PR's head.

        Args:
            w: the write.

        Raises:
            outcomes.Refusal: the checked-out branch is not the PR's, or the PR's head
                is not in its history.
        """
        branch = self._run(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
        if branch != w.branch:
            raise outcomes.Refusal(
                f"checked out {branch!r}, the PR's branch is {w.branch!r}"
            )
        try:
            base = self._run(["merge-base", w.head, "HEAD"]).strip()
        except outcomes.Failure:
            base = ""
        if base != w.head:
            raise outcomes.Refusal(f"the PR's head {w.head!r} is not in this checkout")

    def write(self, w: writes.Write) -> None:
        """Push the head to the branch.

        Args:
            w: the write.
        """
        self.checked_out(w)
        self._run(["push", "origin", f"HEAD:{w.branch}"])
