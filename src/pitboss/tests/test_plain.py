"""The reporter the PR's evidence runs the tests with (keyword: plain-report)."""

import io
import unittest

from hamcrest import assert_that, equal_to

from .plain import reporter


class TestPlain(unittest.TestCase):
    """The report has no colour codes."""

    def test_a_pass_is_said_in_plain_text(self) -> None:
        """The run's last line is ``PASSED`` and its count, nothing around them."""
        made = reporter()
        out = io.StringIO()
        setattr(made, "stream", out)
        case = unittest.FunctionTestCase(lambda: None)
        for step, args in [
            ("startTestRun", ()),
            ("startTest", (case,)),
            ("addSuccess", (case,)),
            ("stopTest", (case,)),
            ("stopTestRun", ()),
        ]:
            getattr(made, step)(*args)
        assert_that(out.getvalue().splitlines()[-1], equal_to("PASSED (successes=1)"))
