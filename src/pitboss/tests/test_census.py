"""The census: every item of every live repository, each in one state."""

import contextlib
import dataclasses
import io
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, hub

from .doubles import Recording
from .cliworld import clocked, fake
from .cliworld import run as run_with


def run(*argv: str, call: hub.Runner | None = None) -> tuple[int, str]:
    """Run a census command against the fake ``gh``.

    Args:
        *argv: the command line.
        call: the fake ``gh``.

    Returns:
        The exit status and what it printed.
    """
    return run_with(cli.main, *argv, call=call)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Owner:
    """A ``gh`` that lists an owner's repositories and answers the rest as the fake.

    Attributes:
        repos: what it says for the owner's repositories.
    """

    repos: str
    _rest: Recording = dataclasses.field(default_factory=fake)

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer.
        """
        return self.repos if args[-1] == "orgs/o/repos" else self._rest(args)


class TestCensus(unittest.TestCase):
    """Census."""

    def test_names_each_state(self) -> None:
        """Each item of each named repository is one line with its state."""
        code, out = run("census", "o", "--repo", "o/r")
        assert_that(code, equal_to(0))
        assert_that(out, contains_string("o/r#3: MERGEABLE -> MERGE"))
        assert_that(out, contains_string("o/r#7: TICKET_HAS_PR -> WAIT"))
        assert_that(out, contains_string("o/r#8: TICKET_NEEDS_PR -> PR_CREATE"))

    def test_fails_for_an_unparseable_item(self) -> None:
        """An item the parser cannot read shows its source, field and value."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(
                ["census", "o", "--repo", "o/r"], fake(broken=True), fake(), clocked()
            )
        assert_that(code, equal_to(1))
        assert_that(out.getvalue(), contains_string("Unparseable(source=LIST"))

    def test_reads_the_live_repositories_of_an_owner(self) -> None:
        """Archived repositories are left out."""
        rows = [
            {"full_name": "o/live", "archived": False},
            {"full_name": "o/old", "archived": True},
        ]
        code, out = run("census", "o", call=Owner(repos=json.dumps([rows])))
        assert_that(code, equal_to(0))
        assert_that(out, contains_string("o/live#3"))
        assert_that("o/old" in out, equal_to(False))

    def test_fails_when_the_repositories_cannot_be_read(self) -> None:
        """An answer that lists no repositories is an Unparseable owner."""
        code, out = run("census", "o", call=Owner(repos="x"))
        assert_that(code, equal_to(1))
        assert_that(out, contains_string("o#0: Unparseable(source=REPOS"))
