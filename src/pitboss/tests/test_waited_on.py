"""Which addresses of a Depends-on clause are waited on (pitboss#758).

``data/waited_on.json`` holds every clause that names an address, of the body and
each comment of every open ticket and PR of bats-lang and of pitboss at the time it
says. ``before`` is what the code before pitboss#758 (82ade1d7) waited on, and
``explained`` is each of those that is in an explanation, with what it explains.
"""

import dataclasses
import json
import unittest
from collections.abc import Mapping, Sequence

from pitboss import blocking, handles

from .patterns import same
from .real import DATA

CLAUSES = DATA / "waited_on.json"

# The field of quire#1566 as it is written there.
MOVED = (
    "This ticket cannot be worked on until bats#812 merges: quire's "
    "`.github/bats-version` is then moved to that merge by the daily relock or by "
    "hand, and the cold run shows the effect (bats-lang/quire#285)."
)

# Each text, read in o/r, names an address in an explanation: #9.
EXPLAINED = {
    "after a colon": "Depends on x#1: the cold run shows it, #9.",
    "after a colon, at once": "Depends on x#1: #9 cites its run.",
    "in a note after other words": "Depends on x#1 merging (#9 needs it).",
    "after then and other words": "Depends on x#1, then the pin moves and #9 shows it.",
    "after where": "Depends on x#1, where the cold run is, #9.",
    "after which": "Depends on x#1 (a note), which in turn waits for #8, #9 and #7.",
    "after so": "Depends on x#1 merging, so the pin moves, and #9 closes.",
    "after from": "Depends on x#1 (a note), from #9, split from #8.",
    "after words with no list": "Depends on x#1 as the run of #9 says.",
    "in a later sentence": "Depends on x#1 (a note). x#9 moved only the close.",
    "in a later field": "Depends on x#1 (a note). **Depends on #9**.",
    "in a preface": "Depends on (worked after they merge, see #9): x#1.",
    "in a note before the list": "Blocked on the form (p2) (#9 was closed): x#1.",
}

# Each text, read in o/r, and the numbers of the items its list names.
LISTS: Mapping[str, tuple[str, Sequence[int]]] = {
    "commas and and": ("Depends on x#1, #2 and #3.", [1, 2, 3]),
    "a comma": ("Depends on x#1, y#2.", [1, 2]),
    "or": ("Depends on x#1 or #2.", [1, 2]),
    "spaces": ("Depends on x#1 #2.", [1, 2]),
    "and with more words": ("Depends on x#1, as well as the PR y#2.", [1, 2]),
    "notes": ("Depends on x#1 (PR 5), y#2 (a; b) and z#3 (c).", [1, 2, 3]),
    "what each does": ("Blocked until x#1 lands, then y#2 and z#3 close.", [1, 2, 3]),
    "a member with no address": ("Depends on x#1, the env one and y#2.", [1, 2]),
    "a colon after no address": ("Depends on the new form: x#1, y#2.", [1, 2]),
    "a colon after one more": (
        "Blocked on x#1 and on every dependent having moved (a note): y#2 and z#3.",
        [1, 2, 3],
    ),
    "the first in a note": (
        "Not started until the action (piece 2 of x#1) is done and y#2 is merged.",
        [1, 2],
    ),
    "a note before a colon that explains": (
        "Not started while main lacks the step (x#1 not merged): the lint needs it.",
        [1],
    ),
    "a note that goes on with the list": ("Blocked by x#1 (and y#2).", [1, 2]),
    "links": ("Depends on [x#1](http://h/1), [y#2](http://h/2).", [1, 2]),
    "rows": ("## Blocked on\n\n- x#1: it adds it\n- the form (y#2)\n", [1, 2]),
    "numbered rows": ("## Blocked on\n\n1. x#1: why\n2. y#2, so #9\n", [1, 2]),
}

# The marks and words that join an item to the one before it.
LINKS = (
    *(",", " and", " or", " &", " /", ", then", ", as well as", " and on", ", the PR"),
    *(" +", " plus", " together with", ", along with"),
)

# The words that open an explanation of the item before them.
OPENERS = ("which", "whose", "where", "from", "then", "so", "because", "since", "as")

# A condition whose only address is in an explanation is still a condition. The second
# has its items in the rows of the next paragraph, as array#67 has: they are not read.
CONDITIONS = (
    "a caller of the old form remains, as #9 says",
    "the callers of the old form (all p2; #9 was closed):",
)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Clause:
    """A clause of an open ticket or PR.

    Attributes:
        name: the item, which of its texts, and the wording.
        repo: the repository of the item.
        words: the clause.
        repositories: the repository the text means by each number it names in full.
        before: what the code before pitboss#758 waited on.
        explained: those of ``before`` that are in an explanation, and what of.
    """

    name: str
    repo: str
    words: str
    repositories: Mapping[int, str]
    before: Sequence[str]
    explained: Mapping[str, str]


def clauses() -> Sequence[Clause]:
    """Read the clauses of the open tickets and PRs.

    Returns:
        Each clause that names an address.
    """
    return [
        Clause(
            name=f"{x['item']} {x['text']} {x['wording']}",
            repo=x["item"].split("#")[0],
            words=x["clause"],
            repositories={int(n): r for n, r in x["named"].items()},
            before=x["before"],
            explained=x["explained"],
        )
        for x in json.loads(CLAUSES.read_text(encoding="utf-8"))["clauses"]
    ]


def waited(each: Clause) -> str:
    """Read what a clause waits on.

    Args:
        each: the clause.

    Returns:
        Each item's address, in the order of ``Clause.before``.
    """
    found = blocking.refs_in(each.words, each.repo, each.repositories)
    return handles.waits_of(found)


def waited_numbers(text: str) -> Sequence[int]:
    """Read the numbers of the items a text of o/r waits on.

    Args:
        text: the text.

    Returns:
        Each number, in order.
    """
    return sorted(r.number for r in blocking.stated(text, "o/r"))


class TestExplanation(unittest.TestCase):
    """An address in an explanation is not waited on."""

    def test_where_the_effect_is_seen(self) -> None:
        """quire#1566 waits on bats#812 alone."""
        found = [(r.repo, r.number) for r in blocking.stated(MOVED, "bats-lang/quire")]
        same(found, [("bats-lang/bats", 812)])

    def test_each_explanation(self) -> None:
        """Each text waits on x#1 alone."""
        for name, text in EXPLAINED.items():
            with self.subTest(name):
                same(waited_numbers(text), [1])

    def test_each_word_that_opens_one(self) -> None:
        """What follows the word is not in the list, though a comma joins it."""
        for word in OPENERS:
            with self.subTest(word):
                same(waited_numbers(f"Depends on x#1, {word} it is told, #9."), [1])

    def test_a_condition_with_an_explanation(self) -> None:
        """No item is waited on, so the words are the condition."""
        for words in CONDITIONS:
            with self.subTest(words):
                text = f"Blocked on {words}"
                same(waited_numbers(text), [])
                same(blocking.conditions(text), [words])


class TestList(unittest.TestCase):
    """Every item of a list is waited on."""

    def test_each_list(self) -> None:
        """Each text waits on every item its list names, and on no other."""
        for name, (text, wanted) in LISTS.items():
            with self.subTest(name):
                same(waited_numbers(text), wanted)

    def test_each_link(self) -> None:
        """Each joins an item to the one before it."""
        for link in LINKS:
            with self.subTest(link):
                same(waited_numbers(f"Depends on x#1 (a note){link} **y#2**."), [1, 2])


class TestOpenItems(unittest.TestCase):
    """The clauses of every open ticket and PR."""

    def test_only_explained_addresses_are_dropped(self) -> None:
        """Each waits on what it did, but for the addresses in an explanation."""
        for each in clauses():
            with self.subTest(each.name):
                kept = [x for x in each.before if x not in each.explained]
                same(waited(each), ", ".join(kept))

    def test_each_explained_address_was_waited_on(self) -> None:
        """The data explains only addresses that were waited on."""
        for each in clauses():
            with self.subTest(each.name):
                same(set(each.explained) - set(each.before), set())
