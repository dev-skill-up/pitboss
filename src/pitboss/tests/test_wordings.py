"""Every wording a ticket states its dependency in names its items (pitboss#559).

The samples are lines of open tickets of bats-lang, as they are written there; a
wording that was found only inside a sentence has those words as a sentence of
their own, since a wording inside a sentence is ordinary text (pitboss#597).
"""

import unittest
from collections.abc import Mapping, Sequence

from pitboss import blocking
from pitboss import facet_types as fc
from pitboss import handles

from .patterns import same

BATS = "bats-lang/bats"
QUIRE = "bats-lang/quire"
Sample = tuple[str, Sequence[tuple[str, int]]]

SAMPLES: Mapping[fc.Wording, Sample] = {
    fc.Wording.CANNOT_BE_WORKED_ON_UNTIL: (
        "This ticket cannot be worked on until bats-lang/bats#476 is resolved.",
        [(BATS, 476)],
    ),
    fc.Wording.UNTIL_CANNOT_BE_WORKED_ON: (
        "Until bats-lang/repository-prototype#369 is done this ticket cannot be "
        "worked on.",
        [("bats-lang/repository-prototype", 369)],
    ),
    fc.Wording.DEPENDS_ON: (
        "Depends on (worked after they merge): bats-lang/bats#546 (the runner), "
        "bats-lang/repository-prototype#524 (package-check.yml runs it with no "
        "run.sh).",
        [(BATS, 546), ("bats-lang/repository-prototype", 524)],
    ),
    fc.Wording.DEPENDENCY: (
        "Piece of bats-lang/quire#608. Dependency: quire#849 merged. Removal "
        "ticket of the additive change (priority p2 per quire#822).",
        [("bats-lang/quire", 849)],
    ),
    fc.Wording.WORKED_AFTER: ("Worked after #543 has merged.", [(QUIRE, 543)]),
    fc.Wording.DO_AFTER: (
        "Do, after the bats commit with bats#386 is the pinned compiler "
        "(`.github/bats-version`): delete the Python copy and its runner.",
        [(BATS, 386)],
    ),
    fc.Wording.NOT_STARTED_WHILE: (
        "Not started while quire's `.github/workflows/check.yml` on main lacks the "
        "step (quire#1104 not merged).",
        [("bats-lang/quire", 1104)],
    ),
    fc.Wording.NOT_STARTED_BEFORE: (
        "- Not started before bats-lang/bridge#267 has merged and is published.",
        [("bats-lang/bridge", 267)],
    ),
    fc.Wording.NOT_STARTED_UNTIL: (
        "Done-when: the form is gone. Not started until bats-lang/array#82 is "
        "published and no dependent's newest archive uses it.",
        [("bats-lang/array", 82)],
    ),
    fc.Wording.NOT_BEFORE: (
        "Not before pwa#203 and pwa#189 have removed the older forms, which share "
        "its code.\n\nRefs bats-lang/pwa#205.",
        [("bats-lang/pwa", 189), ("bats-lang/pwa", 203)],
    ),
    fc.Wording.WAITS_FOR: (
        "**Waits for (open, not quire's work):** "
        "bats-lang/repository-prototype#520 (a workflow that cancels the runs). "
        "Not started until it is merged.",
        [("bats-lang/repository-prototype", 520)],
    ),
    fc.Wording.BLOCKED_BY: (
        "Priority p2. Blocked by bats#550 (hash each file once per run); from "
        "sha256#61's research.",
        [(BATS, 550)],
    ),
    fc.Wording.BLOCKED_ON: (
        "## Blocked on\n\nbats-lang/css#104 (a layout-3 walk with plain "
        "selectors). Not started until css publishes it.\n\n## Done when\n\nx#5",
        [("bats-lang/css", 104)],
    ),
    fc.Wording.BLOCKED_UNTIL: (
        "Blocked until bats-lang/bats#12 has merged.",
        [(BATS, 12)],
    ),
    fc.Wording.HELD_BY: (
        "The change cannot be done with the current compiler. Held by "
        "bats-lang/bats#660.\n\n## Done-when",
        [(BATS, 660)],
    ),
    fc.Wording.ONCE_MERGED: (
        "Removes the form. Once bats-lang/quire#1115 has merged (overlap rule, "
        "repository-prototype#681), it is removed.",
        [("bats-lang/quire", 1115)],
    ),
}

NOT_A_DEPENDENCY = [
    "Depends on nothing.",
    "Depends on: nothing. Blocks: repository-prototype#520, then quire#729.",
    "Needed by quire#943 (p0). Piece of quire#646 (the umbrella).",
    "process#81 removes the old form and is blocked until quire has moved.",
    "Reword it so it does not depend on another repository's state, or leave it "
    "once quire#253 is merged.",
    "Split from quire#1066 (the SVG-paint row was held by css, so #1066 merges).",
    "A flag that holds #5 once.",
    "## Not before\n\nEvery dependent has moved. See #7.",
    "Not started while a dependent's newest archive calls the old form.",
    # Inside a sentence: what holds a file, a step, a quote (pitboss#597).
    "Done-when: the form is gone; not started until bats-lang/array#82 is published.",
    "The change cannot be done with the current compiler and is held by bats#660.",
    "Removes the form once bats-lang/quire#1115 has merged (overlap rule).",
    "Quire check.yml is held by templates (#651), so the fix is a template: "
    "quire#1243 form.",
    "PR #3: in the merge queue or bound for it; wait for the queue",
    "ticket #1353: wait for PR #1367",
    "Blocked on: bats#879 is not needed unless the file is a template.",
    "`Blocked by #5`, a quote.\n\n```\nBlocked by #6\n```\n\n> Blocked by #8",
    "| #1279 | Blocked on bats#667 |",
]


def pairs(refs: Sequence[handles.Ref]) -> Sequence[tuple[str, int]]:
    """Say items as their repository and number.

    Args:
        refs: the items.

    Returns:
        Each as a pair.
    """
    return [(r.repo, r.number) for r in refs]


class TestWordings(unittest.TestCase):
    """The wordings."""

    def test_every_wording_has_a_sample(self) -> None:
        """A wording of the closed type has a sample, and a pattern."""
        same(set(SAMPLES), set(fc.Wording))
        same(set(blocking.PHRASES), set(fc.Wording))

    def test_each_wording_names_its_items(self) -> None:
        """A text in each wording names exactly the items it waits for."""
        for wording, (text, wanted) in SAMPLES.items():
            found = {w for w, p in blocking.PHRASES.items() if p.search(text)}
            with self.subTest(wording=wording.name):
                same(wording in found, True)
                same(pairs(blocking.stated(text, QUIRE)), wanted)

    def test_no_wording_no_dependency(self) -> None:
        """What is not a stated dependency, or states one on no item, names none."""
        for text in NOT_A_DEPENDENCY:
            with self.subTest(text=text):
                same(blocking.stated(text, "o/r"), [])


Address = tuple[str, str, Sequence[tuple[str, int]]]

ADDRESSES: Mapping[str, Address] = {
    "a bare number is of the text": ("Depends on #9.", "o/r", [("o/r", 9)]),
    "a name is of the owner of the text": (
        "Depends on bats#9.",
        "o/r",
        [("o/bats", 9)],
    ),
    "a list goes on in the repository it named": (
        "Cannot be worked on until bats-lang/bats#276, #284 and #664, or #5.",
        QUIRE,
        [(BATS, 5), (BATS, 276), (BATS, 284), (BATS, 664)],
    ),
    "a number after words is of the text": (
        "Depends on bats-lang/bats#276 (the lint) and the other, #284.",
        QUIRE,
        [(BATS, 276), (QUIRE, 284)],
    ),
    "a first bare number is of the text": (
        "Depends on #3, bats-lang/bats#4, #5.",
        QUIRE,
        [(BATS, 4), (BATS, 5), (QUIRE, 3)],
    ),
    "notes in parentheses do not end a list": (
        "Waits for bats-lang/pwa#90 (a, b), #91 (c d), and #93.",
        QUIRE,
        [("bats-lang/pwa", 90), ("bats-lang/pwa", 91), ("bats-lang/pwa", 93)],
    ),
    "a number named in full elsewhere is of that repository": (
        "Once Renovate is installed (repository-prototype#369), do it. "
        "Until #369 is done this ticket cannot be worked on.",
        "bats-lang/bridge",
        [("bats-lang/repository-prototype", 369)],
    ),
    "a number named in two repositories is of the text": (
        "Depends on bats#5, pwa#5 and, apart, #5.",
        QUIRE,
        [(BATS, 5), ("bats-lang/pwa", 5), (QUIRE, 5)],
    ),
    "a semicolon ends the clause unless it is in parentheses": (
        "Blocked by bats#550 (a; b), #1; from sha256#61's research; #2.",
        "o/r",
        [("o/bats", 1), ("o/bats", 550)],
    ),
    "a note right after an item names none": (
        "Depends on **bats#488** (PR #679 (of #3), or #4), bats#5 (x) (y #6).",
        "o/r",
        [("o/bats", 5), ("o/bats", 488)],
    ),
    "a note after other words names its items": (
        "Dependency: pwa#230 merged (and pwa#231 for the prerequisites check).",
        "o/r",
        [("o/pwa", 230), ("o/pwa", 231)],
    ),
    "an item is named once": (
        "Depends on #3.\n\nBlocked by #3.\n\n## Blocked on\n\n#3",
        "o/r",
        [("o/r", 3)],
    ),
    "a sentence ends the clause": (
        "Cannot be worked on until bats-lang/pwa#340 is merged. From #645.",
        "o/r",
        [("bats-lang/pwa", 340)],
    ),
}


CONDITIONS: Mapping[str, Sequence[str]] = {
    "Not started while a dependent still calls the old form. Done when: x": [
        "a dependent still calls the old form"
    ],
    "## Not before\n\nEvery dependent has moved. A dependent moves in a PR.": [
        "Every dependent has moved"
    ],
    "Depends on nothing for the program (the other ticket).": [],
    "Not started before that is published.": [],
    'Quoted: "This ticket cannot be worked on until piece 2 is resolved."': [],
    "Dependency: bridge's new form is published. No relock is needed.": [],
    "The first is held by a view. Worked after it has merged.": [],
    "Depends on #5. Not started while a caller remains.": ["a caller remains"],
    "Not started while a caller remains. Blocked by x. Blocked by x.": [
        "a caller remains",
        "x",
    ],
}


class TestConditions(unittest.TestCase):
    """The dependencies that name no item."""

    def test_each_text_says_its_conditions(self) -> None:
        """A condition is the words of a wording with no item; some words are none."""
        for text, wanted in CONDITIONS.items():
            with self.subTest(text):
                same(blocking.conditions(text), wanted)


class TestAddresses(unittest.TestCase):
    """What an address names."""

    def test_each_text_names_its_items(self) -> None:
        """Each text names the items of its clauses, and no other."""
        for name, (text, repo, wanted) in ADDRESSES.items():
            with self.subTest(name):
                same(pairs(blocking.stated(text, repo)), wanted)
