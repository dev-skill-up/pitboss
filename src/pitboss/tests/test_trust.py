"""Trust read from the commenter's access when the association says less (pitboss#592).

pitboss#589 is as GitHub answered it on 2026-12-02 (``real.py``): its plan check
and its reviews are by moshez, whom a user's token reads as MEMBER and the
check-ready job's ``GITHUB_TOKEN`` read as CONTRIBUTOR (the job's log, pitboss#592).
moshez's permission on the repository and ghost's are the saved answers of
``collaborators/{username}/permission``.
"""

import contextlib
import dataclasses
import io
import json
import unittest

from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, hub, vouching

from . import world
from .cliworld import run
from .readyworld import Case, answers
from .real import read_answers

PITBOSS_589 = read_answers("dev-skill-up/pitboss", 589)
ADMIN = PITBOSS_589.permissions["moshez"]
READ = PITBOSS_589.permissions["ghost"]
# #589 as the job's token reads it: every comment's association CONTRIBUTOR.
AS_THE_JOB_READS = Case(
    pr=PITBOSS_589,
    associated="CONTRIBUTOR",
    permissions={"moshez": ADMIN},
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


class TestCheckReadyTrust(unittest.TestCase):
    """check-ready reads the same state under either token."""

    def test_member_as_a_user_token_reads_it(self) -> None:
        """#589 as it is, its comments MEMBER: ready, and no access is asked."""
        case = dataclasses.replace(AS_THE_JOB_READS, associated="", permissions={})
        code, state, log = ready(case)
        assert_that((code, state), equal_to((0, "CHECKS_PENDING")))
        assert_that(
            log,
            contains_string("author_association MEMBER, permission not asked: trusted"),
        )

    def test_contributor_with_admin_access(self) -> None:
        """#589 as the job read it, moshez an admin of the repository: ready."""
        code, state, log = ready(AS_THE_JOB_READS)
        assert_that((code, state), equal_to((0, "CHECKS_PENDING")))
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
        assert_that(log, contains_string("comments not read for trust"))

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
        log = vouching.trust_log(world.comments("a"), [("x", text)])
        assert_that(len(log), equal_to(1))
        assert_that(log[0], contains_string("comments not read for trust"))
