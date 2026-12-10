"""A read gh refused is a refused read with its path, not a parse bug (pitboss#690)."""

import dataclasses
import unittest
from collections.abc import Sequence

from pitboss import briefs, refusal, runner
from pitboss import states as s
import pitboss.handles as handles
import pitboss.kinds as kinds
from pitboss.kinds import Action as Verb, Tag

from . import doubles, shapes, world
from . import patterns as pat

# pwa#362 names ``rp#898``, which pitboss reads as bats-lang/rp: the session refused it.
REFUSED_PATH = "repos/bats-lang/rp/issues/898"
REFUSED_SAID = (
    "gh: GitHub access to this repository is not enabled for this session. (HTTP 403)"
)
RP = handles.Ref(repo="bats-lang/rp", number=898)


def refusing(args: Sequence[str]) -> str:
    """Refuse every read as the session's proxy does.

    Args:
        args: the arguments of ``gh``.

    Returns:
        Never.
    """
    return doubles.fail(1, REFUSED_SAID)


def refused() -> s.PullState | kinds.Unparseable:
    """Parse a PR that waits for an item whose read was refused.

    Returns:
        The state.
    """
    texts = world.pull_texts()
    items = [(RP, runner.get(refusing, REFUSED_PATH))]
    return shapes.parse_texts(dataclasses.replace(texts, blockers=items))


class TestRefusedRead(unittest.TestCase):
    """A read gh refused is no parse bug (pitboss#690)."""

    def test_is_a_refused_read(self) -> None:
        """The state is a refused read, naming the path and what gh said."""
        found = refused()
        pat.typed(found, Tag.UNREAD)
        pat.same(getattr(found, "value"), REFUSED_PATH)
        pat.same(getattr(found, "source"), kinds.Source.ISSUE)
        pat.has(getattr(found, "said"), "not enabled for this session")

    def test_is_no_parse_bug(self) -> None:
        """Its action files nothing in pitboss: it is the refusal, said."""
        found = refused()
        pat.next_is(found, Verb.READ_REFUSED)
        outcome, writes = pat.ran(Verb.READ_REFUSED, found)
        pat.same(writes, [])
        pat.has(getattr(outcome, "why"), REFUSED_PATH)

    def test_brief_names_the_path(self) -> None:
        """The line says the path read and gh's words."""
        line = briefs.brief(refused())
        pat.has(line, REFUSED_PATH)
        pat.has(line, "(HTTP 403)")

    def test_a_failed_read_keeps_gh_form(self) -> None:
        """A failed read keeps gh's own form for readers that match it."""
        text = runner.get(lambda a: doubles.fail(1, "gh: Not Found (HTTP 404)"), "a/b")
        pat.same(text, "gh: a/b: Not Found (HTTP 404)")

    def test_described_as_unread(self) -> None:
        """The state's own line is ``Unread`` with the path and gh's words."""
        found = refused()
        assert isinstance(found, kinds.Unparseable)
        line = refusal.described(found)
        pat.has(line, f"Unread(source=ISSUE, path={REFUSED_PATH}, said=GitHub access")
