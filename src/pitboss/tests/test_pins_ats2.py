"""``src/ats2.bats`` pins ATS2, and no workflow names it (keyword: lint-pins)."""

import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from .pinstexts import DIGEST, SHA, run
from .pinsasserts import assert_clean, assert_refused, each
from .pinsworld import Linted, lint, one, planted

NAME = "src/ats2.bats"
URL = '#define ATS2_URL "https://example.com/ATS2-Postiats-gmp-0.4.2.tgz"'
GOOD = f'(* x *)\n#define ATS2_SHA256 "{DIGEST}"\n{URL}'
BAD = {
    "no-digest": ('#define ATS2_URL "https://example.com/a.tgz"', ["ATS2_SHA256"]),
    "bad-digest": (
        f'#define ATS2_SHA256 "{DIGEST}0"\n'
        '#define ATS2_URL "https://example.com/a.tgz"',
        ["ATS2_SHA256"],
    ),
    "http": (
        f'#define ATS2_SHA256 "{DIGEST}"\n#define ATS2_URL "http://example.com/a.tgz"',
        ["ATS2_URL"],
    ),
    "no-tgz": (
        f'#define ATS2_SHA256 "{DIGEST}"\n#define ATS2_URL "https://example.com/a.zip"',
        ["ATS2_URL"],
    ),
    "quote-in-url": (
        f'#define ATS2_SHA256 "{DIGEST}"\n#define ATS2_URL "https://e"x.tgz"',
        ["ATS2_URL"],
    ),
    "empty": ("", ["ATS2_SHA256", "ATS2_URL"]),
}


def assert_missing(linted: Linted, missing: Sequence[str]) -> None:
    """Assert ``ats2.bats`` is refused at line 1 for each define it misses.

    Args:
        linted: the run.
        missing: the defines, in the order said.
    """
    assert_that(linted.status, equal_to(1))
    said = [line.removeprefix(NAME + ":1: ").split(" ")[0] for line in linted.err]
    assert_that(said, equal_to(list(missing)))


class TestAts2(unittest.TestCase):
    """The digest and the https tarball are defined, each on a line of its own."""

    def test_a_good_pin_passes(self) -> None:
        """A good pin passes."""
        assert_clean(one(GOOD, NAME))

    def test_a_missing_or_malformed_define_is_refused(self) -> None:
        """A missing or malformed define is refused."""
        each(self, BAD, lambda case: assert_missing(one(case[0], NAME), case[1]))


class TestAts2Named(unittest.TestCase):
    """Beside ``ats2.bats``, a workflow names neither the tarball nor a digest."""

    def test_a_digest_is_refused_only_beside_ats2(self) -> None:
        """A digest is refused only beside ats2."""
        text = run(f"echo {DIGEST}")
        files = {"w.yml": text, NAME: GOOD}
        with planted(files) as root:
            alone = lint(root, ["w.yml"])
            beside = lint(root, ["w.yml", NAME])
        assert_clean(alone)
        assert_refused(beside, "the ATS2 pin is in src/ats2.bats alone", "w.yml:4")

    def test_a_tarball_is_refused_beside_ats2(self) -> None:
        """A tarball is refused beside ats2."""
        text = run("echo https://example.com/ATS2-Postiats-gmp-0.4.2.tgz")
        with planted({"w.yml": text, NAME: GOOD}) as root:
            linted = lint(root, ["w.yml", NAME])
        assert_refused(linted, "names a tarball or a digest", "w.yml:4")

    def test_a_uses_line_is_not_read_for_it(self) -> None:
        """A uses line is not read for it."""
        text = run(f"x\n      - uses: actions/checkout@{SHA} # {DIGEST}")
        with planted({"w.yml": text, NAME: GOOD}) as root:
            assert_clean(lint(root, ["w.yml", NAME]))
