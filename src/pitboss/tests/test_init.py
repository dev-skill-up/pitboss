"""The package says its version."""

import unittest

import pitboss


class TestInit(unittest.TestCase):
    def test_version(self) -> None:
        self.assertTrue(pitboss.__version__)
