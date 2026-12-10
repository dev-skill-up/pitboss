"""What ``lint pins`` says of a file (keyword: lint-pins).

The rules and their messages are ``bats check-pins``'s (bats-lang/bats
``src/pins.bats``): callers grep the messages, so each is kept word for word.
"""

import dataclasses
import enum
from collections.abc import Sequence


class Rule(enum.Enum):
    """What a refused line breaks, as the message it is refused with.

    A message with ``{}`` names the text of the line that breaks the rule.

    Attributes:
        USES_UNPINNED: a ``uses:`` not at a full commit.
        USES_UNCOMMENTED: a ``uses:`` at a commit with no version comment.
        LATEST_RUNNER: a ``-latest`` runner label.
        INEXACT_VERSION: a node, java or python version that is not exact.
        NPM_INSTALL: ``npm install`` or ``npm i``.
        NPX_UNPINNED: an ``npx`` of a package with no exact version.
        PNPM_UNFROZEN: ``pnpm install`` without ``--frozen-lockfile``.
        UNCHECKED_DOWNLOAD: ``curl`` or ``wget`` with no checksum check in its step.
        INEXACT_DEPENDENCY: a dependency of a ``package.json`` not at an exact version.
        UNLISTED_PIN: a bats-lang pin by commit the relock caller does not move.
        UNUSED_EXCEPTION: an exception that exempts nothing.
        REASONLESS_EXCEPTION: an exception with no reason.
        NO_DIGEST: ``src/ats2.bats`` has no ``ATS2_SHA256``.
        NO_URL: ``src/ats2.bats`` has no ``ATS2_URL``.
        ATS2_NAMED: a workflow names the ATS2 tarball or a digest.
        CROWDED_DEPENDENCIES: dependencies not one to a line.
        REASONLESS_MARKER: a ``check-pins-fixture`` with no reason.
        STALE_MARKER: a ``check-pins-fixture`` that covers no ``package.json``.
        NO_LOCK: a ``package.json`` with dependencies and no lock.
    """

    USES_UNPINNED = (
        "uses '{}' is not pinned: name the repository at a full commit SHA"
        " (40 lowercase hex digits)"
    )
    USES_UNCOMMENTED = (
        "uses '{}' has no comment saying which version the commit is (# v4)"
    )
    LATEST_RUNNER = (
        "{} names a runner image that moves: name the image (ubuntu-24.04),"
        " not a -latest label"
    )
    INEXACT_VERSION = (
        "{} is not an exact version: name all of it (22.23.3), or read a version file"
    )
    NPM_INSTALL = "{} installs what no lock names: use npm ci"
    NPX_UNPINNED = "{} is not a package at an exact version: name it package@1.2.3"
    PNPM_UNFROZEN = "{} may move the lock: add --frozen-lockfile"
    UNCHECKED_DOWNLOAD = (
        "{} downloads with no checksum check in its step: check it with sha256sum -c"
    )
    INEXACT_DEPENDENCY = "dependency {} is not at an exact version: no range, tag or *"
    UNLISTED_PIN = (
        "uses '{}' is pinned by commit and is in no workflow-pins list of the"
        " relock caller (relock.yml): the daily relock never moves it"
    )
    UNUSED_EXCEPTION = "unpinned: the exception exempts nothing: remove it"
    REASONLESS_EXCEPTION = "unpinned: an exception needs a reason after the colon"
    NO_DIGEST = (
        "ATS2_SHA256 is not a SHA-256 (#define ATS2_SHA256 followed by 64 lowercase"
        " hex digits in quotes)"
    )
    NO_URL = 'ATS2_URL is not an https tarball (#define ATS2_URL "https://...tgz")'
    ATS2_NAMED = (
        "{} names a tarball or a digest: the ATS2 pin is in src/ats2.bats alone"
    )
    CROWDED_DEPENDENCIES = 'dependencies are one to a line, as "name": "version"'
    REASONLESS_MARKER = (
        "check-pins-fixture needs a reason on its first line: why the package.json"
        " files below it float"
    )
    STALE_MARKER = (
        "check-pins-fixture covers no package.json at or below its directory among"
        " the files checked: remove it"
    )
    NO_LOCK = (
        "package.json has dependencies and no committed lock (package-lock.json,"
        " pnpm-lock.yaml or yarn.lock)"
    )


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Hit:
    """A rule a line breaks, before the line is numbered.

    Attributes:
        rule: the rule.
        span: the text the message names.
    """

    rule: Rule
    span: str = ""


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Finding:
    """A refused line.

    Attributes:
        line: its number, from 1.
        rule: the rule it breaks.
        span: the text the message names.
    """

    line: int
    rule: Rule
    span: str = ""


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Accepted:
    """A written exception: ``# unpinned: <reason>`` or a fixture's marker.

    Attributes:
        line: the number of its line, from 1.
        reason: what it says.
    """

    line: int
    reason: str


Said = Finding | Accepted


def message(finding: Finding) -> str:
    """Say a finding as ``bats check-pins`` says it.

    Args:
        finding: the finding.

    Returns:
        Its message, after ``file:line:``.
    """
    return finding.rule.value.format(finding.span)


def found(line: int, hit: Hit | None) -> Sequence[Finding]:
    """Number a hit.

    Args:
        line: the number of its line.
        hit: the rule a line breaks, none when it breaks none.

    Returns:
        The finding, or nothing.
    """
    return [] if hit is None else [Finding(line=line, rule=hit.rule, span=hit.span)]
