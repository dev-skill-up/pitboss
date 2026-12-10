"""A ``check-pins-fixture`` exempts the ``package.json`` files below it.

Its first line is the reason, listed for each one; one with no reason, or that
covers none of the files checked, is a finding (keyword: check-pins-fixture).
"""

import unittest
from collections.abc import Mapping

from hamcrest import assert_that, equal_to

from .pinstexts import EXACT, RANGED
from .pinsasserts import assert_refused, assert_refused_each
from .pinsworld import lint, planted

REASON = "ranges are the point: the relock moves a dependency inside its range"
MARKER = "fx/check-pins-fixture"
MEMBERS = ("fx/sub/package.json", "fx/sub/deeper/package.json")


def tree(marker: str | None) -> Mapping[str, str]:
    """Plant a fixture directory whose ``package.json`` files hold a range.

    Args:
        marker: the marker's text, none for no marker.

    Returns:
        The files.
    """
    files = {member: RANGED for member in MEMBERS}
    return files if marker is None else {**files, MARKER: marker}


class TestFixtureMarker(unittest.TestCase):
    """The marker is found walking up from the ``package.json``, the nearest first."""

    def test_the_files_below_a_marker_are_listed(self) -> None:
        """The files below a marker are listed."""
        with planted(tree(REASON)) as root:
            linted = lint(root, [MARKER, *MEMBERS])
            relative = lint(root, ["fx/sub/package.json", "./" + MEMBERS[1], MARKER])
        exempted = [f"{member}:1: unpinned: {REASON}" for member in MEMBERS]
        assert_that(
            (linted.status, linted.out, linted.err), equal_to((0, exempted, []))
        )
        assert_that((relative.status, relative.out[0]), equal_to((0, exempted[0])))

    def test_without_the_marker_the_range_is_refused(self) -> None:
        """Without the marker the range is refused."""
        with planted(tree(None)) as root:
            linted = lint(root, list(MEMBERS))
        saying = 'dependency "semver": "^7.8.5"'
        assert_refused_each(linted, saying, [member + ":3" for member in MEMBERS])

    def test_a_marker_with_no_reason_fails_and_exempts_nothing(self) -> None:
        """A marker with no reason fails and exempts nothing."""
        for text in ("", "   ", "\t", "\nreason on the second line"):
            with self.subTest(repr(text)):
                with planted(tree(text)) as root:
                    linted = lint(root, [MARKER, MEMBERS[0]])
                assert_refused(
                    linted, "needs a reason on its first line", MARKER + ":1"
                )
                assert_refused(linted, "dependency", MEMBERS[0] + ":3")
                stale = [line for line in linted.err if "covers no" in line]
                assert_that(stale, equal_to([]))

    def test_a_marker_with_no_package_json_below_it_is_stale(self) -> None:
        """A marker with no package json below it is stale."""
        files = {
            "fx/check-pins-fixture": "a reason",
            "elsewhere/package.json": EXACT,
            "fx-sibling/package.json": EXACT,
            "fy/package.json": EXACT,
        }
        with planted(files) as root:
            others = [name for name in files if name != MARKER]
            linted = lint(root, [MARKER, *others])
            alone = lint(root, [MARKER])
        for ran in (linted, alone):
            assert_refused(ran, "covers no package.json at or below", MARKER + ":1")

    def test_an_inner_marker_covers_its_own_subtree_only(self) -> None:
        """An inner marker covers its own subtree only."""
        inner = "outer/inner/check-pins-fixture"
        files = {
            "outer/inner/sub/package.json": RANGED,
            "outer/sibling/sub/package.json": RANGED,
            "outer/package.json": RANGED,
            inner: "inner fixtures float",
        }
        with planted(files) as root:
            linted = lint(root, [inner, *list(files)[:3]])
        exempted = ["outer/inner/sub/package.json:1: unpinned: inner fixtures float"]
        assert_that((linted.status, linted.out), equal_to((1, exempted)))
        refused = ("outer/sibling/sub/package.json:3", "outer/package.json:3")
        assert_refused_each(linted, "dependency", refused)

    def test_a_marker_that_cannot_be_read_exempts_nothing(self) -> None:
        """A marker that cannot be read exempts nothing."""
        files = {MEMBERS[0]: RANGED, MARKER + "/x": ""}
        with planted(files) as root:
            linted = lint(root, [MEMBERS[0]])
        assert_refused(linted, "dependency", MEMBERS[0] + ":3")
