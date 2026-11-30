"""The state is a total function of the facets: every value of each has a row."""

import unittest

from hamcrest import assert_that, equal_to

from pitboss import parse


class TestTotal(unittest.TestCase):
    """Total."""

    def test_every_facet_value_has_a_row(self) -> None:
        """Every value of every facet has a row in each table that reads it."""
        missing = [
            (kind.__name__, value.name)
            for rows, kind in parse.TOTAL
            for value in kind
            if value not in rows
        ]
        assert_that(missing, equal_to([]))

    def test_no_table_has_a_row_for_a_value_that_is_not_a_facet(self) -> None:
        """A row names a value of its facet."""
        extra = [
            (kind.__name__, value)
            for rows, kind in parse.TOTAL
            for value in rows
            if not isinstance(value, kind)
        ]
        assert_that(extra, equal_to([]))
