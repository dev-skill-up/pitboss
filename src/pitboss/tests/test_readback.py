"""The one reader of what GitHub shows of a write."""

import functools
import json
import unittest
from collections.abc import Callable, Mapping, Sequence

from pitboss import actions, readback
from pitboss.kinds import Action as Verb

from .patterns import same

W = actions.Write(do=Verb.REVIEW, text="a", body="a", number=1)
PULL = '{"head": {"sha": "s"}, "base": {"ref": "main"}}'
Read = Callable[[str], object]
number: Read = functools.partial(readback.number, name="n")
counted: Read = functools.partial(readback.count_where, name="body", value=" a")
field: Read = functools.partial(readback.field, name="a")

# Each text, how it is read, and what it shows.
SHOWN: Sequence[tuple[str, Read, object]] = [
    ("HTTP 404", readback.rows, []),
    ('{"a": 1}', readback.rows, [{"a": 1}]),
    (json.dumps([[{"a": 1}], [{"a": 2}]]), readback.rows, [{"a": 1}, {"a": 2}]),
    ("[[1]]", field, None),
    (json.dumps([[{"body": "a\n"}, {"body": "b"}, 3]]), counted, 1),
    ('{"n": true}', number, 0),
    ('{"n": 4}', number, 4),
    ('{"n": "4"}', number, 0),
    (PULL, readback.ends, ("s", "main")),
    ("[]", readback.ends, ("", "")),
    ('{"head": 1, "base": 2}', readback.ends, ("", "")),
    ('{"behind_by": 0}', readback.caught_up, 1),
    ('{"behind_by": 2}', readback.caught_up, 0),
    ("abc\trefs/heads/b\n", readback.remote_sha, "abc"),
    ("", readback.remote_sha, ""),
]
READERS: Mapping[str, tuple[readback.Reader, str, int]] = {
    "merged": (readback.merged, '{"merged": true}', 1),
    "merged as a number": (readback.merged, '{"merged": 1}', 0),
    "ready": (readback.ready, '{"draft": false}', 1),
    "commented": (readback.commented, '[{"body": "a"}]', 1),
    "described": (readback.described, '{"body": "a"}', 1),
    "listed": (readback.listed, "[[1, 2]]", 2),
    "titled": (readback.titled, '[{"title": "a"}]', 1),
    "dispatched": (readback.dispatched, '{"total_count": 3}', 3),
}


class TestReadback(unittest.TestCase):
    """Readback."""

    def test_what_an_answer_shows_and_what_text_that_is_no_answer_shows(self) -> None:
        """Each text is read as the answer it is, or shows nothing."""
        for text, read, wanted in SHOWN:
            with self.subTest(text=text):
                same(read(text), wanted)

    def test_each_reader_counts_what_the_write_says(self) -> None:
        """A reader is 1 or a count when the write is shown, else 0."""
        for name, (read, text, wanted) in READERS.items():
            with self.subTest(name):
                same(read(text, W), wanted)
