"""Which rules of ``lint pins`` a file gets, by its name (keyword: lint-pins).

A ``check-pins-fixture`` is a marker, a ``package.json`` a package, an ``ats2.bats``
the ATS2 pin; any other file is a workflow or an action. A workflow's bats-lang pins
by commit are listed in the ``workflow-pins`` of the relock caller (``relock.yml``)
when it is among the files.
"""

import dataclasses
import re
from collections.abc import Callable, Sequence

from .pins_kinds import Finding, Rule, Said
from .pins_package import MARKER, PACKAGE, ancestors, first_line, package_said
from .pins_text import BLANK, pinned, uses_rest, uses_value
from .pins_tree import Run, lines_of, named, read
from .pins_workflow import ats2_named_rule, no_line_rule, walk_lines

ATS2 = "ats2.bats"
RELOCK = "relock.yml"
LISTS = "workflow-pins:"
DIGEST_LINE = re.compile(r'#define ATS2_SHA256 "[0-9a-f]{64}"')
URL_LINE = re.compile(r'#define ATS2_URL "https://[^"]*\.tgz"')
Check = Callable[[Run, str, str], Sequence[Said]]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Readable:
    """A file that was read.

    Attributes:
        name: the file, as named.
        said: what it says.
    """

    name: str
    said: Sequence[Said]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unreadable:
    """A file that could not be read.

    Attributes:
        name: the file, as named.
    """

    name: str


FileOutcome = Readable | Unreadable


def ats2_said(run: Run, name: str, text: str) -> Sequence[Said]:
    """Check ``ats2.bats``: the digest and the https tarball are defined.

    Args:
        run: unused.
        name: unused.
        text: its text.

    Returns:
        A finding at line 1 for each one missing.
    """
    lines = lines_of(text)
    wanted = ((Rule.NO_DIGEST, DIGEST_LINE), (Rule.NO_URL, URL_LINE))
    return [
        Finding(line=1, rule=rule)
        for rule, shape in wanted
        if not any(shape.fullmatch(line) for line in lines)
    ]


def marker_said(run: Run, name: str, text: str) -> Sequence[Said]:
    """Check a fixture marker: a reason, and a ``package.json`` at or below it.

    Args:
        run: the run, whose files are looked through.
        name: the marker.
        text: its text.

    Returns:
        What it says.
    """
    directory = name.removesuffix(MARKER)
    reasonless = not first_line(text).strip(BLANK)
    covered = any(
        named(other, PACKAGE) and directory in ancestors(other.removesuffix(PACKAGE))
        for other in run.names
    )
    wrong = ((Rule.REASONLESS_MARKER, reasonless), (Rule.STALE_MARKER, not covered))
    return [Finding(line=1, rule=rule) for rule, broken in wrong if broken]


def listed(lines: Sequence[str], pin: str) -> bool:
    """Say whether a ``workflow-pins`` block of the relock caller lists a pin.

    Args:
        lines: the relock caller's lines.
        pin: the pin, without its ``@`` and commit.

    Returns:
        Whether a line indented below a ``workflow-pins:`` key is the pin.
    """
    key: int | None = None
    for text in lines:
        body = text.lstrip(BLANK)
        inside = key is not None and bool(body) and len(text) - len(body) > key
        if inside and body.rstrip(BLANK) == pin:
            return True
        opens = body.startswith(LISTS)
        key = key if inside or not body else len(text) - len(body) if opens else None
    return False


def bats_pin(text: str) -> str | None:
    """Read a ``uses:`` line's bats-lang pin by commit.

    Args:
        text: the line.

    Returns:
        The pin without its ``@`` and commit, none for another line.
    """
    rest = uses_rest(text)
    value = "" if rest is None else uses_value(rest)[0]
    if not pinned(value) or not value.startswith("bats-lang/"):
        return None
    return value.partition("@")[0]


def unlisted(run: Run, lines: Sequence[str]) -> Sequence[Said]:
    """Refuse the bats-lang pins by commit that the relock caller does not list.

    Args:
        run: the run; the first ``relock.yml`` among its files is the caller.
        lines: the workflow's lines.

    Returns:
        A finding for each, nothing when no caller is among the files or it cannot
        be read.
    """
    relock = next((n for n in run.names if named(n, RELOCK)), None)
    try:
        caller = lines_of(read(run.tree, relock)) if relock is not None else None
    except OSError:
        caller = None
    if caller is None:
        return []
    pins = ((i, bats_pin(text)) for i, text in enumerate(lines, 1))
    return [
        Finding(line=i, rule=Rule.UNLISTED_PIN, span=pin)
        for i, pin in pins
        if pin is not None and not listed(caller, pin)
    ]


def workflow_said(run: Run, name: str, text: str) -> Sequence[Said]:
    """Check a workflow or an action.

    Args:
        run: the run.
        name: unused.
        text: its text.

    Returns:
        What it says: the walk's, then the unlisted pins.
    """
    lines = lines_of(text)
    ats2 = any(named(n, ATS2) for n in run.names)
    extra = ats2_named_rule if ats2 else no_line_rule
    return [*walk_lines(lines, extra), *unlisted(run, lines)]


KINDS: Sequence[tuple[str, Check]] = (
    (MARKER, marker_said),
    (PACKAGE, package_said),
    (ATS2, ats2_said),
)


def checked(run: Run, name: str) -> FileOutcome:
    """Check one file by the rules its name gives it.

    Args:
        run: the run.
        name: the file.

    Returns:
        What it says, or that it could not be read.
    """
    try:
        text = read(run.tree, name)
    except OSError:
        return Unreadable(name=name)
    check = next((c for kind, c in KINDS if named(name, kind)), workflow_said)
    return Readable(name=name, said=check(run, name, text))
