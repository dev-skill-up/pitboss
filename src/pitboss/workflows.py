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
from collections.abc import Mapping, Sequence, Set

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
STEPS_KEY = re.compile(r"""^\s*(['"]?)steps\1:\s*(?:#.*)?$""")
KEY = re.compile(r"""(['"]?)([\w-]+)\1:(?:\s+(.*))?$""")
COMMENT = re.compile(r"\s+#.*$")
QUOTED = re.compile(r"""^(['"])(.*)\1$""")
# A key or an item whose value is a block of text: ``run: |`` (keyword: before-tree).
BLOCK = re.compile(
    r"^(?P<at>\s*(?:-\s+)*)(?P<key>.*?:\s+)?(?:[&!]\S*\s+)*[|>][-+1-9]*\s*(?:#.*)?$"
)
DASH = re.compile(r"-(?:\s|$)")
# What a step uses, and a repository, when its file says it (keyword: before-tree).
ACTION = re.compile(r"(\w[\w.-]*/[\w.-]+)(?:/[\w./-]+)?@[\w./-]+")
IMAGE = re.compile(r"docker://\S+")
NAMED = re.compile(r"\w[\w.-]*/[\w.-]+")
# The steps of a job that no line of its file writes (keyword: before-tree).
FRAME = ("Set up job", "Complete job")
AROUND = ("Pre ", "Post ")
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
    return [
        (m.group(1) or own, m.group(2), m.group(3) or ref)
        for m in CALLED.finditer("\n".join(folded(text)))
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


def folded(text: str) -> Sequence[str]:
    """Take the blocks of text out of a file, so every line left is its own.

    Args:
        text: the file.

    Returns:
        Its lines; a key whose value is a block has ``|`` and the block's first
        line that is not blank as its value, and no line under it.
    """
    found: list[str] = []
    top = -1
    for line in text.splitlines():
        inside = top >= 0 and (line.strip() == "" or indent_of(line) > top)
        opened = None if inside or quiet(line) else BLOCK.match(line)
        if inside:
            found[-1] += line.strip() if found[-1].endswith("| ") else ""
        elif opened:
            found.append(f"{opened['at']}{opened['key'] or ''}| ")
            top = len(opened["at"])
        else:
            found.append(line)
            top = -1
    return found


def keys_of(rows: Sequence[str]) -> Mapping[str, Sequence[str]]:
    """Read the keys of a mapping, which start where its first one does.

    Args:
        rows: its lines.

    Returns:
        Each key's value on its own line, then the lines under it; the lines there
        that are no key this reads, under the empty name.
    """
    indent = next((indent_of(row) for row in rows if not quiet(row)), 0)
    found: dict[str, list[str]] = {}
    under: list[str] = []
    for line in rows:
        here = indent_of(line) == indent and not quiet(line)
        key = KEY.match(line[indent:]) if here else None
        if key:
            under = found.setdefault(key.group(2), [key.group(3) or ""])
        else:
            (found.setdefault("", []) if here else under).append(line)
    return found


def value_of(said: str) -> str:
    """Read a key's value: its own line, or the first line of its block.

    Args:
        said: the value on the key's line, a block's as ``folded`` writes it.

    Returns:
        The value, without quotes or a comment.
    """
    inline = QUOTED.sub(r"\2", COMMENT.sub("", said).strip())
    return said[1:].strip() if said.startswith("|") else inline


def read_step(rows: Sequence[str], own: str) -> Step:
    """Read one step.

    Args:
        rows: its lines, the dash first.
        own: ``owner/name`` of the PR.

    Returns:
        The name GitHub shows for it and whether it may read the PR's tree: unless
        every line of it is a key this reads and says it does not
        (``elsewhere``), it may.
    """
    keys = keys_of([rows[0].replace("-", " ", 1), *rows[1:]])
    said = {key: value_of(lines[0]) for key, lines in keys.items()}
    used = said.get("uses", "")
    shown = said.get("name", "") or f"Run {used or said.get('run', '')}"
    given = keys_of(keys.get("with", [""])[1:])
    repo = value_of(given.get("repository", [own])[0])
    return Step(
        shown="" if "${{" in shown or shown == "Run " else shown,
        reads=bool({"", "run"} & set(keys)) or not elsewhere(used, repo, own),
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
    return IMAGE.fullmatch(used) is not None or (other and (apart or not checkout))


def jobs_of(text: str, own: str) -> Sequence[Sequence[Step]]:
    """Read the steps of each job of a workflow file.

    Args:
        text: the file.
        own: ``owner/name`` of the PR.

    Returns:
        The steps of each job that has steps, in order.
    """
    rows = folded(text)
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
    return indent_of(row) == indent and DASH.match(row[indent:]) is not None


def steps_in(rows: Sequence[str], own: str) -> Sequence[Step]:
    """Read the list of steps under a ``steps:`` key.

    Args:
        rows: the key's line, then the lines after it.
        own: ``owner/name`` of the PR.

    Returns:
        Its steps, none when no item is under it.
    """
    block = under(rows[1:], indent_of(rows[0]))
    dash = min((indent_of(row) for row in block if not quiet(row)), default=0)
    starts = [at for at, row in enumerate(block) if dashed(row, dash)]
    bounds = [*starts, len(block)]
    return [read_step(block[a:b], own) for a, b in itertools.pairwise(bounds)]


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
        that ran up to it, itself included, may read the tree (``touched``), in
        every job whose steps match; with no job matching, or no step failed, no.
    """
    last = next((at for at, (_, said) in enumerate(ran) if said == "failure"), -1)
    began = {at for at in range(last + 1) if ran[at][1] != SKIPPED}
    main = [
        (at, name)
        for at, (name, _) in enumerate(ran)
        if not (name in FRAME or name.startswith(AROUND))
    ]
    jobs = matching(files, own, [name for _, name in main]) if began else []
    hooks = {ran[at][0] for at in began if ran[at][0].startswith(AROUND[0])}
    read = [touched(job, [at in began for at, _ in main], hooks) for job in jobs]
    return ran[: last + 1] == [(FRAME[0], "failure")] or (bool(read) and not any(read))


def touched(job: Sequence[Step], began: Sequence[bool], hooks: Set[str]) -> bool:
    """Say whether a step of a job that may read the PR's tree ran.

    Args:
        job: the steps, as the file writes them.
        began: whether each ran, up to the failure; one GitHub skipped did not.
        hooks: the names of the ``Pre X`` steps that ran, each a part of the job's
            step ``X``, whose action it runs before the job's first step.

    Returns:
        Whether a step that ran may read it, or a hook is not of a step that may not.
    """
    apart = {step.shown for step in job} - {step.shown for step in job if step.reads}
    named = {hook.removeprefix(AROUND[0]) for hook in hooks}
    return not named <= apart or any(
        step.reads and ran for step, ran in zip(job, began, strict=True)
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
