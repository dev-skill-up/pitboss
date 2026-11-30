"""The edge: GitHub over ``gh api`` and git. The only I/O."""

import dataclasses
import subprocess
import urllib.parse
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol

from . import learn, outcomes, pulls, readback, seen, waiting, writes
from . import handles
from .kinds import Action as Verb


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

    Raises:
        outcomes.Failure: the program exited non-zero; it carries what it said.
    """
    done = subprocess.run([program, *args], check=False, capture_output=True, text=True)
    if done.returncode:
        raise outcomes.Failure.of(status=done.returncode, message=done.stderr.strip())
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
        What ``gh`` printed, or what it said when it failed: the parser reads either,
        and text that is no answer is an ``Unparseable`` that quotes it.
    """
    try:
        return run(["api", "--paginate", "--slurp", path])
    except outcomes.Failure as failure:
        return failure.message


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


def on_head(run: Runner, root: str, head: str, what: str) -> str:
    """Read what GitHub says of a head commit.

    Args:
        run: runs ``gh``.
        root: ``repos/owner/name``.
        head: the sha, empty when the PR could not be read.
        what: ``check-runs`` or ``status``.

    Returns:
        The answer, an empty list without a head.
    """
    return get(run, f"{root}/commits/{head}/{what}") if head else "[]"


def on_base(run: Runner, root: str, base: str) -> str:
    """Read the rules of a base branch.

    Args:
        run: runs ``gh``.
        root: ``repos/owner/name``.
        base: the branch, empty when the PR could not be read.

    Returns:
        The answer, an empty list without a branch.
    """
    return get(run, f"{root}/rules/branches/{base}") if base else "[]"


def fetch(run: Runner, repo: str, number: int) -> seen.Texts:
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
    head = pulls.head_of(pull)
    comments = get(run, f"{root}/issues/{number}/comments")
    tickets = items(run, pulls.refs_of(pull, repo))
    checks = on_head(run, root, head, "check-runs")
    return seen.Texts(
        tickets=tickets,
        learned=learn.inputs(lambda p: get(run, p), repo, head, checks),
        blockers=items(run, waiting.wanted(pull, comments, tickets, repo)),
        pull=pull,
        comments=comments,
        checks=checks,
        files=get(run, f"{root}/pulls/{number}/files"),
        statuses=on_head(run, root, head, "status"),
        rules=on_base(run, root, pulls.base_of(pull)),
    )


Route = tuple[str, str, Sequence[str]]
ROUTES: Mapping[Verb, Route] = {
    Verb.MERGE: ("PUT", "pulls/{n}/merge", ("merge_method=merge",)),
    Verb.UPDATE_BRANCH: ("PUT", "pulls/{n}/update-branch", ()),
    Verb.UNDRAFT: ("POST", "pulls/{n}/ccr/ready_for_review", ()),
    Verb.REVIEW: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.REVIEW_PLAN: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.STEPS_DONE: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.RERUN: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.RERUN_JOB: ("POST", "actions/jobs/{job}/rerun", ()),
    Verb.BLOCK: ("POST", "issues/{n}/comments", ("body={text}",)),
    Verb.BLOCK_TICKET: ("PATCH", "issues/{n}", ("body={body}",)),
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


def send(run: Runner, repo: str, route: Route, w: writes.Write) -> None:
    """Write one REST call.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        route: the method, the path under the repository and the ``key=value`` fields.
        w: the write that fills the route.
    """
    method, path, fields = route
    tail = path.format(n=w.number, job=w.job, branch=urllib.parse.quote(w.branch, "/"))
    base = ["api", "-X", method, f"repos/{repo}/{tail}"]
    filled = [
        f.format(text=w.text, branch=w.branch, body=w.body, label=w.label)
        for f in fields
    ]
    run([*base, *[x for f in filled for x in ("-f", f)]])


Probe = Callable[[Runner, str, writes.Write], int]
Reader = readback.Reader


def reading(path: str, reader: Reader) -> Probe:
    """Make the probe that reads one path and reads the answer.

    Args:
        path: the path under the repository, with ``{n}``, ``{branch}``, ``{label}``
            and ``{owner}`` filled from the write.
        reader: what the answer shows of the write.

    Returns:
        The probe.
    """

    def probe(run: Runner, repo: str, w: writes.Write) -> int:
        tail = path.format(
            n=w.number,
            branch=urllib.parse.quote(w.branch),
            label=urllib.parse.quote(w.label),
            owner=repo.split("/")[0],
        )
        return reader(get(run, f"repos/{repo}/{tail}"), w)

    return probe


def updated_shown(run: Runner, repo: str, w: writes.Write) -> int:
    """Say whether GitHub shows the PR's head holding all of its base.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.

    Returns:
        1 when it does, else 0.
    """
    sha, base = readback.ends(get(run, f"repos/{repo}/pulls/{w.number}"))
    tail = f"compare/{base}...{sha}"
    return readback.caught_up(get(run, f"repos/{repo}/{tail}")) if sha else 0


def job_shown(run: Runner, repo: str, w: writes.Write) -> int:
    """Read the attempt of the run the job belongs to.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.

    Returns:
        The attempt, which a rerun raises.
    """
    job = get(run, f"repos/{repo}/actions/jobs/{w.job}")
    attempt = get(run, f"repos/{repo}/actions/runs/{readback.number(job, 'run_id')}")
    return readback.number(attempt, "run_attempt")


def branch_gone(run: Runner, repo: str, w: writes.Write) -> int:
    """Say whether GitHub shows no such branch.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.

    Returns:
        1 when GitHub answers 404 for it, else 0.
    """
    path = f"repos/{repo}/git/ref/heads/{urllib.parse.quote(w.branch, '/')}"
    try:
        run(["api", path])
    except outcomes.Failure as failure:
        return int("404" in failure.message)
    return 0


COMMENTED = (
    Verb.REVIEW,
    Verb.REVIEW_PLAN,
    Verb.STEPS_DONE,
    Verb.RERUN,
    Verb.BLOCK,
    Verb.PLAN_CHECK,
    Verb.RULING,
)
# What each write kind reads back: a number that is higher once GitHub shows the write.
PROBES: Mapping[Verb, Probe] = {
    **{do: reading("issues/{n}/comments", readback.commented) for do in COMMENTED},
    Verb.MERGE: reading("pulls/{n}", readback.merged),
    Verb.UNDRAFT: reading("pulls/{n}", readback.ready),
    Verb.UPDATE_BRANCH: updated_shown,
    Verb.RERUN_JOB: job_shown,
    Verb.BLOCK_TICKET: reading("issues/{n}", readback.described),
    Verb.DELETE_BRANCH: branch_gone,
    Verb.PR_CREATE: reading("pulls?state=open&head={owner}:{branch}", readback.listed),
    Verb.FILE_TICKET: reading("issues?state=all&labels={label}", readback.titled),
    Verb.DISPATCH: reading(
        "actions/workflows/check.yml/runs?event=workflow_dispatch&branch={branch}",
        readback.dispatched,
    ),
}


def landed(run: Runner, repo: str, w: writes.Write, route: Route, probe: Probe) -> None:
    """Make one write and read GitHub back: the one way the package changes GitHub.

    The command's exit is never the proof. A command that raised, with the write shown,
    is not made again; a command that returned, with the write not shown, is lost.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.
        route: the call that makes it.
        probe: what GitHub shows of it.

    Raises:
        outcomes.Failure: the command failed and GitHub does not show the write.
        outcomes.Unlanded: the command returned and GitHub does not show the write.
    """
    before = probe(run, repo, w)
    try:
        send(run, repo, route, w)
    except outcomes.Failure:
        if probe(run, repo, w) > before:
            return
        raise
    if probe(run, repo, w) <= before:
        raise outcomes.Unlanded(f"{w.do.name} returned and GitHub does not show it")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Github:
    """The ``gh`` writes of one repository."""

    _repo: str
    _run: Runner = call_gh

    def write(self, w: writes.Write) -> None:
        """Write one action, read back.

        Args:
            w: the write.

        Raises:
            outcomes.Refusal: no read-back is defined for the action, so nothing
                was written.
        """
        probe = PROBES.get(w.do)
        route = ROUTES.get(w.do)
        if probe is None or route is None:
            raise outcomes.Refusal(f"no read-back is defined for {w.do.name}")
        landed(self._run, self._repo, w, route, probe)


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

    def write(self, w: writes.Write) -> None:
        """Push the head to the branch, when the checkout is the PR's.

        Args:
            w: the write.

        Raises:
            outcomes.Refusal: the checked-out branch is not the PR's, or the PR's head
                is not in its history.
            outcomes.Unlanded: the push returned and the remote does not show it.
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
        pushed = self._run(["rev-parse", "HEAD"]).strip()
        raised: outcomes.Failure | None = None
        try:
            self._run(["push", "origin", f"HEAD:{w.branch}"])
        except outcomes.Failure as failure:
            raised = failure
        if self.remote(w.branch) == pushed:
            return
        if raised:
            raise raised
        raise outcomes.Unlanded(f"the remote's {w.branch!r} is not at {pushed}")

    def remote(self, branch: str) -> str:
        """Read where the remote says the branch is.

        Args:
            branch: the branch.

        Returns:
            The sha, empty when the remote shows none or cannot be read.
        """
        try:
            listing = self._run(["ls-remote", "origin", f"refs/heads/{branch}"])
        except outcomes.Failure:
            return ""
        return readback.remote_sha(listing)
