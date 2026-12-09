"""Trust read from the commenter's access when the association says less (pitboss#592).

pitboss#589 is as GitHub answered it on 2026-12-02 (``real.py``): its plan check
and its reviews are by moshez, whom a user's token reads as MEMBER and the
check-ready job's ``GITHUB_TOKEN`` read as CONTRIBUTOR (the job's log, pitboss#592).
moshez's permission on the repository and ghost's are the saved answers of
``collaborators/{username}/permission``, and ``no-such-user-zz9x8q7`` is what
``hub.get`` gave for a login that is no user (gh's 404 line). A bot's answer
(``github-actions[bot]``) could not be recorded: the session's proxy refuses that
path, so the 403 below is written by hand, in gh's form.
"""

import contextlib
import dataclasses
import io
import json
import unittest

from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, hub, kinds, vouching
from pitboss.kinds import Tag

from . import shapes, world
from .cliworld import run
from .readyworld import Case, answers
from .real import read_answers

PITBOSS_589 = read_answers("dev-skill-up/pitboss", 589)
ADMIN = PITBOSS_589.permissions["moshez"]
READ = PITBOSS_589.permissions["ghost"]
NOT_A_USER = PITBOSS_589.permissions["no-such-user-zz9x8q7"]
FORBIDDEN = "gh: Resource not accessible by integration (HTTP 403)"
# #589 as the job's token reads it: every comment's association CONTRIBUTOR.
AS_THE_JOB_READS = Case(
    pr=PITBOSS_589,
    associated="CONTRIBUTOR",
    permissions={"moshez": ADMIN},
    # No check run: past the review, its required checks read as missing.
    checks=(),
)


def ready(case: Case) -> tuple[int, str, str]:
    """Run ``check-ready`` on a case.

    Args:
        case: the PR and its changes.

    Returns:
        The exit status, the state it printed and what it logged.
    """
    log = io.StringIO()
    with contextlib.redirect_stderr(log):
        code, out = run(
            cli.main, "check-ready", case.pr.repo, "589", call=answers(case)
        )
    return code, out.split(": ")[1].split(" ->")[0], log.getvalue()


def by_hand(fields: Mapping[str, object]) -> tuple[object, str]:
    """Parse and log one CONTRIBUTOR comment of the given fields.

    Args:
        fields: the comment's other fields.

    Returns:
        The state of a PR with it, and its line of the log.
    """
    text = json.dumps([[{"author_association": "CONTRIBUTOR", **fields}]])
    return shapes.read_green(text), vouching.trust_log(text, [])[0]


class TestCheckReadyTrust(unittest.TestCase):
    """check-ready reads the same state under either token."""

    def test_member_as_a_user_token_reads_it(self) -> None:
        """#589 as it is, its comments MEMBER: ready, and no access is asked."""
        case = dataclasses.replace(AS_THE_JOB_READS, associated="", permissions={})
        code, state, log = ready(case)
        assert_that((code, state), equal_to((0, "RECHECK_MISSING")))
        assert_that(
            log,
            contains_string("author_association MEMBER, permission not asked: trusted"),
        )

    def test_contributor_with_admin_access(self) -> None:
        """#589 as the job read it, moshez an admin of the repository: ready."""
        code, state, log = ready(AS_THE_JOB_READS)
        assert_that((code, state), equal_to((0, "RECHECK_MISSING")))
        said = "by moshez: author_association CONTRIBUTOR, permission admin: trusted"
        assert_that(log, contains_string(said))

    def test_contributor_with_read_access(self) -> None:
        """#589 as the job read it, moshez with read access only: not plan-checked."""
        case = dataclasses.replace(AS_THE_JOB_READS, permissions={"moshez": READ})
        code, state, log = ready(case)
        assert_that((code, state), equal_to((1, "PLAN_UNCHECKED")))
        assert_that(log, contains_string("permission read: not trusted"))

    def test_access_not_answered(self) -> None:
        """An access GitHub did not answer is unparseable, not trusted or untrusted."""
        case = dataclasses.replace(AS_THE_JOB_READS, permissions={})
        code, state, log = ready(case)
        said = "Unparseable(source=PERMISSIONS, field=object, value='[]')"
        assert_that((code, state), equal_to((1, said)))
        assert_that(log, contains_string("permission not read ("))

    def test_access_asked_once_for_each_author(self) -> None:
        """The edge asks the access of each untrusted author once."""
        inner = answers(AS_THE_JOB_READS)
        paths: list[str] = []

        def recording(args: Sequence[str]) -> str:
            paths.append(args[-1])
            return inner(args)

        hub.fetch(recording, "dev-skill-up/pitboss", 589)
        asked = [c for c in paths if "collaborators" in c]
        want = ["repos/dev-skill-up/pitboss/collaborators/moshez/permission"]
        assert_that(asked, equal_to(want))


class TestNoAccess(unittest.TestCase):
    """An answer that says the author has no access is a state, not unreadable."""

    def test_not_found_is_not_trusted(self) -> None:
        """GitHub's 404 for the author: not trusted, so not plan-checked."""
        case = dataclasses.replace(AS_THE_JOB_READS, permissions={"moshez": NOT_A_USER})
        code, state, log = ready(case)
        assert_that((code, state), equal_to((1, "PLAN_UNCHECKED")))
        assert_that(log, contains_string("permission not found: not trusted"))

    def test_forbidden_is_unreadable(self) -> None:
        """A 403 says nothing of the author: unparseable, and the log names it."""
        case = dataclasses.replace(AS_THE_JOB_READS, permissions={"moshez": FORBIDDEN})
        code, state, log = ready(case)
        assert_that(code, equal_to(1))
        assert_that(state, contains_string("Unparseable(source=PERMISSIONS"))
        assert_that(log, contains_string("by moshez: author_association CONTRIBUTOR"))
        assert_that(log, contains_string("not read ("))

    def test_one_unreadable_author_keeps_the_other_lines(self) -> None:
        """The log names the author whose answer failed and keeps the others."""
        rows = [
            {"id": 1, "author_association": "CONTRIBUTOR", "user": {"login": "a"}},
            {"id": 2, "author_association": "CONTRIBUTOR", "user": {"login": "b"}},
        ]
        log = vouching.trust_log(json.dumps([rows]), [("a", ADMIN), ("b", FORBIDDEN)])
        assert_that(log[0], contains_string("by a: author_association CONTRIBUTOR"))
        assert_that(log[0], contains_string("permission admin: trusted"))
        assert_that(log[1], contains_string("by b:"))
        assert_that(log[1], contains_string("permission not read ("))

    def test_comment_without_user_is_untrusted(self) -> None:
        """An untrusted comment with no ``user``: ignored, as before #592."""
        found, line = by_hand({"body": world.review()})
        shapes.checked_tag(found, Tag.PLAN_UNCHECKED)
        assert_that(line, contains_string("by (no user)"))

    def test_user_not_an_object_is_unreadable(self) -> None:
        """A ``user`` that is not an object is unparseable, and the log says so."""
        found, line = by_hand({"user": "x", "body": "a"})
        assert_that(world.why(found), equal_to((kinds.Source.COMMENTS, "user")))
        assert_that(line, contains_string("not read for trust"))

    def test_login_quoted_whole(self) -> None:
        """A login is one path segment: brackets and a slash are quoted."""
        paths: list[str] = []

        def recording(args: Sequence[str]) -> str:
            paths.append(args[-1])
            return ADMIN

        hub.permission(recording, "o/r", "x[bot]/y")
        want = "repos/o/r/collaborators/x%5Bbot%5D%2Fy/permission"
        assert_that(paths, equal_to([want]))


class TestTrust(unittest.TestCase):
    """The readers of trust."""

    def test_unreadable_comments_ask_no_access(self) -> None:
        """Comments that cannot be read name no author to ask."""
        assert_that(vouching.unvouched("x"), equal_to([]))

    def test_each_author_once(self) -> None:
        """Two comments of one untrusted author ask once."""
        text = world.comments("a", "b", who="CONTRIBUTOR")
        assert_that(vouching.unvouched(text), equal_to([world.AUTHOR]))

    def test_untrusted_comment_without_author(self) -> None:
        """An untrusted comment with no author asks nothing; the parser says so."""
        text = json.dumps([[{"author_association": "CONTRIBUTOR", "body": "a"}]])
        assert_that(vouching.unvouched(text), equal_to([]))

    def test_trusted_association_asks_nothing(self) -> None:
        """An OWNER is trusted without asking."""
        assert_that(vouching.unvouched(world.comments("a")), equal_to([]))

    def test_unknown_permission(self) -> None:
        """A permission GitHub does not list is unreadable."""
        text = json.dumps([{"permission": "maintain"}])
        rows = json.dumps([[{"author_association": "NONE", "user": {"login": "x"}}]])
        log = vouching.trust_log(rows, [("x", text)])
        assert_that(log[0], contains_string("permission not read ("))

    def test_unreadable_comments(self) -> None:
        """Comments that cannot be read are one line of the log."""
        log = vouching.trust_log("x", [])
        assert_that(log, equal_to([log[0]]))
        assert_that(log[0], contains_string("comments not read for trust"))
