"""What a workflow file says about the inputs a run reads (keyword: workflow-inputs).

A run reads what its steps check out. A checkout of another repository, or of a
branch, reads what that branch holds when the run starts, so the run is stale once
the branch has moved. A reusable workflow the file calls is read the same way.

A failed job's steps are matched by name with a job of the file, and the file says
which of them may read the PR's tree (keyword: before-tree).
"""

import dataclasses
import itertools
import re
from collections.abc import Sequence, Set

from .workflow_rows import ITEM, Row, rows_of

STEP = re.compile(
    r"^(\s*)- (?:name|uses|id|if|run|with|env|shell|working-directory):", re.M
)
USES = re.compile(r"^\s*(?:- )?uses:\s*(\S+)", re.M)
REPOSITORY = re.compile(r"^\s*(?:- )?repository:\s*(\S+)", re.M)
REF = re.compile(r"^\s*(?:- )?ref:\s*(\S+)", re.M)
CALLED = re.compile(
    r"(?:([\w.-]+/[\w.-]+)/|\./)(\.github/workflows/[^@\s]+)(?:@(\S+))?"
)
COMMIT = re.compile(r"[0-9a-f]{40}")
CHECKOUT = "actions/checkout@"
# What a step uses, and a repository, when its file says it (keyword: before-tree).
ACTION = re.compile(r"(\w[\w.-]*/[\w.-]+)(?:/[\w./-]+)?@[\w./-]+")
IMAGE = "docker://"
NAMED = re.compile(r"\w[\w.-]*/[\w.-]+")
# The keys of a step that say nothing of what it reads (keyword: before-tree).
APART = {"name", "id", "if", "uses", "with", "env", "shell", "working-directory"} | {
    "continue-on-error",
    "timeout-minutes",
}
EXPRESSION = re.compile(r"\$\{\{.*?\}\}", re.DOTALL)
# The steps of a job that no line of its file writes: those before its first step,
# those after its last (keyword: before-tree).
SETUP = "Set up job"
BEFORE = re.compile(
    r"Set up job|Initialize containers|Pull \S+"
    r"|Build (?P<built>[\w.-]+/[\w.-]+)(?:/[\w./-]+)?@[\w./-]+"
)
AFTER = ("Stop containers", "Complete job")
HOOK = "Pre "
DONE = "Post "
SKIPPED = "skipped"


def plain(value: str) -> str:
    """Take the quotes off a value.

    Args:
        value: what follows the key.

    Returns:
        The value.
    """
    return value.strip("'\"")


def steps_of(text: str) -> Sequence[str]:
    """Cut a workflow file into its steps.

    Args:
        text: the file.

    Returns:
        The text of each step, from its dash to the next step.
    """
    bounds = [*[m.start() for m in STEP.finditer(text)], len(text)]
    return [text[a:b] for a, b in itertools.pairwise(bounds)]


def floating(text: str, own: str) -> Sequence[tuple[str, str]]:
    """List what a workflow checks out that is a branch, not a commit.

    A value written as an expression is supplied by the caller, who pins it, so it
    is not a branch here.

    Args:
        text: the file.
        own: ``owner/name`` of the repository the file runs in.

    Returns:
        The repository and the ref of each; ``HEAD`` for the default branch.
    """
    found: list[tuple[str, str]] = []
    for step in steps_of(text):
        used = USES.search(step)
        if used is None or not plain(used.group(1)).startswith(CHECKOUT):
            continue
        repo = REPOSITORY.search(step)
        ref = REF.search(step)
        named = plain(repo.group(1)) if repo else own
        wanted = plain(ref.group(1)) if ref else "HEAD" if repo else ""
        if wanted and "${{" not in named + wanted and not COMMIT.fullmatch(wanted):
            found.append((named, wanted))
    return found


def called(text: str, own: str, ref: str) -> Sequence[tuple[str, str, str]]:
    """List the reusable workflows a file calls.

    Args:
        text: the file.
        own: ``owner/name`` of the repository the file is in.
        ref: the commit the file was read at.

    Returns:
        The repository, the path and the ref of each.
    """
    used = [row.value or "" for row in rows_of(text) if row.key == "uses"]
    found = [m for m in map(CALLED.fullmatch, used) if m]
    return [(m.group(1) or own, m.group(2), m.group(3) or ref) for m in found]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Step:
    """A step of a job, as its file writes it (keyword: before-tree).

    Attributes:
        shown: the name GitHub shows for it, its expressions as written; empty when
            the file does not say it.
        reads: whether it may read the PR's tree.
    """

    shown: str
    reads: bool


def inner(rows: Sequence[Row]) -> Sequence[tuple[Row, Sequence[Row]]]:
    """Cut the rows a key or an item holds into those it holds directly.

    Args:
        rows: the rows.

    Returns:
        Each that starts where the first does, with the rows under it: those deeper,
        and for a key the items at its own column.
    """
    top = rows[0] if rows else Row(at=0, key="")
    items = top.key == ITEM
    heads = [
        at
        for at, row in enumerate(rows)
        if row.at <= top.at and (row.key == ITEM) <= items
    ]
    cut = [rows[a:b] for a, b in itertools.pairwise([*heads, len(rows)])]
    return [(held[0], held[1:]) for held in cut]


def under(rows: Sequence[Row], key: str) -> Sequence[Row]:
    """Take the rows under a key of a mapping.

    Args:
        rows: the mapping's.
        key: the key.

    Returns:
        Its rows, none without it.
    """
    return next((held for row, held in inner(rows) if row.key == key), [])


def value_of(rows: Sequence[Row], key: str, absent: str) -> str | None:
    """Take the value of a key of a mapping.

    Args:
        rows: the mapping's.
        key: the key.
        absent: what it is without it.

    Returns:
        Its text, on its line or under it; none for one that is not read.
    """
    held = [
        [row.value for row in [at, *rest[:1]] if row is at or not row.key]
        for at, rest in inner(rows)
        if at.key == key
    ]
    return held[0][-1] if held else absent


def read_step(rows: Sequence[Row], own: str) -> Step:
    """Read one step.

    Args:
        rows: its rows, under its item.
        own: ``owner/name`` of the PR.

    Returns:
        The name GitHub shows for it and whether it may read the PR's tree: unless
        each key of it is one that says nothing of that and what it uses says it
        does not (``elsewhere``), it may.
    """
    used = value_of(rows, "uses", "") or ""
    script = (used or value_of(rows, "run", "") or "").lstrip()
    named = value_of(rows, "name", "")
    first = f"Run {script.partition(chr(10))[0]}" if script else ""
    repo = value_of(under(rows, "with"), "repository", own) or ""
    keys = {row.key for row, _ in inner(rows)}
    return Step(
        shown="" if named is None else named or first,
        reads=not keys <= APART or not elsewhere(used, repo, own),
    )


def elsewhere(used: str, repo: str, own: str) -> bool:
    """Say whether a step's own words say that it does not read the PR's tree.

    Args:
        used: what the step uses, empty for none.
        repo: the repository it checks out, the PR's when it names none.
        own: ``owner/name`` of the PR.

    Returns:
        Whether it is an image, or an action of a repository that is not the PR's
        and, when it is a checkout, of another one; an expression, an alias or
        any other words name none.
    """
    action = ACTION.fullmatch(used)
    other = action is not None and action[1].lower() != own.lower()
    checkout = action is not None and action[1].lower() == "actions/checkout"
    apart = NAMED.fullmatch(repo) is not None and repo.lower() != own.lower()
    return used.startswith(IMAGE) or (other and (apart or not checkout))


def jobs_of(text: str, own: str) -> Sequence[Sequence[Step]]:
    """Read the steps of each job of a workflow file.

    Args:
        text: the file.
        own: ``owner/name`` of the PR.

    Returns:
        The steps of each job whose file lists some, in order.
    """
    jobs = [under(held, "steps") for _, held in inner(under(rows_of(text), "jobs"))]
    return [[read_step(held, own) for _, held in inner(rows)] for rows in jobs if rows]


def shows(step: Step, name: str) -> bool:
    """Say whether a name GitHub shows can be a step's.

    Args:
        step: the step, as its file writes it.
        name: the name.

    Returns:
        Whether it is the step's, its expressions any text and an image with its
        ``docker://`` or not; a step whose name the file does not say has any.
    """
    parts = EXPRESSION.split(step.shown)
    said = ".*".join(re.escape(part) for part in parts) if step.shown else ".*"
    plainly = step.shown.replace(IMAGE, "", 1)
    return name == plainly or re.fullmatch(said, name, re.DOTALL) is not None


def untouched(files: Sequence[str], own: str, ran: Sequence[tuple[str, str]]) -> bool:
    """Say whether a job failed before any step that may read the PR's tree ran.

    ``Set up job`` runs before every step of the file, so its failure needs no job of
    the files. For any other failed step the job's steps are matched, name for name,
    with a job of the files.

    Args:
        files: the run's workflow file at the head and the files it calls.
        own: ``owner/name`` of the PR.
        ran: the job's steps as GitHub answers them, each name and conclusion.

    Returns:
        Whether its first failed step is ``Set up job``, or one such that no step
        that ran up to it, itself included, may read the tree (``read_by``), in
        every match with a job; with no job matching, or no step failed, no.
    """
    last = next((at for at, (_, said) in enumerate(ran) if said == "failure"), -1)
    began = {at for at in range(last + 1) if ran[at][1] != SKIPPED}
    names = [name for name, _ in ran]
    jobs = [job for text in files for job in jobs_of(text, own)] if began else []
    reads = [found for job in jobs for found in read_by(job, names, own)]
    first = ran[: last + 1] == [(SETUP, "failure")]
    return first or bool(reads) and not any(found & began for found in reads)


def read_by(job: Sequence[Step], names: Sequence[str], own: str) -> Sequence[Set[int]]:
    """Match a job of a file with the steps GitHub lists, and say which may read.

    The job's steps are listed in a row. GitHub's own are before them (it sets the job
    up, starts its containers, pulls and builds the images its steps use, and runs
    their ``Pre`` hooks) and after them (their ``Post`` hooks, and the end).

    Args:
        job: the job's steps.
        names: every step GitHub lists, by name.
        own: ``owner/name`` of the PR.

    Returns:
        For each place the job's steps can be, the places of the steps that may read
        the PR's tree: the job's own, the hooks of those, and an image built from
        the PR's repository.
    """
    found: list[Set[int]] = []
    for start, _ in enumerate(names[: len(names) - len(job) + 1]):
        end = start + len(job)
        ahead = [read_before(name, job, own) for name in names[:start]]
        placed = all(map(shows, job, names[start:end]))
        if placed and None not in ahead and all(ends(x, job) for x in names[end:]):
            reads = [*ahead, *[step.reads for step in job]]
            found.append({at for at, read in enumerate(reads) if read})
    return found


def read_before(name: str, job: Sequence[Step], own: str) -> bool | None:
    """Say whether a step GitHub runs before a job's own may read the PR's tree.

    Args:
        name: the step's name.
        job: the job's steps.
        own: ``owner/name`` of the PR.

    Returns:
        Whether it may, as an image built from the PR's repository or the hook of a
        step that may; none when it is no such step.
    """
    known = BEFORE.fullmatch(name)
    hooked = [step.reads for step in job if shows(step, name.removeprefix(HOOK))]
    if known:
        return (known["built"] or "").lower() == own.lower()
    return any(hooked) if hooked and name.startswith(HOOK) else None


def ends(name: str, job: Sequence[Step]) -> bool:
    """Say whether a step is one GitHub runs after a job's own.

    Args:
        name: the step's name.
        job: the job's steps.

    Returns:
        Whether it ends the job, or is the hook of one of its steps.
    """
    hook = name.startswith(DONE)
    return (
        name in AFTER
        or hook
        and any(shows(step, name.removeprefix(DONE)) for step in job)
    )
