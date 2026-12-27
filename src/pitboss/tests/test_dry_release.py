"""The dry_release session of noxfile.py asks no host for the publish action's files.

Its answers are fixed by the pinned commit, so a host that is down (a 503 from
raw.githubusercontent.com) must have no say in them.
"""

import pathlib
import runpy
import types
import unittest
import urllib.error
import urllib.request
from collections.abc import MutableSequence

from hamcrest import assert_that, matches_regexp

from .worktreeworld import scratch

# Loaded once: nox keeps one registry of sessions and warns when a name comes again.
NOXFILE = runpy.run_path(
    str(pathlib.Path(__file__).resolve().parents[3] / "noxfile.py")
)


def without_network(case: unittest.TestCase) -> None:
    """Make every url an error until the test ends: the opener knows no scheme.

    Args:
        case: the test.
    """
    refusing = urllib.request.OpenerDirector()
    refusing.add_handler(urllib.request.UnknownHandler())
    case.addCleanup(urllib.request.install_opener, urllib.request.build_opener())
    urllib.request.install_opener(refusing)


def session_in(
    directory: pathlib.Path, installed: MutableSequence[str]
) -> types.SimpleNamespace:
    """Make a nox session that installs and runs nothing.

    Args:
        directory: its temporary directory.
        installed: where the packages of each install are kept.

    Returns:
        The session.
    """
    (directory / "dist").mkdir()
    return types.SimpleNamespace(
        create_tmp=lambda: str(directory),
        install=lambda *packages: installed.append(" ".join(packages)),
        run=lambda *command: None,
    )


class TestDryRelease(unittest.TestCase):
    """The session, with no network."""

    def test_a_url_opened_here_is_an_error(self) -> None:
        """The control: the network of these tests refuses."""
        without_network(self)
        with self.assertRaises(urllib.error.URLError):
            urllib.request.urlopen("https://example.com/")

    def test_the_session_opens_no_url(self) -> None:
        """It installs the pinned action's twine without asking a host for it."""
        without_network(self)
        installed: list[str] = []
        session = session_in(scratch(self), installed)
        NOXFILE["dry_release"](session)
        assert_that(installed[0], matches_regexp(r"^build twine==\d+\.\d+\.\d+$"))
