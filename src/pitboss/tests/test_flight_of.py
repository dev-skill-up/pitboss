"""The labels answer of a repository is decoded once, at the edge (#722, in-flight)."""

import unittest

from hamcrest import assert_that, equal_to, has_properties

from pitboss import handles, in_flight
from pitboss.kinds import Source, Tag

READ = '[[{"name": "one-pr-in-flight"}], [{"name": "p2"}]]'
DECODED = {
    READ: handles.Declared(),
    '[[{"name": "p1"}, {"name": "p2"}]]': handles.Undeclared(labels=2),
    "[[]]": handles.Undeclared(labels=0),
}
GH_404 = "gh: repos/o/r/labels?per_page=100: Not Found (HTTP 404)"
UNREAD = {
    "x": Tag.UNPARSEABLE,
    '[[{"title": "p1"}]]': Tag.UNPARSEABLE,
    "{}": Tag.UNPARSEABLE,
    GH_404: Tag.UNREAD,
}


class TestFlightOf(unittest.TestCase):
    """One constructor for each case of the answer."""

    def test_a_readable_answer_is_declared_or_not(self) -> None:
        """The label among any page declares it; none, or no labels, does not."""
        for text, flight in DECODED.items():
            with self.subTest(text):
                assert_that(in_flight.flight_of(text), equal_to(flight))

    def test_an_unreadable_answer_is_a_problem_of_the_labels(self) -> None:
        """No JSON, a label with no name, no list, and gh's 404 are LABELS inputs."""
        for text, tag in UNREAD.items():
            with self.subTest(text):
                said: object = in_flight.instead(in_flight.flight_of(text), 8, ())
                assert_that(
                    said, has_properties(source=Source.LABELS, number=8, tag=tag)
                )
