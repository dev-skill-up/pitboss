"""The idle slot's action, its brief, and a ledger that cannot be read (idle-slot)."""

import argparse
import pathlib
import unittest

from hamcrest import assert_that, contains_string, equal_to, instance_of, starts_with

from pitboss import cli, machine, outcomes, slot_states, slots
from pitboss.kinds import Action as Verb, Tag

from .every_state import every
from .printed_lines import brief_of
from .slotworld import NOW, following, ledger, poller, ran, ready, row
from .worktreeworld import scratch

# The states that print no brief of their own (printed_lines.brief_of).
SILENT = {
    Tag.RECHECK_FINISHED,
    Tag.RECHECK_RUNNING,
    Tag.RECHECK_MISSING,
    Tag.RECHECK_PASSED,
    Tag.RECHECK_SKIPPED,
    Tag.RUN_WAITING,
}


def act(path: pathlib.Path, *argv: str) -> tuple[int, str]:
    """Run ``act-slot`` on the ledger, the clock at ``NOW``.

    Args:
        path: the ledger.
        *argv: the slot, the agent, the task and more.

    Returns:
        The status and what it printed.
    """
    return ran(cli.main, ["act-slot", str(path), *argv], ready())


def idle(head: str, task: str) -> slot_states.SlotIdle:
    """Make an idle slot.

    Args:
        head: the item it is given.
        task: the item it was last given.

    Returns:
        The state.
    """
    return slot_states.SlotIdle(
        ledger="L", slot="s", task=task, worktree="-", free=NOW - NOW, head=head
    )


class Assign(unittest.TestCase):
    """The machine gives an idle slot the head, and ``act-slot`` records it."""

    def test_the_machine_assigns_an_idle_slot(self) -> None:
        """The tag's rule is the action, not a line to read."""
        assert_that(machine.next_rule(idle("o/r#8", "-")).do, equal_to(Verb.ASSIGN))

    def test_the_brief_resumes_the_slot_s_own_worker_on_its_task(self) -> None:
        """The head is the slot's task: resume; another: start a worker."""
        for task, how in (("o/r#8", "resume"), ("o/r#5", "start")):
            assert_that(slot_states.brief(idle("o/r#8", task)), contains_string(how))

    def test_act_slot_sets_the_row_and_keeps_the_others(self) -> None:
        """The slot's row names the agent, the task, the time and the worktree."""
        other = row("opus2 worker-a o/r#5", 30)
        path = ledger(self, row("opus1 - o/r#4", 150), other, "# note\n")
        code, out = act(path, "opus1", "worker-b", "o/r#8", "--worktree", "/w/q8")
        assert_that((code, out), equal_to((0, "Done(do=<Action.ASSIGN: 30>)\n")))
        taken = "\t".join(("opus1", "worker-b", "o/r#8", NOW.isoformat(), "/w/q8"))
        assert_that(path.read_text(), equal_to(f"{taken}\n{other}# note\n"))

    def test_act_slot_refuses_a_held_slot_and_one_not_in_the_ledger(self) -> None:
        """An agent, a poller, or no row: nothing is written, the status is 1."""
        tree = scratch(self)
        poller(self, tree)
        rows = (
            row("opus1 worker-a o/r#5", 30),
            row("opus2 - o/r#6", 150, str(tree)),
        )
        path = ledger(self, *rows)
        for slot in ("opus1", "opus2", "opus3"):
            code, out = act(path, slot, "worker-b", "o/r#8")
            assert_that(code, equal_to(1))
            assert_that(out, contains_string(f"slot {slot} is held or not in"))
        assert_that(path.read_text(), equal_to("".join(rows)))

    def test_act_slot_says_a_ledger_it_cannot_read(self) -> None:
        """No file: the status is 1 and why is said."""
        code, out = act(scratch(self) / "none.tsv", "opus1", "worker-b", "o/r#8")
        assert_that(code, equal_to(1))
        assert_that(out, contains_string("cannot read the slot ledger"))

    def test_a_write_the_system_refuses_is_a_failure(self) -> None:
        """A directory cannot be written as the ledger."""
        with self.assertRaises(outcomes.Failure):
            slots.write_ledger(scratch(self), "x")


class Unreadable(unittest.TestCase):
    """A ledger or a row that cannot be read is said, never skipped."""

    def test_a_row_of_other_than_five_fields_or_no_zone_or_no_name(self) -> None:
        """Each is a FILE_BUG line naming the row; a good row still counts."""
        bad = ("opus1\t-\t-\n", "opus2\t-\t-\t2026-12-09T09:00:00\t-\n")
        nameless = "\t".join(("", "-", "-", NOW.isoformat(), "-")) + "\n"
        path = ledger(self, *bad, nameless, row("opus3 - -", 150))
        lines = following(cli.main, path, 8)[1]
        assert_that(lines[0], starts_with("IDLE SLOT: free for 150 minutes"))
        filed = [x for x in lines if x.startswith(f"{path}: FILE_BUG: ")]
        assert_that(len(filed), equal_to(3))
        assert_that(filed[0], contains_string("SLOTS field row held"))

    def test_a_ledger_that_cannot_be_read(self) -> None:
        """A missing file is one line, with why."""
        path = scratch(self) / "none.tsv"
        _, lines = following(cli.main, path, 8)
        assert_that(lines[0], starts_with(f"{path}: FILE_BUG: "))
        assert_that(lines[0], contains_string("No such file"))

    def test_no_ledger_no_slot_line(self) -> None:
        """Without ``--slots`` nothing is read and nothing said."""
        options = argparse.Namespace(slots="")
        assert_that(slots.lines(options, []), equal_to(""))


class EveryLine(unittest.TestCase):
    """Every state ``next`` can print has its line (pitboss#712: the check vanished)."""

    def test_every_state_but_the_silent_ones_has_a_line(self) -> None:
        """A state with no case in ``brief_of`` fails here: the idle slot included."""
        unsaid = {tag for tag, state in every() if brief_of(state) is None}
        assert_that(unsaid, equal_to(SILENT))

    def test_the_idle_slot_line_is_the_one_next_prints(self) -> None:
        """Its line starts with the words of pitboss#712 and names the action."""
        said = [brief_of(x) for t, x in every() if t is Tag.SLOT_IDLE]
        assert_that(said[0], instance_of(str))
        assert_that(str(said[0]), starts_with("IDLE SLOT: free for 120 minutes, head"))
        assert_that(str(said[0]), contains_string(" -> ASSIGN: slot "))
