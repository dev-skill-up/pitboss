"""Files in a temporary tree and ``lint pins`` run over them (keyword: lint-pins).

The cases are bats-lang/bats ``tests/check-pins/check.sh``'s, the texts written as
it writes them.
"""

import contextlib
import dataclasses
import io
import pathlib
import tempfile
from collections.abc import Iterator, Mapping, Sequence

from pitboss import hub, pins_cli
from pitboss.pins_tree import Tree

from .doubles import fail
from .pinstexts import NAME


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Linted:
    """What one run of ``lint pins`` did.

    Attributes:
        status: its exit status.
        out: what it printed on standard output, by line.
        err: what it printed on standard error, by line.
    """

    status: int
    out: Sequence[str]
    err: Sequence[str]


@contextlib.contextmanager
def planted(files: Mapping[str, str]) -> Iterator[pathlib.Path]:
    """Write files, each followed by a newline as ``printf '%s\\n'`` does.

    An empty text makes an empty file.

    Args:
        files: each file's text by its path.

    Yields:
        The directory they are in.
    """
    with tempfile.TemporaryDirectory() as where:
        root = pathlib.Path(where)
        for path, text in files.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text + "\n" if text else "")
        yield root


def no_git(args: Sequence[str]) -> str:
    """Fail as git would outside a repository.

    Args:
        args: unused.

    Returns:
        Never: it always raises.
    """
    return fail(128, "not a git repository")


def lint(root: pathlib.Path, names: Sequence[str], git: hub.Runner = no_git) -> Linted:
    """Run ``lint pins`` over files of a tree.

    Args:
        root: the tree.
        names: the arguments.
        git: runs ``git``.

    Returns:
        What it did.
    """
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = pins_cli.lint(Tree(root=root), names, git)
    return Linted(
        status=status,
        out=out.getvalue().splitlines(),
        err=err.getvalue().splitlines(),
    )


def lint_planted(files: Mapping[str, str], names: Sequence[str]) -> Linted:
    """Run ``lint pins`` over files planted in a tree of their own.

    Args:
        files: each file's text by its path.
        names: the arguments.

    Returns:
        What it did.
    """
    with planted(files) as root:
        return lint(root, names)


def one(text: str, name: str = NAME) -> Linted:
    """Run ``lint pins`` over one file.

    Args:
        text: the file's text.
        name: its name.

    Returns:
        What it did.
    """
    with planted({name: text}) as root:
        return lint(root, [name])


def alone(names: Sequence[str], git: hub.Runner = no_git) -> Linted:
    """Run ``lint pins`` in an empty tree.

    Args:
        names: the arguments.
        git: runs ``git``.

    Returns:
        What it did.
    """
    with planted({}) as root:
        return lint(root, names, git)
