"""A ``package.json``'s dependencies are exact and locked (keyword: lint-pins).

A member of a pnpm workspace has its lock at the workspace root (keyword: pnpm
workspace lock).
"""

import unittest
from collections.abc import Mapping

from hamcrest import assert_that, has_item

from .pinstexts import EXACT
from .pinsasserts import assert_clean, assert_refused, assert_refused_each
from .pinsworld import lint, lint_planted, one, planted

PACKAGE = "p/package.json"


def deps(*rows: str, section: str = "dependencies") -> str:
    """Write a ``package.json`` with one section, a dependency to a line.

    Args:
        *rows: the lines of the section.
        section: its key.

    Returns:
        The text; the first row is at line 3.
    """
    inner = "".join(f"    {row}\n" for row in rows)
    return f'{{\n  "{section}": {{\n{inner}  }}\n}}'


PASSING = {
    "pkg-exact": EXACT,
    "pkg-prerelease": deps(
        '"a": "1.0.0-rc.1",', '"b": "2.0.0+build.5",', '"@s/c": "3.4.5"'
    ),
    "pkg-git-commit": deps(
        '"a": "github:owner/repo#0123456789abcdef0123456789abcdef01234567"'
    ),
    "pkg-workspace": deps(
        '"a": "workspace:*",', '"b": "workspace:^1.0.0"', section="devDependencies"
    ),
    "pkg-peer-range": (
        '{\n  "peerDependencies": {\n    "@capacitor/core": ">=8"\n  },\n'
        '  "devDependencies": {\n    "a": "1.0.0"\n  }\n}'
    ),
    "pkg-range-in-text": (
        '{\n  "description": "needs ^1.0.0",\n  "dependencies": {\n    "a": "1.0.0"\n'
        '  },\n  "scripts": {\n    "x": "npm install a@^1"\n  }\n}'
    ),
}
UNLOCKED = {
    "pkg-no-dependencies": '{\n  "name": "x",\n  "scripts": { "test": "vitest" }\n}',
    "pkg-empty-section": '{\n  "devDependencies": {}\n}',
}
INEXACT = {
    "pkg-workspace-prefix": '"workspaces:*"',
    "pkg-caret": '"^1.0.0"',
    "pkg-star": '"*"',
    "pkg-latest": '"latest"',
    "pkg-greater": '">=1.0.0"',
    "pkg-or": '"1.0.0 || 2.0.0"',
    "pkg-minor": '"1.2"',
    "pkg-x-range": '"1.x"',
    "pkg-git-branch": '"github:owner/repo#main"',
    "pkg-git-short": '"github:owner/repo#0123456"',
    "pkg-number": "1",
}
CROWDED = {
    "pkg-one-line": ('{\n  "dependencies": { "a": "^1.0.0" }\n}', 2),
    "pkg-not-a-pair": (deps("a"), 3),
    "pkg-no-value": (deps('"a":'), 3),
    "pkg-open-value": (deps('"a": "1.0.0'), 3),
}
SECTIONS = ("dependencies", "devDependencies", "optionalDependencies")


def locked(text: str, lock: str = "package-lock.json") -> Mapping[str, str]:
    """Plant a ``package.json`` and a lock beside it.

    Args:
        text: the ``package.json``.
        lock: the lock's name.

    Returns:
        The files.
    """
    return {PACKAGE: text, "p/" + lock: ""}


class TestDependencies(unittest.TestCase):
    """Every dependency is exact, one to a line."""

    def test_exact_dependencies_pass(self) -> None:
        """Exact dependencies pass."""
        for case, text in PASSING.items():
            with self.subTest(case):
                assert_clean(lint_planted(locked(text), [PACKAGE]))

    def test_a_dependency_not_at_an_exact_version_is_refused(self) -> None:
        """A dependency not at an exact version is refused."""
        for case, value in INEXACT.items():
            for section in SECTIONS:
                with self.subTest(case, section=section):
                    text = deps(f'"a": {value}', section=section)
                    linted = lint_planted(locked(text), [PACKAGE])
                    assert_refused(linted, "not at an exact version", PACKAGE + ":3")

    def test_the_dependency_of_a_second_section_is_named(self) -> None:
        """The dependency of a second section is named."""
        text = (
            '{\n  "dependencies": {\n    "a": "1.0.0"\n  },\n'
            '  "devDependencies": {\n    "b": "^2.0.0"\n  }\n}'
        )
        with planted(locked(text)) as root:
            linted = lint(root, [PACKAGE])
        assert_that(
            linted.err,
            has_item(
                f'{PACKAGE}:6: dependency "b": "^2.0.0" is not at an exact version:'
                " no range, tag or *"
            ),
        )

    def test_dependencies_not_one_to_a_line_are_refused(self) -> None:
        """Dependencies not one to a line are refused."""
        for case, (text, line) in CROWDED.items():
            with self.subTest(case):
                with planted(locked(text)) as root:
                    linted = lint(root, [PACKAGE])
                assert_refused(linted, "one to a line", f"{PACKAGE}:{line}")


class TestLock(unittest.TestCase):
    """A ``package.json`` with dependencies has a committed lock."""

    def test_each_lock_beside_it_passes(self) -> None:
        """Each lock beside it passes."""
        for lock in ("pnpm-lock.yaml", "yarn.lock", "npm-shrinkwrap.json", "bun.lock"):
            with self.subTest(lock):
                assert_clean(lint_planted(locked(EXACT, lock), [PACKAGE]))

    def test_no_dependencies_need_no_lock(self) -> None:
        """No dependencies need no lock."""
        for case, text in UNLOCKED.items():
            with self.subTest(case):
                assert_clean(one(text, "package.json"))

    def test_dependencies_and_no_lock_are_refused(self) -> None:
        """Dependencies and no lock are refused."""
        linted = one(EXACT, "package.json")
        assert_refused(
            linted, "has dependencies and no committed lock", "package.json:1"
        )


# A pnpm workspace with members one and two levels down, and no lock.
WORKSPACE = {
    "ws/pnpm-workspace.yaml": "",
    "ws/packages/a/package.json": EXACT,
    "ws/packages/a/example/package.json": EXACT,
}
LOCKED = {**WORKSPACE, "ws/pnpm-lock.yaml": ""}


MEMBERS = ("packages/a/package.json", "./packages/a/example/package.json")


class TestWorkspace(unittest.TestCase):
    """The nearest directory above with a ``pnpm-workspace.yaml`` holds the lock."""

    def test_members_of_a_locked_workspace_pass(self) -> None:
        """Members of a locked workspace pass."""
        with planted(LOCKED) as root:
            assert_clean(lint(root / "ws", MEMBERS))
            assert_clean(lint(root, ["ws/" + MEMBERS[0]]))
            absolute = [str(root / "ws/packages/a/example/package.json")]
            assert_clean(lint(root, absolute))

    def test_members_of_an_unlocked_workspace_are_refused(self) -> None:
        """Members of an unlocked workspace are refused."""
        with planted(WORKSPACE) as root:
            linted = lint(root / "ws", MEMBERS)
        refused = [member + ":1" for member in MEMBERS]
        assert_refused_each(linted, "no committed lock", refused)

    def test_the_nearest_root_decides(self) -> None:
        """The nearest root decides."""
        inner = {
            **LOCKED,
            "ws/inner/pnpm-workspace.yaml": "",
            "ws/inner/pkg/package.json": EXACT,
        }
        with planted(inner) as root:
            linted = lint(root, ["ws/inner/pkg/package.json"])
            (root / "ws/inner/pnpm-lock.yaml").write_text("")
            assert_clean(lint(root, ["ws/inner/pkg/package.json"]))
        assert_refused(linted, "no committed lock", "ws/inner/pkg/package.json:1")

    def test_a_lock_above_with_no_workspace_file_is_no_lock(self) -> None:
        """A lock above with no workspace file is no lock."""
        files = {"ws/pnpm-lock.yaml": "", "ws/packages/a/package.json": EXACT}
        with planted(files) as root:
            linted = lint(root, ["ws/packages/a/package.json"])
        assert_refused(linted, "no committed lock", "ws/packages/a/package.json:1")

    def test_the_walk_stops_at_a_parent_component(self) -> None:
        """The walk stops at a parent component."""
        with planted(LOCKED) as root:
            linted = lint(root / "ws/packages/a/example", ["../package.json"])
        assert_refused(linted, "no committed lock", "../package.json:1")
