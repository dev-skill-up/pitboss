# pitboss spec

pitboss is three things and nothing else: a parser, a state machine and actions. No proofs, no seeds, no
effects tables. Nothing outside the parser reads GitHub data.

## 1. Parser (`parse.py`, with `seen.py`, `classify.py`, `thread.py`, `reading.py`, `fields.py`)

Input: the text of `gh api --paginate --slurp`. Output: exactly one state for each PR and each ticket, from the
closed set in `states.py`, or `Unparseable`. No I/O.
- The states are algebraic: each carries everything the brief of its action reads (`PlanApproved` carries the
  issues of the Execution, `Rejected` the reasons, `Held` the action that waits and what holds it).
  Some fields are strings; nothing downstream parses them.
- A value the parser cannot map to a known one (a grade, a check status or conclusion, a ruling form, a review
  that names no head, a mergeable state, an author association, a missing field) is `Unparseable(number, source,
  field, value)`. It is a state like the others, with its own brief: fix the parsing issue, with the input, the
  field and the value. Nothing unknown passes as a fact.
- A body that says it is stage N of an open item whose text lists a stage N is `TicketSplit` (`splitting.py`): its action
  files each listed stage and closes the parent; any other piece of an open item is `TicketPiece`, which `file-ticket` refuses (`SPLIT`, exit 1).
- Runner pressure is a state read from the repository's workflow runs (`runners.py`, `pressure_states.py`): `Clear`,
  `Queue(jobs)` (queued jobs of `merge_group` runs), `Backlog(runs, running, oldest_age)` (queued runs of other events,
  none in progress). A run counts by its own status, read once from the two lists by status and the newest runs (`listing-lag`).
  The machine's one table
  `PRESSING` says which hold; `next` names the state on its first line, `pressure REPO...` alone (exit 1 when it holds).
- Holds, the `--hold` gate and runner pressure are decided here: they turn a draft or a mergeable state into
  `Held`. Only trusted comments (OWNER, MEMBER, COLLABORATOR) count.

## 2. State machine (`machine.py`)

A list of rules: the type of a state to an action (`Action`), a wait on an event with a bound (`Wait`), the owner's
ruling (`Owner`), and what follows it. It reads the type only; a wait past its bound is `Overdue`.

## 3. Actions (`actions.py`, `hub.py`, `briefs.py`)

One function for each action, over the state's own fields. They do not parse and they have no branch of their
own: whatever there is to branch on is already in the state. The only branches are on the result of an action.
`briefs.py` says what each state asks for, from its fields. `hub.py` is the one edge: `gh` and `git`, with the
runner injected; `push` is never forced.

## 4. Commands (`cli.py`)

`next` prints each state's action and brief, of every repository named by `--repo` as
one list (an action before what waits, then p0, p1, p2 and no label, never p3, then a PR's step before a new PR, then
oldest first), `act` and `act-ticket` run the next action of one PR or ticket, `file-ticket` files a ticket.

## 5. Tests

`nox` runs lint (black, flake8, stolid, pydoclint), mypy (`--strict --disallow-any-explicit`), the tests
(virtue and PyHamcrest, 100% branch coverage) and the docs. A test injects the runner; nothing is mocked.
