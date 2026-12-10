"""Runners are named, and node, java and python versions exact (keyword: lint-pins).

Each case is ``check.sh``'s: a text, and for a refused one the line it names.
"""

import unittest

from .pinstexts import SHA
from .pinsasserts import assert_refused, clean, each, refused_at
from .pinsworld import one

IMAGES = {
    "image": "  j:\n    runs-on: ubuntu-24.04",
    "image-quoted": "  j:\n    runs-on: 'ubuntu-24.04'",
    "image-expression": "  j:\n    runs-on: ${{ matrix.os }}",
    "image-matrix": (
        "    strategy:\n      matrix:\n        os: [ubuntu-24.04, macos-14]"
    ),
    "latest-comment": "    runs-on: ubuntu-24.04 # not ubuntu-latest",
    "latest-comment-line": "    # runs-on: ubuntu-latest\n    runs-on: ubuntu-24.04",
    "latest-name": "    name: ubuntu-latest checks\n    latest: yes",
    "latest-longer": "    runs-on: ubuntu-latest-x",
    "list-then-key": "    runs-on:\n      - ubuntu-24.04\n    name: ubuntu-latest",
}
LATEST = {
    "runs-on-latest": ("  j:\n    runs-on: ubuntu-latest", 2),
    "runs-on-macos": ("    runs-on: macos-latest", 1),
    "runs-on-windows": ("    runs-on: windows-latest", 1),
    "runs-on-quoted": ('    runs-on: "ubuntu-latest"', 1),
    "runs-on-flow": ("    runs-on: [self-hosted, ubuntu-latest]", 1),
    "runs-on-list": ("    runs-on:\n      - ubuntu-24.04\n      - ubuntu-latest", 3),
    "matrix-os": ("      matrix:\n        os: [ubuntu-24.04, ubuntu-latest]", 2),
    "matrix-include": ("        include:\n          - os: ubuntu-latest", 2),
    "matrix-os-list": ("        os:\n          - macos-latest", 2),
}
INPUT = "    inputs:\n      node-version:\n        description: the version\n"
VERSIONS = {
    "node-exact": (
        f"      - uses: actions/setup-node@{SHA} # v4\n"
        "        with:\n          node-version: 22.23.3"
    ),
    "node-quoted": '          node-version: "22.23.3"',
    "java-exact": "          java-version: '21.0.12+8.0.LTS'",
    "python-exact": "          python-version: 3.12.1",
    "prerelease": "          node-version: 23.0.0-rc.1",
    "node-file": "          node-version-file: .nvmrc",
    "java-file": "          java-version-file: .java-version",
    "version-expression": "          node-version: ${{ inputs.node-version }}",
    "version-comment": "          node-version: 22.23.3 # not >=18",
    "version-text": "      - name: node-version: 22",
    "input-default": INPUT + '        default: "22.23.3"\n    other: x',
    "input-no-default": INPUT + "    other: x",
    "default-elsewhere": INPUT + "      other:\n        default: 22",
    "input-other-key": INPUT + "        required: true",
}
INEXACT = {
    "node-major": "22",
    "node-major-quoted": '"22"',
    "node-minor": "22.23",
    "node-x": "22.x",
    "node-x-patch": "22.23.x",
    "node-lts": "lts/*",
    "node-latest": "latest",
    "node-range": "'>=20'",
    "node-caret": "^22.0.0",
    "node-list": "[18, 20]",
    "node-empty-suffix": "22.23.3+",
    "node-v": "v22.23.3",
}


class TestRunners(unittest.TestCase):
    """A runner label that moves is refused: ``runs-on``, a matrix's ``os``."""

    def test_named_images_pass(self) -> None:
        """Named images pass."""
        each(self, IMAGES, clean)

    def test_a_latest_label_is_refused(self) -> None:
        """A latest label is refused."""
        each(self, LATEST, refused_at("-latest label"))


class TestVersions(unittest.TestCase):
    """A node, java or python version is exact, an input's default too."""

    def test_exact_versions_pass(self) -> None:
        """Exact versions pass."""
        each(self, VERSIONS, clean)

    def test_a_version_that_is_not_exact_is_refused(self) -> None:
        """A version that is not exact is refused."""
        for case, value in INEXACT.items():
            with self.subTest(case):
                linted = one("          node-version: " + value)
                assert_refused(linted, value + " is not an exact version", "w.yml:1")

    def test_java_and_python_versions_are_exact(self) -> None:
        """Java and python versions are exact."""
        for key, value in (("java", "21"), ("python", "'3.12'")):
            with self.subTest(key):
                linted = one(f"          {key}-version: {value}")
                assert_refused(linted, "exact version", "w.yml:1")

    def test_an_input_default_is_exact(self) -> None:
        """An input default is exact."""
        linted = one(INPUT + '        default: "22"')
        assert_refused(linted, '"22" is not an exact version', "w.yml:4")
