"""A ``Bad``'s text names its source by name (keyword: trust).

Each test compares the text and asks whether it holds a ``<``, and says only those
answers, so a failure's report holds no ``<...>`` text either.

``check-ready`` prints it in its trust log, and a PR body's evidence holds that log:
GitHub rewrites ``<...>`` text in a body, so an enum's repr, ``<Source.COMMENTS:
3>``, broke the digest of the block that held it (pitboss#732).
"""

import unittest

from hamcrest import assert_that, equal_to

from pitboss import vouching
from pitboss.bad import Bad
from pitboss.kinds import Source


class TestBadText(unittest.TestCase):
    """What a ``Bad`` says, whatever it holds."""

    def test_source_field_and_value(self) -> None:
        """The source by name, then the field and the value as Python writes them."""
        said = str(Bad(Source.COMMENTS, "json", "x"))
        found = (said == "COMMENTS, 'json', 'x'", "<" in said)
        assert_that(found, equal_to((True, False)))

    def test_any_arguments(self) -> None:
        """No argument, or a value that is no text, is said too."""
        said = str(Bad(Source.ISSUE, "read", ("a/b", 3)))
        found = (str(Bad()) == "", said == "ISSUE, 'read', ('a/b', 3)", "<" in said)
        assert_that(found, equal_to((True, True, False)))

    def test_the_trust_log(self) -> None:
        """Comments that cannot be read are said with no ``<``."""
        log = vouching.trust_log("x", [])
        line = "comments not read for trust: COMMENTS, 'json', 'x'"
        assert_that((log == [line], "<" in log[0]), equal_to((True, False)))
