"""The edge: GitHub over ``gh api`` and git. The only I/O."""

import dataclasses
import functools
import subprocess
import urllib.parse
from collections.abc import Callable, Mapping, Sequence

from . import learn, outcomes, probes, pulls, readback, seen, waiting, writes
from .runner import Runner as Runner, get as get
from . import handles
from .kinds import Action as Verb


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
        The text of each answer.
    """
    pull = get(run, f"repos/{repo}/pulls/{number}")
    head = pulls.head_of(pull)
    comments = get(run, f"repos/{repo}/issues/{number}/comments")
    tickets = items(run, pulls.refs_of(pull, repo))
    checks, statuses, learned, notes = learn.checked(run, repo, head)
    return seen.Texts(
        tickets=tickets,
        learned=learned,
        notes=notes,
        blockers=items(run, waiting.wanted(pull, comments, tickets, repo)),
        pull=pull,
        comments=comments,
        checks=checks,
        files=get(run, f"repos/{repo}/pulls/{number}/files"),
        statuses=statuses,
        rules=on_base(run, f"repos/{repo}", pulls.base_of(pull)),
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
        f.format(text=w.text, branch=w.branch, body=w.body, label=w.label)
        for f in fields
    ]
    return run([*base, *[x for f in filled for x in ("-f", f)]])


def defined(w: writes.Write) -> tuple[Route, probes.Probe]:
    """Find the call and the read-back of a write.

    Args:
        w: the write.

    Returns:
        The route and the probe.

    Raises:
        outcomes.Refusal: no route or no read-back is defined for the action.
    """
    probe = probes.PROBES.get(w.do)
    route = ROUTES.get(w.do)
    if probe is None or route is None:
        raise outcomes.Refusal(f"no read-back is defined for {w.do.name}")
    return route, probe


def shown(
    read: Callable[[writes.Write], int], w: writes.Write, answer: str, before: int
) -> int:
    """Read back a write that returned, numbering a new item by GitHub's answer.

    Args:
        read: the read-back of the write.
        w: the write.
        answer: what GitHub answered to it.
        before: what the read-back showed before the write.

    Returns:
        The item it made, 0 for a write that makes none.

    Raises:
        outcomes.Unlanded: GitHub does not show the write.
    """
    created = 0 if w.number else readback.number(answer, "number")
    made = dataclasses.replace(w, number=w.number or created)
    if read(made) <= before:
        raise outcomes.Unlanded(f"{w.do.name} returned and GitHub does not show it")
    return created


def landed(run: Runner, repo: str, w: writes.Write) -> int:
    """Make one write and read GitHub back: the one way the package changes GitHub.

    The command's exit is never the proof. A command that raised, with the write shown,
    is not made again; a command that returned, with the write not shown, is lost.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write.

    Returns:
        The item it made, read from GitHub's answer to the write; 0 for a write that
        makes none.

    Raises:
        outcomes.Failure: the command failed and GitHub does not show the write; a
            command that returned and is not shown is ``outcomes.Unlanded``.
    """
    route, probe = defined(w)
    before = probe(run, repo, w)
    try:
        answer = send(run, repo, route, w)
    except outcomes.Failure:
        if probe(run, repo, w) > before:
            return 0
        raise
    return shown(functools.partial(probe, run, repo), w, answer, before)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Github:
    """The ``gh`` writes of one repository."""

    _repo: str
    _run: Runner = call_gh

    def write(self, w: writes.Write) -> int:
        """Write one action, read back.

        Args:
            w: the write.

        Returns:
            The PR or ticket it made or changed.
        """
        return landed(self._run, self._repo, w)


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

    def write(self, w: writes.Write) -> int:
        """Keep the write and make none.

        Args:
            w: the write.

        Returns:
            0: nothing was made.
        """
        self._held.append(w)
        return 0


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

    def write(self, w: writes.Write) -> int:
        """Push the head to the branch, and read the remote.

        A push that raised while the remote shows the head is done; a push that
        returned while the remote does not show it is lost.

        Args:
            w: the write.

        Returns:
            0: a push makes no PR or ticket.

        Raises:
            outcomes.Failure: the push failed and the remote does not show the head.
            outcomes.Unlanded: the push returned and the remote does not show it.
        """
        self.checked_out(w)
        pushed = self._run(["rev-parse", "HEAD"]).strip()
        shown = (w.branch, pushed)
        try:
            self._run(["push", "origin", f"HEAD:{w.branch}"])
        except outcomes.Failure:
            if not self.remote_is(*shown):
                raise
            return 0
        if not self.remote_is(*shown):
            raise outcomes.Unlanded(f"the remote's {w.branch!r} is not at {pushed}")
        return 0

    def remote_is(self, branch: str, sha: str) -> bool:
        """Read the remote and say whether it shows the branch at the commit.

        Args:
            branch: the branch.
            sha: the commit.

        Returns:
            Whether it does; a remote that cannot be read shows nothing.
        """
        try:
            listing = self._run(["ls-remote", "origin", f"refs/heads/{branch}"])
        except outcomes.Failure:
            return False
        return readback.remote_sha(listing) == sha
