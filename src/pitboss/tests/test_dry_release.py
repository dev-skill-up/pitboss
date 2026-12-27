"""The dry_release session of noxfile.py asks no host for the publish action's files.

Its answers are fixed by the pinned commit, so a host that is down (a 503 from
raw.githubusercontent.com) must have no say in them.
"""

import pathlib
import runpy
import subprocess
import types
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable, MutableSequence

from hamcrest import assert_that, equal_to, matches_regexp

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


def holding(path: str, text: str) -> Callable[[str, str], str]:
    """Make a reader of a commit that holds one file.

    Args:
        path: the file.
        text: what it holds.

    Returns:
        The reader.
    """
    return lambda sha, asked: {("a" * 40, path): text}[sha, asked]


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


class TestPublishAction(unittest.TestCase):
    """What the session takes from the pinned action."""

    def test_another_python_in_the_dockerfile_is_refused(self) -> None:
        """The pinned action uploads on another Python than PUBLISH_PYTHON."""
        verify = NOXFILE["_verify_publish_python"]
        with self.assertRaisesRegex(ValueError, "uploads on Python 3.9, but"):
            verify("a" * 40, holding("Dockerfile", "FROM python:3.9-slim\n"))

    def test_twine_is_the_one_the_action_requires(self) -> None:
        """The requirement is the line of the action's requirements/runtime.txt."""
        twine = NOXFILE["_publish_twine_requirement"]
        files = holding("requirements/runtime.txt", "id==1\ntwine==9.8.7\n")
        assert_that(twine("a" * 40, files), equal_to("twine==9.8.7"))

    def test_a_commit_the_pack_does_not_hold_is_an_error(self) -> None:
        """A pin that moved without its pack is not answered by the old files."""
        read_file = NOXFILE["_publish_action_file"]
        with self.assertRaises(subprocess.CalledProcessError):
            read_file("a" * 40, "Dockerfile")
