"""A re-run attempt waits since it began, not since its run was made (pitboss#714)."""

import re
import unittest

from pitboss import ambients, cli

from .cliworld import fake, run
from .patterns import same
from .workflow_answers import NOW, one_run, page, rows


class TestRerun(unittest.TestCase):
    """The age of a waiting run is the time since its latest attempt began."""

    def test_attempt_2_made_92_hours_before_it_began_has_waited_since_it_began(
        self,
    ) -> None:
        """created_at never changes on a re-run: Backlog(1, 0, 0h31m), not 92h31m."""
        attempt = {
            **one_run(5, "push", "2026-11-27T02:43:00Z"),
            "run_started_at": "2026-11-30T22:43:00Z",
            "run_attempt": 2,
        }
        queued = {
            "status=queued": page("workflow_runs", [attempt]),
            "status=in_progress": rows(),
        }
        calls = fake(runs=queued)

        clock = ambients.Ambient(now=lambda: NOW, shell=lambda text: "")
        out = run(cli.main, "pressure", "o/r", call=calls, ambient=clock)[1]
        same(re.findall(r"Backlog\([^)]*\)", out), ["Backlog(1, 0, 0h31m)"])
