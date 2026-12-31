"""What the parse reads of a PR's files for the markup-lines rule (pitboss#635).

The files answer is read whole, every file and every page; a ``.md`` or ``.rst``
row with no count is an input the parser names; an approval on record of a diff
that adds such a line grades nothing; and the subject records every ticket.
"""

import dataclasses
import json
import unittest

from pitboss import changes, facets, handles, kinds, parse, seen
from pitboss import facet_types as fc
from pitboss.bad import Bad

from . import world
from .cliworld import one_issue
from .patterns import same

UNCOUNTED = '[[{"filename": "a.md"}]]'
ROWS = [("src/x.py", 4), ("CLAUDE.md", 35), ("doc/a.RST", 1)]
ADDS = json.dumps([[{"filename": f, "additions": n} for f, n in ROWS]])


def looked(texts: seen.Texts) -> seen.Seen:
    """Read the answers of a PR before its state is named.

    Args:
        texts: what was fetched of it.

    Returns:
        What the parser reads.
    """
    return seen.look(json.loads(texts.pull)[0], texts, "o/r", parse.Gates())


class TestReads(unittest.TestCase):
    """What the parse reads on the paths this change moved or wrote."""

    def test_a_file_row_without_its_count_is_unparseable(self) -> None:
        """A .md row with no ``additions`` names the files answer and the field."""
        with self.assertRaises(Bad) as caught:
            changes.added_of(UNCOUNTED)
        same(caught.exception.args[:2], (kinds.Source.FILES, "additions"))

    def test_an_approval_on_record_grades_nothing(self) -> None:
        """The facet of an approval of a .md-adding diff is ``UNGRADED``."""
        texts = dataclasses.replace(world.pull_texts(), files=ADDS)
        found = facets.review_of(looked(texts))
        same(found, fc.Review.UNGRADED)

    def test_every_file_is_read(self) -> None:
        """Each file of the answer is named, not only the first."""
        same(changes.files_of(ADDS), ["src/x.py", "CLAUDE.md", "doc/a.RST"])

    def test_an_answer_that_is_no_json_names_the_files(self) -> None:
        """A files answer that is not JSON is an input of the files answer."""
        with self.assertRaises(Bad) as caught:
            changes.files_of("gh: Not Found")
        same(caught.exception.args[0], kinds.Source.FILES)

    def test_each_ticket_is_recorded(self) -> None:
        """The subject records the digest of every ticket the body fixes."""
        refs = [handles.Ref(repo="o/r", number=n) for n in (7, 8)]
        tickets = [(r, one_issue(r.number, "T", f"x{r.number}")) for r in refs]
        texts = dataclasses.replace(world.pull_texts(), tickets=tickets)
        found = looked(texts).subject.tickets
        same([r for r, _ in found], refs)
