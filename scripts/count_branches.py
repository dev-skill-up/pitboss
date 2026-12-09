"""Count the conditionals in the action layer and print the count (it must be 0).

The action layer is every function of ``actions.py`` and ``writes.py``, the actions
of ``filing.py`` and ``sweeping.py`` and the edge's ``send``, ``routed``,
``written`` and ``Github.write``. A conditional is an ``if`` (statement, expression
or comprehension filter), a loop statement, a boolean operator, a ``match``, a
``try`` with its handlers or an ``assert``.
"""

import ast
import pathlib
import sys
from collections.abc import Iterator

ROOT = pathlib.Path(__file__).resolve().parent.parent / "src" / "pitboss"
WHOLE = ("actions.py", "writes.py")
PARTS = {
    "filing.py": {"file_ticket", "file_new", "file_split"},
    "sweeping.py": {"delete"},
    "hub.py": {"send", "routed", "written", "write"},
}
BRANCHES = (
    ast.If,
    ast.IfExp,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.BoolOp,
    ast.Match,
    ast.Try,
    ast.Assert,
)


def parts(name: str, tree: ast.Module) -> Iterator[ast.AST]:
    """Pick what of a module belongs to the action layer.

    Args:
        name: the module's file name.
        tree: its syntax tree.

    Yields:
        The module itself, or the functions of it that are actions.
    """
    if name in WHOLE:
        yield tree
        return
    wanted = PARTS[name]
    yield from (
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in wanted
    )


def count(node: ast.AST) -> list[str]:
    """List the conditionals under a node.

    Args:
        node: the node.

    Returns:
        One line for each.
    """
    found = [
        f"line {n.lineno}: {type(n).__name__}"
        for n in ast.walk(node)
        if isinstance(n, BRANCHES)
    ]
    filters = [
        f"line {c.lineno}: comprehension if"
        for n in ast.walk(node)
        if isinstance(n, ast.comprehension)
        for c in [n.iter]
        if n.ifs
    ]
    return [*found, *filters]


def main() -> int:
    """Print the conditionals and their count.

    Returns:
        0 when there are none, else 1.
    """
    lines = [
        f"{name}: {line}"
        for name in (*WHOLE, *PARTS)
        for node in parts(name, ast.parse((ROOT / name).read_text()))
        for line in count(node)
    ]
    print("\n".join(lines))
    print(len(lines))
    return int(bool(lines))


if __name__ == "__main__":
    sys.exit(main())
