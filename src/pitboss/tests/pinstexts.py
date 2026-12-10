"""Texts of the files ``lint pins`` is run over (keyword: lint-pins).

The cases are bats-lang/bats ``tests/check-pins/check.sh``'s, the texts written as
it writes them.
"""

SHA = "11d5960a326750d5838078e36cf38b85af677262"
DIGEST = "0123456789abcdef" * 4
NAME = "w.yml"
EXACT = """{
  "name": "x",
  "devDependencies": {
    "jsdom": "24.1.3",
    "fake-indexeddb": "6.2.5"
  }
}"""
RANGED = """{
  "dependencies": {
    "semver": "^7.8.5"
  }
}"""


def steps(text: str) -> str:
    """Put lines among a job's steps, as ``check.sh``'s ``steps`` does.

    Args:
        text: the lines.

    Returns:
        A workflow: the lines start at line 4.
    """
    return "jobs:\n  j:\n    steps:\n" + text


def run(command: str) -> str:
    """Make a step that runs a command on its line (line 4).

    Args:
        command: the command.

    Returns:
        The workflow.
    """
    return steps("      - run: " + command)


def block(lines: str) -> str:
    """Make a step that runs a block of lines (from line 6).

    Args:
        lines: the lines.

    Returns:
        The workflow.
    """
    return steps("      - name: x\n        run: |\n" + lines)
