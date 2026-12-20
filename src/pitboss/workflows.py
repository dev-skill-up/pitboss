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
from collections.abc import Mapping, Sequence

STEP = re.compile(
    r"^(\s*)- (?:name|uses|id|if|run|with|env|shell|working-directory):", re.M
)
USES = re.compile(r"^\s*(?:- )?uses:\s*(\S+)", re.M)
REPOSITORY = re.compile(r"^\s*(?:- )?repository:\s*(\S+)", re.M)
REF = re.compile(r"^\s*(?:- )?ref:\s*(\S+)", re.M)
CALLED = re.compile(
    r"^\s*uses:\s*(?:([\w.-]+/[\w.-]+)/|\./)(\.github/workflows/[^@\s]+)(?:@(\S+))?",
    re.M,
)
COMMIT = re.compile(r"[0-9a-f]{40}")
CHECKOUT = "actions/checkout@"
# The jobs a run's steps came from (keyword: before-tree).
STEPS_KEY = re.compile(r"^\s*steps:\s*(?:#.*)?$")
KEY = re.compile(r"([\w-]+):(?:\s+(.*))?$")
COMMENT = re.compile(r"\s+#.*$")
BLOCK = {"|", "|-", "|+", ">", ">-", ">+"}
# The steps of a job that no line of its file writes (keyword: before-tree).
FRAME = ("Set up job", "Complete job")
AROUND = ("Pre ", "Post ")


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
    return [
        (m.group(1) or own, m.group(2), m.group(3) or ref)
        for m in CALLED.finditer(text)
    ]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Step:
    """A step of a job, as its file writes it (keyword: before-tree).

    Attributes:
        shown: the name GitHub shows for it, empty when the file cannot say it.
        reads: whether it may read the PR's tree.
    """

    shown: str
    reads: bool


def indent_of(line: str) -> int:
    """Count the spaces a line starts with.

    Args:
        line: the line.

    Returns:
        The count.
    """
    return len(line) - len(line.lstrip(" "))


def quiet(line: str) -> bool:
    """Say whether a line is blank or a comment.

    Args:
        line: the line.

    Returns:
        Whether it holds no key.
    """
    return line.strip() == "" or line.strip().startswith("#")


def keys_of(rows: Sequence[str], indent: int) -> Mapping[str, Sequence[str]]:
    """Read the keys of a mapping whose keys start at one indentation.

    Args:
        rows: its lines.
        indent: where its keys start.

    Returns:
        Each key's value on its own line, then the lines under it.
    """
    found: dict[str, list[str]] = {}
    under: list[str] = []
    for line in rows:
        key = KEY.match(line[indent:]) if indent_of(line) == indent else None
        if key:
            under = found.setdefault(key.group(1), [key.group(2) or ""])
        else:
            under.append(line)
    return found


def value_of(said: Sequence[str]) -> str:
    """Read a key's value: its own line, or the first line of a block under it.

    Args:
        said: the value on the key's line, then the lines under it.

    Returns:
        The value, without quotes or a comment.
    """
    inline = COMMENT.sub("", said[0]).strip()
    rest = [line.strip() for line in said[1:] if line.strip()]
    first = rest[0] if inline in BLOCK and rest else inline
    return plain(first)


def read_step(rows: Sequence[str], own: str) -> Step:
    """Read one step.

    Args:
        rows: its lines, the dash first.
        own: ``owner/name`` of the PR.

    Returns:
        The name GitHub shows for it and whether it may read the PR's tree.
    """
    indent = indent_of(rows[0]) + 2
    keys = keys_of([" " * indent + rows[0][indent:], *rows[1:]], indent)
    said = {k: value_of(v) for k, v in keys.items()}
    named = said.get("name", "")
    used = said.get("uses", "")
    shown = named or " ".join(["Run", used or said.get("run", "")])
    inner = [line for line in keys.get("with", [""])[1:] if not quiet(line)]
    given = keys_of(inner, indent_of(inner[0])) if inner else {}
    repo = value_of(given.get("repository", [own]))
    return Step(
        shown="" if "${{" in shown or shown == "Run " else shown,
        reads=reads_tree(used, repo, own) or "run" in said,
    )


def reads_tree(used: str, repo: str, own: str) -> bool:
    """Say whether an action may read the PR's tree.

    A local action, an action of the PR's own repository and a checkout of it (or
    of a repository an expression names) do.

    Args:
        used: what the step uses, empty for none.
        repo: the repository it checks out, the PR's when it names none.
        own: ``owner/name`` of the PR.

    Returns:
        Whether it may.
    """
    owner = "/".join(used.split("@")[0].split("/")[:2]).lower()
    checkout = owner == "actions/checkout" and (
        "${{" in repo or repo.lower() == own.lower()
    )
    return used.startswith("./") or owner == own.lower() or checkout


def jobs_of(text: str, own: str) -> Sequence[Sequence[Step]]:
    """Read the steps of each job of a workflow file.

    Args:
        text: the file.
        own: ``owner/name`` of the PR.

    Returns:
        The steps of each job that has steps, in order.
    """
    rows = text.splitlines()
    keys = [at for at, row in enumerate(rows) if STEPS_KEY.match(row)]
    return [steps_in(rows[at:], own) for at in keys]


def under(rows: Sequence[str], top: int) -> Sequence[str]:
    """Take the lines of a list under a key.

    Args:
        rows: the lines after the key.
        top: the key's indentation, where a list's dashes may also start.

    Returns:
        The lines up to the next one at or left of the key.
    """

    def inside(row: str) -> bool:
        """Say whether a line is still under the key.

        Args:
            row: the line.

        Returns:
            Whether it is blank, a comment, right of the key or a dash at it.
        """
        return quiet(row) or indent_of(row) > top or dashed(row, top)

    return list(itertools.takewhile(inside, rows))


def dashed(row: str, indent: int) -> bool:
    """Say whether a line starts an item of a list at an indentation.

    Args:
        row: the line.
        indent: where the dash is.

    Returns:
        Whether it is.
    """
    return indent_of(row) == indent and row[indent:].startswith("- ")


def steps_in(rows: Sequence[str], own: str) -> Sequence[Step]:
    """Read the list of steps under a ``steps:`` key.

    Args:
        rows: the key's line, then the lines after it.
        own: ``owner/name`` of the PR.

    Returns:
        Its steps.
    """
    block = under(rows[1:], indent_of(rows[0]))
    dash = min((indent_of(row) for row in block if not quiet(row)), default=0)
    starts = [at for at, row in enumerate(block) if dashed(row, dash)]
    bounds = [*starts, len(block)]
    return [read_step(block[a:b], own) for a, b in itertools.pairwise(bounds)]


def untouched(files: Sequence[str], own: str, ran: Sequence[tuple[str, str]]) -> bool:
    """Say whether a job failed before any step that may read the PR's tree ran.

    Its steps are matched, name for name, with a job of the files. A checkout of
    the PR's repository, an action of it and a ``run:`` step may read the tree.

    Args:
        files: the run's workflow file at the head and the files it calls.
        own: ``owner/name`` of the PR.
        ran: the job's steps as GitHub answers them, each name and conclusion.

    Returns:
        Whether its first failed step is ``Set up job``, or one such that no step
        up to it, itself included, may read the tree, in every job whose steps
        match; with no job matching, or no step failed, no.
    """
    main = [(n, c) for n, c in ran if n not in FRAME and not n.startswith(AROUND)]
    failed = [at + 1 for at, (_, c) in enumerate(main) if c == "failure"]
    setup = [0 for n, c in ran if n == FRAME[0] and c == "failure"]
    reach = [*setup, *failed][:1]
    jobs = matching(files, own, [n for n, _ in main])
    return bool(jobs and reach) and not any(
        step.reads for job in jobs for step in job[: reach[0]]
    )


def matching(
    files: Sequence[str], own: str, shown: Sequence[str]
) -> Sequence[Sequence[Step]]:
    """Find the jobs of some workflow files whose steps GitHub shows by some names.

    Args:
        files: the files.
        own: ``owner/name`` of the PR.
        shown: the names, in order.

    Returns:
        The steps of each job whose names are those.
    """
    jobs = [job for text in files for job in jobs_of(text, own)]
    return [job for job in jobs if [step.shown for step in job] == list(shown)]
