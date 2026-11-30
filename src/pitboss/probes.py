"""What GitHub shows of each write kind: a number that is higher once it is there."""

import urllib.parse
from collections.abc import Callable, Mapping

from . import outcomes, readback, writes
from .kinds import Action as Verb
from .runner import Runner, get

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


ISSUE = reading("issues/{n}", readback.titled)


def issue_shown(run: Runner, repo: str, w: writes.Write) -> int:
    """Say whether GitHub shows the new ticket the write made, by its number.

    The list of issues lags a create (pitboss#570), so the issue is read by the
    number GitHub answered with. Before the write there is none, and a create that
    raised has none either: it is not shown, so it is not made again unseen.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        w: the write, numbered once GitHub answered.

    Returns:
        1 when the issue is shown with the written title, else 0.
    """
    return ISSUE(run, repo, w) if w.number else 0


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
    Verb.FILE_TICKET: issue_shown,
    Verb.DISPATCH: reading(
        "actions/workflows/check.yml/runs?event=workflow_dispatch&branch={branch}",
        readback.dispatched,
    ),
}
