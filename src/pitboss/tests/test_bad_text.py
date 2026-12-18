"""A ``Bad``'s text names its source by name (keyword: trust).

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
        assert_that(said, equal_to("COMMENTS, 'json', 'x'"))

    def test_any_arguments(self) -> None:
        """No argument, or a value that is no text, is said too."""
        found = (str(Bad()), str(Bad(Source.ISSUE, "read", ("a/b", 3))))
        assert_that(found, equal_to(("", "ISSUE, 'read', ('a/b', 3)")))

    def test_the_trust_log(self) -> None:
        """Comments that cannot be read are said with no ``<``."""
        log = vouching.trust_log("x", [])
        assert_that(
            log, equal_to(["comments not read for trust: COMMENTS, 'json', 'x'"])
        )
