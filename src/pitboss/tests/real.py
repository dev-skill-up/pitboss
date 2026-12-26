"""Real PRs, as GitHub answered the calls ``hub.fetch`` makes (``data/``).

Each PR is a directory ``data/<owner>/<name>/<number>`` that holds the slurped
answer of each call, as ``gh api --paginate --slurp`` gave it on 2026-12-01
(pitboss#644, quire#1239 and quire#1348 on 2026-12-09): ``pull``, ``comments``,
``files``, ``status`` (of the head), ``rules`` (of the base), ``queue`` (the PR's
merge queue branches, quire#1367 on 2026-12-09), ``issues/<n>`` for each ticket
the body fixes, and ``permissions/<login>`` for a commenter's permission on the
repository (keyword: trust): ``.json`` for an answer, ``.txt`` for what
``hub.get`` gives when gh fails (its error line).
A test names its own check runs; ``check-runs`` (of the head) is kept where a
test reads them as GitHub gave them (quire#1239 and quire#1348, pitboss#595;
quire#1447 at 51c175d on 2026-12-26, its PR read at a later head, pitboss#742).
"""

import dataclasses
import gzip
import json
import pathlib
from collections.abc import Mapping, Sequence

DATA = pathlib.Path(__file__).parent / "data"
Row = dict[str, object]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PullAnswers:
    """The answers GitHub gave for one real PR.

    Attributes:
        repo: ``owner/name``.
        number: the PR.
        answers: the text of each answer, by the name of its file.
        tickets: the text of each ticket's answer, by its number.
        permissions: the text of each commenter's permission answer, by login.
    """

    repo: str
    number: int
    answers: Mapping[str, str]
    tickets: Mapping[int, str]
    permissions: Mapping[str, str]


def saved(root: pathlib.Path, kind: str) -> Mapping[str, str]:
    """Read the answers kept in one directory of a real PR.

    Args:
        root: the PR's directory.
        kind: ``issues`` or ``permissions``.

    Returns:
        Each answer's text, by the name of its file.
    """
    return {p.stem: p.read_text() for p in root.glob(f"{kind}/*.*")}


def recorded(repo: str, number: int) -> Mapping[str, str]:
    """Read every answer ``hub.fetch`` was given for a real PR, by its path.

    Args:
        repo: ``owner/name``.
        number: the PR.

    Returns:
        The answers, kept compressed (``answers.json.gz``).
    """
    kept = DATA / repo / str(number) / "answers.json.gz"
    answers: Mapping[str, str] = json.loads(gzip.decompress(kept.read_bytes()))
    return answers


def read_answers(repo: str, number: int) -> PullAnswers:
    """Read the answers of a real PR.

    Args:
        repo: ``owner/name``.
        number: the PR.

    Returns:
        Its answers.
    """
    root = DATA / repo / str(number)
    return PullAnswers(
        repo=repo,
        number=number,
        answers={p.stem: p.read_text() for p in root.glob("*.json")},
        tickets={int(k): v for k, v in saved(root, "issues").items()},
        permissions=saved(root, "permissions"),
    )


def page_of(pr: PullAnswers, name: str) -> object:
    """Read the first page of a slurped answer.

    Args:
        pr: the PR.
        name: the answer.

    Returns:
        The page.
    """
    pages: list[object] = json.loads(pr.answers[name])
    return pages[0]


def first_page(pr: PullAnswers, name: str) -> Sequence[Row]:
    """Read the first page of a slurped answer whose page is a list.

    Args:
        pr: the PR.
        name: the answer.

    Returns:
        Its rows (a PR's answer is one row).
    """
    rows = page_of(pr, name)
    assert isinstance(rows, list)
    return rows


def first_row(pr: PullAnswers, name: str) -> Row:
    """Read the first page of a slurped answer whose page is one object.

    Args:
        pr: the PR.
        name: the answer.

    Returns:
        The object.
    """
    row = page_of(pr, name)
    assert isinstance(row, dict)
    return row


def pull_field(pr: PullAnswers, name: str) -> object:
    """Read one field of a real PR.

    Args:
        pr: the PR.
        name: the field.

    Returns:
        Its value.
    """
    return first_row(pr, "pull")[name]


# bats-lang/bats#716 as ``pitboss rank`` read it on 2026-12-08T10:30Z (pitboss#634):
# its fix, bats#717 (``Fixes #716``), merged on 2026-12-06 and the ticket was
# reopened at once. ``issue`` is its answer with the state of then (open, reopened);
# ``timeline`` is the events of its timeline before then, as GitHub answered on
# 2026-12-09.
REOPENED_TICKET = DATA / "bats-lang" / "bats" / "716"
REOPENED_ISSUE = (REOPENED_TICKET / "issue.json").read_text()
REOPENED_TIMELINE = (REOPENED_TICKET / "timeline.json").read_text()
REOPENED_ROW: Row = json.loads(REOPENED_ISSUE)[0]


def unmarked(pr: PullAnswers) -> PullAnswers:
    """Leave a real PR's .md and .rst files out of its files answer.

    A recorded PR that was approved with a .md line added (quire#1147,
    pitboss#644) is no approval now (pitboss#635); a test of what follows its
    approval reads it without those files.

    Args:
        pr: the PR.

    Returns:
        The same answers, its files without any .md or .rst file.
    """
    pages = json.loads(pr.answers["files"])
    kept = [
        [f for f in page if not str(f["filename"]).lower().endswith((".md", ".rst"))]
        for page in pages
    ]
    return dataclasses.replace(pr, answers={**pr.answers, "files": json.dumps(kept)})
