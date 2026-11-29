"""Builders of the text GitHub gives, for the tests."""

import json
from collections.abc import Sequence

from pitboss import digests, parse, tickets
from pitboss.actions import Write
from pitboss.handles import Input
from pitboss import states as s

HEAD = "a" * 40
BODY = "## Plan\nDo it\n## Execution\nDone\nFixes #7\n"
PLAN = digests.plan_digests(BODY)[0]


def pull(**over: object) -> str:
    """A PR answer.

    Args:
        **over: fields to replace.

    Returns:
        The slurped text.
    """
    data: dict[str, object] = {
        "number": 3,
        "draft": False,
        "mergeable_state": "clean",
        "body": BODY,
        "labels": [],
        "head": {"sha": HEAD, "ref": "branch"},
        "base": {"ref": "main"},
    }
    return json.dumps([{**data, **over}])


def comments(*bodies: str, who: str = "OWNER") -> str:
    """Comments of one author association.

    Args:
        *bodies: the comment texts.
        who: the association.

    Returns:
        The slurped text.
    """
    return json.dumps([[{"author_association": who, "body": b} for b in bodies]])


def checks(*each: tuple[str, str, str | None]) -> str:
    """Check runs.

    Args:
        *each: name, status, conclusion.

    Returns:
        The slurped text.
    """
    runs = [
        {"id": i, "name": n, "status": s, "conclusion": c}
        for i, (n, s, c) in enumerate(each, 1)
    ]
    return json.dumps([{"check_runs": runs}])  # noqa: SLD801


def files(*names: str) -> str:
    """Changed files.

    Args:
        *names: the paths.

    Returns:
        The slurped text.
    """
    return json.dumps([[{"filename": n} for n in names]])


def review(
    plan: str | None = "approved",
    execution: str | None = "approved",
    head: str = HEAD,
    digest: str = PLAN,
) -> str:
    """A review comment.

    Args:
        plan: the Plan grade, None for no line.
        execution: the Execution grade, None for no line.
        head: the head it names.
        digest: the Plan digest it records.

    Returns:
        The comment.
    """
    lines = [f"Independent review (x) of head {head}: approved"]
    lines += [f"Plan: {plan}"] if plan else []
    lines += [f"Verdict: {execution}"] if execution else []
    lines += [f"Plan-digest: {digest}"] if digest else []
    return "\n".join([*lines, "", "because"])


PLAN_OK = f"Plan check\nPlan check: ok\nPlan-digest: {PLAN}"
PLAN_NO = f"Plan check\nPlan check: refused\nPlan-digest: {PLAN}\n\nthin"
GREEN = (("ci", "completed", "success"),)


def texts(
    thread: Sequence[str] = (PLAN_OK, review()),
    run: Sequence[tuple[str, str, str | None]] = GREEN,
    changed: Sequence[str] = ("src/a.py",),
    **over: object,
) -> parse.Texts:
    """The answers for one PR.

    Args:
        thread: its trusted comments.
        run: its check runs.
        changed: its files.
        **over: fields of the PR to replace; ``checks`` and ``statuses`` are the
            text of those answers.

    Returns:
        The texts.
    """
    extra = {k: str(over.pop(k)) for k in ("statuses", "checks", "rules") if k in over}
    learned = over.pop("learned", ())
    return parse.Texts(
        pull=pull(**over),
        comments=comments(*thread),
        checks=extra.get("checks", checks(*run)),
        files=files(*changed),
        statuses=extra.get("statuses", "[]"),
        rules=extra.get("rules", "[]"),
        learned=learned,  # type: ignore[arg-type]
    )


def state(**kw: object) -> s.PullState | s.Unparseable:
    """Parse a PR made by the world builder.

    Args:
        **kw: what ``world.texts`` takes.

    Returns:
        The state.
    """
    return parse.pull(texts(**kw), "o/r", 3)  # type: ignore[arg-type]


def why(found: object) -> tuple[s.Source, str]:
    """Say what an Unparseable names.

    Args:
        found: an Unparseable.

    Returns:
        Its source and field.
    """
    assert isinstance(found, s.Unparseable)
    return found.source, found.field


PWA_FILE = """name: canonical-files
on: pull_request
jobs:
  check:
    uses: bats-lang/repository-prototype/.github/workflows/canonical-files-check.yml@abc
    with:
      tools-ref: abc
"""


CHECK_FILE = """name: canonical-files-check
jobs:
  check:
    steps:
      - uses: actions/checkout@v4
        with:
          repository: bats-lang/repository-prototype
          ref: main
          path: main
      - uses: actions/checkout@v4
        with:
          repository: bats-lang/repository-prototype
          ref: ${{ inputs.tools-ref }}
      - name: pinned
        uses: actions/checkout@v4
        with:
          repository: 'o/pinned'
          ref: 0123456789abcdef0123456789abcdef01234567
      - uses: actions/checkout@v4
        with:
          repository: o/default
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          ref: ignored
"""


SELF = """jobs:
  a:
    steps:
      - uses: actions/checkout@v4
        with:
          ref: 'release'
  b:
    uses: ./.github/workflows/other.yml
"""


BEFORE = "2026-11-29T20:00:00Z"


AFTER = "2026-11-29T20:16:00Z"


URL = "https://github.com/o/r/actions/runs/77/job/88"


PROTOTYPE = "bats-lang/repository-prototype"


CHECK_PATH = ".github/workflows/canonical-files-check.yml"


def commits(at: str) -> str:
    """The commits answer of a branch whose newest commit was made at a time.

    Args:
        at: when.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"commit": {"committer": {"date": at}}}])


def failed(url: str | None = URL, started: str = "2026-11-29T20:10:00Z") -> str:
    """One failed check run that started at a time.

    Args:
        url: its address, none for a run that has none.
        started: when it started.

    Returns:
        The slurped answer.
    """
    row = {"id": 1, "name": "canonical-files", "status": "completed"}
    row |= {"conclusion": "failure", "started_at": started}
    return json.dumps(
        [{"check_runs": [{**row, **({"details_url": url} if url else {})}]}]
    )


ALLOWLIST = "listed in tools/pin-audit/allowlist.txt line 15"


NOTES = json.dumps(
    [
        [
            {"message": "Process completed with exit code 1."},
            {"message": f"bats: check.yml: not canonical: {ALLOWLIST}"},
        ]
    ]
)


def seen(check: str, said: str, there: str = "[]", own: str = "[]") -> Input:
    """A branch a failed check read, as the edge reads it.

    Args:
        check: the failed check.
        said: its commits.
        there: its tree.
        own: the tree of the PR's head.

    Returns:
        The input.
    """
    return Input(
        check=check, repo=PROTOTYPE, commits=said, tree=there, own=own, notes=NOTES
    )


def ticket_form(title: str, priority: s.Priority = s.Priority.HIGH) -> s.TicketForm:
    """A ticket's form with no text and no claims.

    Args:
        title: its title.
        priority: its priority.

    Returns:
        The form.
    """
    return s.TicketForm(title=title, priority=priority, body="", done_when=[])


def form(title: str = "Do", body: str = "") -> s.TicketForm:
    """A ticket's form with one claim.

    Args:
        title: its title.
        body: its text.

    Returns:
        The form.
    """
    claims = [s.Claim(claim="it works", evidence="bats check")]
    return s.TicketForm(
        title=title, priority=s.Priority.HIGH, body=body, done_when=claims
    )


def as_issue(w: Write, **over: object) -> str:
    """The issue GitHub gives back for what was written.

    Args:
        w: the write that filed it.
        **over: fields to replace.

    Returns:
        The answer of the issues list.
    """
    issue = {
        "number": 5,
        "state": "open",
        "title": w.text,
        "body": w.body,
        "labels": [{"name": w.label}],
    }
    return json.dumps([[{**issue, **over}]])


def read_back(text: str) -> s.TicketState | s.Unparseable:
    """Read an issues answer as the parser does.

    Args:
        text: the answer.

    Returns:
        The state of its one ticket.
    """
    return tickets.ticket_states(text, "o/r", [])[0]
