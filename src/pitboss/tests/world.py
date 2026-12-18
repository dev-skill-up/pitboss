"""Builders of the text GitHub gives, for the tests."""

import json
from collections.abc import Sequence

from pitboss import digests, handles, kinds, ticketed, tickets
from pitboss.pulls import Base
from pitboss.seen import Texts
from pitboss.trust import Commented
from pitboss.actions import Write
from pitboss.handles import Input
import pitboss.ticket_states as ticket_states
from . import noted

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
        "user": {"login": "person"},
        "head": {"sha": HEAD, "ref": "branch"},
        "base": {"ref": "main"},
    }
    return json.dumps([{**data, **over}])


# The login of the comments the tests write (keyword: trust).
AUTHOR = "someone"
WRITTEN = "2026-11-29T21:00:00Z"  # when the comments the tests write were written
STARTED = "2026-11-29T19:00:00Z"  # when their check runs started, before that


def comments(*bodies: str, who: str = "OWNER") -> str:
    """Comments of one author association.

    Args:
        *bodies: the comment texts.
        who: the association.

    Returns:
        The slurped text.
    """
    rows = [
        {
            "author_association": who,
            "user": {"login": AUTHOR},
            "body": b,
            "updated_at": WRITTEN,
        }
        for b in bodies
    ]
    return json.dumps([rows])


def checks(*each: tuple[str, str, str | None]) -> str:
    """Check runs.

    Args:
        *each: name, status, conclusion.

    Returns:
        The slurped text.
    """
    runs = [
        {
            "id": i,
            "name": n,
            "status": s,
            "conclusion": c,
            "check_suite": {"id": 1},
            "started_at": STARTED,
        }
        for i, (n, s, c) in enumerate(each, 1)
    ]
    return json.dumps([{"check_runs": runs}])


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


def strings(value: object, default: Sequence[str]) -> Sequence[str]:
    """Take a list of texts from an untyped value.

    Args:
        value: what was given, or none.
        default: what to use when nothing was given.

    Returns:
        The texts.
    """
    if isinstance(value, Sequence) and not isinstance(value, str):
        return [str(each) for each in value]
    return default


def runs(value: object) -> Sequence[tuple[str, str, str | None]]:
    """Take check runs from an untyped value.

    Args:
        value: what was given, or none.

    Returns:
        The runs.
    """
    if isinstance(value, Sequence) and not isinstance(value, str):
        return [(str(a), str(b), None if c is None else str(c)) for a, b, c in value]
    return GREEN


def inputs(value: object) -> Sequence[Input]:
    """Take the learned branches from an untyped value.

    Args:
        value: what was given.

    Returns:
        The inputs in it.
    """
    given = value if isinstance(value, Sequence) else ()
    return [each for each in given if isinstance(each, Input)]


def pull_texts(**over: object) -> Texts:
    """The answers for one PR, each failed check run's note as ``noted`` reads it.

    Args:
        **over: fields of the PR to replace; ``thread`` (its trusted comments),
            ``run`` (its check runs), ``changed`` (its files) and ``learned``
            are the answers' own, ``checks`` and ``statuses`` are the text of
            those answers.

    Returns:
        The texts.
    """
    extra = {k: str(over.pop(k)) for k in ("statuses", "checks", "rules") if k in over}
    thread = strings(over.pop("thread", None), (PLAN_OK, review()))
    run = runs(over.pop("run", None))
    changed = strings(over.pop("changed", None), ("src/a.py",))
    texts = Texts(
        failed=handles.Failed(learned=inputs(over.pop("learned", ()))),
        pull=pull(**over),
        commented=Commented(comments=comments(*thread)),
        checks=extra.get("checks", checks(*run)),
        files=files(*changed),
        statuses=extra.get("statuses", "[]"),
        base=Base(rules=extra.get("rules", "[]")),
    )
    return noted.with_notes(texts)


def why(found: object) -> tuple[kinds.Source, str]:
    """Say what an Unparseable names.

    Args:
        found: an Unparseable.

    Returns:
        Its source and field.
    """
    assert isinstance(found, kinds.Unparseable)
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


def tree(*paths: str) -> str:
    """The tree answer of a branch that holds files.

    Args:
        *paths: the files.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"tree": [{"path": p} for p in paths]}])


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
    row |= {"conclusion": "failure", "started_at": started, "check_suite": {"id": 1}}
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


def ticket_form(
    title: str, priority: ticketed.Priority = ticketed.Priority.HIGH
) -> ticketed.TicketForm:
    """A ticket's form with no text and no claims.

    Args:
        title: its title.
        priority: its priority.

    Returns:
        The form.
    """
    return ticketed.TicketForm(title=title, priority=priority, body="", done_when=[])


def form(title: str = "Do", body: str = "") -> ticketed.TicketForm:
    """A ticket's form with one claim.

    Args:
        title: its title.
        body: its text.

    Returns:
        The form.
    """
    claims = [ticketed.Claim(claim="it works", evidence="bats check")]
    return ticketed.TicketForm(
        title=title, priority=ticketed.Priority.HIGH, body=body, done_when=claims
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


def read_back(text: str) -> ticket_states.TicketState | kinds.Unparseable:
    """Read an issues answer as the parser does.

    Args:
        text: the answer.

    Returns:
        The state of its one ticket.
    """
    return tickets.ticket_states(text, "o/r", [])[0]
