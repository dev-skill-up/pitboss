"""An approval of a PR that adds a line to a .md or .rst file is refused (pitboss#635).

The owner's rule (pitboss#343): lines are only removed from the Markdown and
reStructuredText files. ``act`` reads the PR's files and refuses a plan check that
passes the Plan and a review that approves while the diff adds such a line; a diff
that only removes lines is accepted, and so is a refusal or a review that asks for
changes. The briefs of the worker and of the reviews say the rule.
"""

import json
import unittest
from collections.abc import Mapping, Sequence

from pitboss import cli, digests, markup

from . import world
from .readyworld import Case, answers
from .real import pull_field, read_answers
from .cliworld import fake
from .cliworld import run as run_with
from .patterns import has, same

CHECKS = ("--overlap-check", "none", "--quarantine-check", "none")
RACE = ("--race-check", "none")


def changed(*rows: tuple[str, int, int]) -> str:
    """The files of PR 3, each with its added and removed lines.

    Args:
        *rows: the path, the lines added and the lines removed.

    Returns:
        The slurped answer.
    """
    return json.dumps(
        [[{"filename": f, "additions": a, "deletions": d} for f, a, d in rows]]
    )


ADDS = changed(("src/x.py", 4, 1), ("CLAUDE.md", 35, 0), ("doc/a.RST", 1, 1))
REMOVES = changed(("src/x.py", 4, 1), ("CLAUDE.md", 0, 12))
QUIRE_1147 = read_answers("bats-lang/quire", 1147)
MARKED = {"pulls/3/files": ADDS}
NEEDED = "changes-needed"
# Reviews that ask for changes: the Plan, the first or the last Execution grade.
ASKING = (
    ("--plan", "approved", "--execution", NEEDED),
    ("--plan", NEEDED, "--execution", "approved"),
    ("--plan", "approved", "--execution", NEEDED, "--execution", "approved"),
    ("--plan", "approved", "--execution", "approved", "--execution", NEEDED),
    (
        *("--plan", "approved", "--execution", "approved"),
        *("--execution", "approved", "--execution", NEEDED),
    ),
)
# A diff that adds lines to files whose names end in "md" or "rst" but are not
# .md or .rst files.
LOOKALIKES = changed(("run.cmd", 3, 0), ("first", 2, 0))
REJECTING = world.review(execution="changes needed")
# Two rejections, a ruling and its steps done (pitboss#617, keyword: steps-done).
RULED = (
    world.PLAN_OK,
    REJECTING,
    REJECTING,
    f"Opus ruling at head {world.HEAD}.\nRuling: do these steps",
    f"Ruling steps done at head {world.HEAD}.",
)


def run(files: str, *argv: str, **over: str) -> tuple[int, str, int]:
    """Run ``act`` on PR 3 with these files.

    Args:
        files: the answer of its files.
        *argv: the arguments after ``act o/r 3``.
        **over: answers that replace the faked ones, by path.

    Returns:
        The exit status, what it printed and how many writes it made.
    """
    thread = over.pop("thread", "")
    said = (world.PLAN_OK,) if thread else ()
    call = fake(thread=said, runs={"pulls/3/files": files, **over})
    code, out = run_with(cli.main, "act", "o/r", "3", *argv, call=call)
    return code, out, len(call.written)


class TestMarkupLines(unittest.TestCase):
    """Each approval of a PR that adds a .md or .rst line is refused."""

    def test_the_refusal_says_each_file_and_the_rule(self) -> None:
        """The refusal is one line: the check, each file and count, the rule."""
        _, out, _ = run(ADDS, "--verdict", "ok")
        said = (
            "markup-lines: `CLAUDE.md` gets 35 added lines; `doc/a.RST` gets 1 added"
            f" line; {markup.RULE}"
        )
        has(out, f"why='{said}')")

    def test_a_passed_plan_check_is_refused(self) -> None:
        """``--verdict ok`` names each file and its added lines, and writes nothing."""
        code, out, writes = run(ADDS, "--verdict", "ok")
        same((code, writes), (1, 0))
        has(out, "Refused")
        has(out, "`CLAUDE.md` gets 35 added lines")
        has(out, "`doc/a.RST` gets 1 added line;")

    def test_a_refused_plan_check_is_written(self) -> None:
        """``--verdict refused`` on the same diff is written."""
        code, _, writes = run(ADDS, "--verdict", "refused")
        same((code, writes), (0, 1))

    def test_a_diff_that_only_removes_lines_passes(self) -> None:
        """A diff that only removes .md lines is checked as any other."""
        code, _, writes = run(REMOVES, "--verdict", "ok")
        same((code, writes), (0, 1))

    def test_an_approving_review_is_refused(self) -> None:
        """``--plan approved --execution approved`` is refused, nothing written."""
        grades = ("--plan", "approved", "--execution", "approved", "--text", "ok")
        code, out, writes = run(ADDS, *grades, *CHECKS, *RACE, thread="y")
        same((code, writes), (1, 0))
        has(out, "Refused(do=<Action.REVIEW: ")
        has(out, "`CLAUDE.md` gets 35 added lines")

    def test_a_review_that_asks_for_changes_is_written(self) -> None:
        """A review with any grade asking for changes is written, whatever the rest."""
        for grades in ASKING:
            with self.subTest(grades=grades):
                args = (*grades, "--text", "the CLAUDE.md lines", *CHECKS, *RACE)
                code, _, writes = run(ADDS, *args, thread="y")
                same((code, writes), (0, 1))

    def test_an_approved_plan_of_a_draft_is_refused(self) -> None:
        """``--plan approved`` on a draft's Plan is refused."""
        draft = world.pull(draft=True)
        args = ("--plan", "approved", "--text", "ok", *CHECKS, *RACE)
        code, out, writes = run(ADDS, *args, thread="y", **{"pulls/3": draft})
        same((code, writes), (1, 0))
        has(out, "REVIEW_PLAN")

    def test_a_draft_plan_that_asks_for_changes_is_written(self) -> None:
        """``--plan changes-needed`` on a draft's Plan is written."""
        args = ("--plan", "changes-needed", "--text", "the CLAUDE.md lines")
        over = {"pulls/3": world.pull(draft=True)}
        found = run(ADDS, *args, *CHECKS, *RACE, thread="y", **over)
        same(found, (0, "Done(do=<Action.REVIEW_PLAN: 8>)\n", 1))

    def test_the_worker_and_review_briefs_say_the_rule(self) -> None:
        """``next`` says the rule in a PR_CREATE, a plan check and each review line."""
        draft = {"pulls/3": world.pull(draft=True)}
        lines = [
            *briefs(()),
            *briefs((world.PLAN_OK,)),
            *briefs((world.PLAN_OK,), draft),
        ]
        head = f"PR #3: review head {world.HEAD}"
        waits = "the Execution waits until it leaves draft"
        said = {
            "PR_CREATE": "ticket #8: open a PR for U",
            "PLAN_CHECK": "PR #3: check the Plan",
            "REVIEW": head,
            "REVIEW_PLAN": f"PR #3: review the Plan of head {world.HEAD}; {waits}",
        }
        for verb, brief in said.items():
            same(f"none o/r {verb}: {brief}; {markup.RULE}" in lines, True)

    def test_a_file_named_like_markup_is_not_markup(self) -> None:
        """Lines added to run.cmd or a file named first are checked as any other."""
        code, _, writes = run(LOOKALIKES, "--verdict", "ok")
        same((code, writes), (0, 1))


class TestOnRecord(unittest.TestCase):
    """Reviews already posted of a diff that adds .md lines."""

    def test_an_approval_on_record_does_not_merge(self) -> None:
        """An approving review already posted is not one: the head is reviewed again."""
        found = briefs((world.PLAN_OK, world.review()), {"pulls/3/files": ADDS})
        has(found[0], " REVIEW: PR #3: review head")

    def test_a_rejection_on_record_still_rejects(self) -> None:
        """A review asking for changes of a .md-adding diff goes to the worker."""
        rejecting = world.review(execution="changes needed")
        found = briefs((world.PLAN_OK, rejecting), {"pulls/3/files": ADDS})
        has(found[0], " PUSH: PR #3: answer the review")

    def test_a_draft_plan_approved_on_record_is_reviewed_again(self) -> None:
        """A draft's Plan approval on record of such a diff is no approval."""
        approving = world.review(execution=None)
        over = {**MARKED, "pulls/3": world.pull(draft=True)}
        found = briefs((world.PLAN_OK, approving), over)
        has(found[0], " REVIEW_PLAN: PR #3: review the Plan")

    def test_a_plan_rejected_on_record_still_rejects(self) -> None:
        """A review on record asking for changes of the Plan goes to the worker."""
        mixed = world.review(plan="changes needed", execution="approved")
        found = briefs((world.PLAN_OK, mixed), MARKED)
        has(found[0], " PUSH: PR #3: answer the review")

    def test_a_second_rejection_still_goes_to_a_ruling(self) -> None:
        """Two reviews asking for changes of a .md-adding diff are for a ruling."""
        found = briefs((world.PLAN_OK, REJECTING, REJECTING), MARKED)
        has(found[0], " RULING: PR #3: rejected twice")

    def test_a_rejection_after_a_ruling_still_pauses(self) -> None:
        """A rejection after a ruling's steps of such a diff pauses for the owner."""
        found = briefs((*RULED, world.PLAN_OK, REJECTING), MARKED)
        has("\n".join(found), " OWNER: PR #3: asked for changes after the ruling's")


class TestRecorded(unittest.TestCase):
    """quire#1147 as GitHub answered it: approved, its .md files adding 43 lines."""

    def test_its_approval_is_no_approval(self) -> None:
        """check-ready reads its approval as none: the head is reviewed again."""
        code, out = checked(Case(pr=QUIRE_1147))
        same(code, 1)
        has(out, "UNREVIEWED -> REVIEW")

    def test_a_rejection_of_it_still_rejects(self) -> None:
        """A review of its head asking for changes stays a rejection."""
        head = str(json.loads(QUIRE_1147.answers["pull"])[0]["head"]["sha"])
        plan = digests.plan_digests(str(pull_field(QUIRE_1147, "body")))[0]
        rejecting = world.review(execution="changes needed", head=head, digest=plan)
        code, out = checked(Case(pr=QUIRE_1147, comments=(rejecting,)))
        same(code, 1)
        has(out, "REJECTED -> PUSH")


def checked(case: Case) -> tuple[int, str]:
    """Run ``check-ready`` on quire#1147 as a case gives it.

    Args:
        case: the PR and the comments posted after its own.

    Returns:
        The exit status and what it printed.
    """
    return run_with(
        cli.main, "check-ready", "bats-lang/quire", "1147", call=answers(case)
    )


def briefs(
    thread: Sequence[str], over: Mapping[str, str] | None = None
) -> Sequence[str]:
    """Print ``next`` for the repository of PR 3.

    Args:
        thread: the comments of PR 3.
        over: answers that replace the faked ones, by path.

    Returns:
        The lines it printed.
    """
    call = fake(thread=thread, runs=over)
    _, out = run_with(cli.main, "next", "--repo", "o/r", call=call)
    return out.splitlines()
