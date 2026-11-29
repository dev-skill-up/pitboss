"""The package says its version."""

import unittest

import pitboss


class TestInit(unittest.TestCase):
    """Init."""

    def test_version(self) -> None:
        """Version."""
        self.assertTrue(pitboss.__version__)
