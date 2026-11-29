"""What a workflow file says about the inputs a run reads (keyword: workflow-inputs).

A run reads what its steps check out. A checkout of another repository, or of a
branch, reads what that branch holds when the run starts, so the run is stale once
the branch has moved. A reusable workflow the file calls is read the same way.
"""

import itertools
import re
from collections.abc import Sequence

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
