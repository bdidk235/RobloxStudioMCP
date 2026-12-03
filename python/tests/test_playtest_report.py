"""extended_playtest_report: a verdict report over the existing play run.

The wrapper exists so there is one play-test implementation - the report is
derived from run_tests, not a second definition of "passed". The report shape
(schema go7-roblox-playtest/report-v1) was aligned with go7studio/roblox-playtest's
project contract (read 2026-12-03); provenance is in docs/EVIDENCE.md.

These tests drive a fake Studio through the real code path, because the defect
worth guarding against is not a wrong string: it is a verdict that reads as a
test result when nothing was tested.
"""

import asyncio
import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "python", "src"))

from roblox_studio_mcp.extended.errors import INVALID_ARGUMENT, ToolError  # noqa: E402
from roblox_studio_mcp.extended.extensions import (  # noqa: E402
    PLAYTEST_VERDICTS,
    playtest_report,
)

IDENTITY = "0|0_201288|audit-probe.rbxl"


class _Result:
    def __init__(self, text):
        self._text = text

    def text(self):
        return self._text


class FakeStudio:
    def __init__(self, console="", identity=IDENTITY, fail_start=False):
        self.console = console
        self.identity = identity
        self.fail_start = fail_start
        self.plays = 0
        self.stopped = 0

    async def execute_luau(self, code, datamodel_type="Edit"):
        if self.identity is None:
            raise RuntimeError("no Edit datamodel")
        return _Result(self.identity)

    async def start_play(self):
        if self.fail_start:
            raise RuntimeError("Play mode is not available")
        self.plays += 1

    async def stop_play(self):
        self.stopped += 1

    async def call(self, tool, kwargs):
        assert tool == "get_console_output", tool
        return _Result(self.console)

    async def script_read(self, path):
        if path.startswith("game.Missing"):
            raise RuntimeError("no such script")
        return _Result("print(1)")


def report(studio, **kwargs):
    kwargs.setdefault("wait_seconds", 0.0)
    return asyncio.run(playtest_report(studio, **kwargs))


class Verdicts(unittest.TestCase):
    def test_a_clean_console_is_pass(self):
        rep = report(FakeStudio(console="print('fine')"))
        self.assertEqual(rep["verdict"], "pass")
        self.assertEqual(rep["schema"], "go7-roblox-playtest/report-v1")
        self.assertEqual(rep["totals"], {"pass": 1, "fail": 0, "skip": 0})
        self.assertEqual(rep["failures"], [])

    def test_a_console_error_is_fail_with_a_failure_row(self):
        rep = report(FakeStudio(console="Hello\nSomething failed badly"))
        self.assertEqual(rep["verdict"], "fail")
        self.assertEqual(rep["newFailures"], 1)
        row = rep["failures"][0]
        self.assertEqual(set(row), {"status", "name", "detail", "knownFlaky"})
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("failed badly", row["detail"])

    def test_a_play_that_cannot_start_is_blocked_not_fail(self):
        """A precondition fault is not a test result."""
        rep = report(FakeStudio(fail_start=True))
        self.assertEqual(rep["verdict"], "blocked")
        self.assertEqual(rep["totals"], {"pass": 0, "fail": 0, "skip": 0})
        self.assertIn("Play mode is not available", rep["console"]["errors"][0])

    def test_a_missing_test_script_is_blocked(self):
        rep = report(FakeStudio(), test_paths=["game.Missing.One"])
        self.assertEqual(rep["verdict"], "blocked")
        gate = [g for g in rep["gates"] if g["id"] == "scripts.present"][0]
        self.assertEqual(gate["status"], "FAIL")

    def test_failing_then_passing_over_two_attempts_is_flaky(self):
        class Twice(FakeStudio):
            def __init__(self):
                FakeStudio.__init__(self, console="")
                self.n = 0

            async def call(self, tool, kwargs):
                self.n += 1
                return _Result("an error happened" if self.n == 1 else "all good")

        rep = report(Twice(), attempts=2)
        self.assertEqual(rep["verdict"], "flaky")
        self.assertIn(rep["verdict"], PLAYTEST_VERDICTS)

    def test_one_attempt_cannot_be_flaky(self):
        rep = report(FakeStudio(console="an error happened"))
        self.assertEqual(rep["verdict"], "fail")

    def test_zero_attempts_is_refused(self):
        with self.assertRaises(ToolError) as caught:
            report(FakeStudio(), attempts=0)
        self.assertEqual(caught.exception.code, INVALID_ARGUMENT)


    def test_a_run_past_its_budget_is_timeout(self):
        """The verdict has to be reachable, or it is a claim rather than a branch.

        Measured 2026-12-03: timeout was declared, documented - "a single
        attempt ran past its own budget" - and never assigned anywhere. Nothing
        could produce it, so a run that should have reported it reported pass or
        fail instead. The budget is now explicit, because run_tests settles on
        its own wait_seconds and has no separate deadline to trip.
        """

        class Slow(FakeStudio):
            async def call(self, tool, kwargs):
                await asyncio.sleep(1.0)
                return _Result("")

        studio = Slow(console="")
        rep = report(studio, wait_seconds=10.0, timeout_seconds=0.05)
        self.assertEqual(rep["verdict"], "timeout")
        self.assertIn("exceeded", rep["console"]["errors"][0])
        self.assertGreaterEqual(
            studio.stopped, 1, "cancelling the run must still stop the play session"
        )

    def test_without_a_budget_the_run_is_never_timeout(self):
        rep = report(FakeStudio(console="hello"), wait_seconds=0.1)
        self.assertEqual(rep["verdict"], "pass")

    def test_a_budget_of_zero_is_refused(self):
        with self.assertRaises(ToolError) as caught:
            report(FakeStudio(), timeout_seconds=0)
        self.assertEqual(caught.exception.code, INVALID_ARGUMENT)


class Shape(unittest.TestCase):
    def test_the_report_keys_are_all_present(self):
        rep = report(FakeStudio(console="hello"))
        for key in (
            "schema", "project", "placeId", "agent", "command", "targets",
            "startedAt", "finishedAt", "durationSec", "verdict", "totals",
            "newFailures", "failures", "gates", "studio",
        ):
            self.assertIn(key, rep)

    def test_timestamps_are_iso_utc_and_ordered(self):
        rep = report(FakeStudio(console="hello"))
        self.assertTrue(rep["startedAt"].endswith("Z"), rep["startedAt"])
        self.assertLessEqual(rep["startedAt"], rep["finishedAt"])

    def test_identity_fills_place_and_studio(self):
        rep = report(FakeStudio(console="hello"))
        self.assertEqual(rep["studio"]["id"], "0_201288")
        self.assertEqual(rep["studio"]["name"], "audit-probe.rbxl")

    def test_a_missing_identity_does_not_block_the_run(self):
        rep = report(FakeStudio(console="hello", identity=None))
        self.assertEqual(rep["verdict"], "pass")
        self.assertEqual(rep["studio"], {"id": "", "name": ""})

    def test_dev_hook_protocol_lines_become_real_totals(self):
        console = (
            "PASS Arena1.coins 12 collected\n"
            "FAIL Arena1.parkour gap too wide\n"
            "SKIP Arena1.bots no bots installed\n"
            "DONE pass=1 fail=1 skip=1 running=false"
        )
        rep = report(FakeStudio(console=console))
        self.assertEqual(rep["verdict"], "fail")
        self.assertEqual(rep["totals"], {"pass": 1, "fail": 1, "skip": 1})
        self.assertEqual(rep["failures"][0]["name"], "Arena1.parkour")

    def test_warnings_are_reported_without_failing(self):
        rep = report(FakeStudio(console="Warning: deprecated API"))
        self.assertEqual(rep["verdict"], "pass")
        self.assertEqual(rep["console"]["warnings"], ["Warning: deprecated API"])

    def test_exercised_paths_include_named_scripts_and_console_paths(self):
        rep = report(
            FakeStudio(console="boom in game.ReplicatedStorage.Bulk.Bulk1"),
            test_paths=["game.ServerScriptService.Main"],
        )
        self.assertIn("game.ServerScriptService.Main", rep["exercisedPaths"])
        self.assertIn("game.ReplicatedStorage.Bulk.Bulk1", rep["exercisedPaths"])


if __name__ == "__main__":
    unittest.main()
