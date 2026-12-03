"""extended_playtest_report: verdict report over the existing play run.

The report is intentionally opinionated: it keeps actionable signal (verdict,
verdict_reason, per-attempt outcomes, config, console/protocol signals,
failures, limitations) and drops redundant/low-signal v1 fields.
"""

import asyncio
import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "python", "src"))

from roblox_studio_mcp.extended.errors import INVALID_ARGUMENT, ToolError  # noqa: E402
from roblox_studio_mcp.extended.extensions import (  # noqa: E402
    PLAYTEST_SCHEMA,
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
        self.assertEqual(rep["schema"], PLAYTEST_SCHEMA)
        self.assertEqual(rep["verdict"], "pass")
        self.assertEqual(rep["verdict_reason"], "clean")
        self.assertEqual(rep["summary"]["attempts_run"], 1)

    def test_a_console_error_is_fail(self):
        rep = report(FakeStudio(console="Hello\nSomething failed badly"))
        self.assertEqual(rep["verdict"], "fail")
        self.assertEqual(rep["verdict_reason"], "console_errors")
        self.assertTrue(rep["failures"])
        self.assertIn("failed badly", rep["failures"][0]["detail"])

    def test_a_play_that_cannot_start_is_blocked_not_fail(self):
        rep = report(FakeStudio(fail_start=True))
        self.assertEqual(rep["verdict"], "blocked")
        self.assertEqual(rep["verdict_reason"], "play_start_failed")
        self.assertEqual(rep["summary"]["blocked_attempts"], 1)

    def test_a_missing_test_script_is_blocked(self):
        rep = report(FakeStudio(), test_paths=["game.Missing.One"])
        self.assertEqual(rep["verdict"], "blocked")
        self.assertEqual(rep["verdict_reason"], "missing_scripts")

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
        self.assertEqual(rep["verdict_reason"], "fail_then_pass")
        self.assertIn(rep["verdict"], PLAYTEST_VERDICTS)
        self.assertEqual(len(rep["attempts"]), 2)

    def test_timeout_then_pass_is_flaky(self):
        class SlowThenOk(FakeStudio):
            def __init__(self):
                FakeStudio.__init__(self, console="")
                self.n = 0

            async def call(self, tool, kwargs):
                self.n += 1
                if self.n == 1:
                    await asyncio.sleep(1.0)
                return _Result("all good")

        # First attempt exceeds budget; second completes quickly. wait_seconds
        # must be small enough that a successful run fits inside the budget.
        rep = report(SlowThenOk(), attempts=2, wait_seconds=0.0, timeout_seconds=0.2)
        self.assertEqual(rep["verdict"], "flaky")
        self.assertEqual(rep["verdict_reason"], "timeout_then_pass")
        self.assertEqual(rep["attempts"][0]["verdict"], "timeout")
        self.assertEqual(rep["attempts"][1]["verdict"], "pass")

    def test_a_run_past_its_budget_is_timeout(self):
        class Slow(FakeStudio):
            async def call(self, tool, kwargs):
                await asyncio.sleep(1.0)
                return _Result("")

        studio = Slow(console="")
        rep = report(studio, wait_seconds=10.0, timeout_seconds=0.05)
        self.assertEqual(rep["verdict"], "timeout")
        self.assertEqual(rep["verdict_reason"], "budget_exceeded")
        self.assertIn("exceeded", rep["signals"]["console_errors"][0])
        self.assertGreaterEqual(studio.stopped, 1)

    def test_without_a_budget_the_run_is_never_timeout(self):
        rep = report(FakeStudio(console="hello"), wait_seconds=0.1)
        self.assertEqual(rep["verdict"], "pass")

    def test_zero_attempts_is_refused(self):
        with self.assertRaises(ToolError) as caught:
            report(FakeStudio(), attempts=0)
        self.assertEqual(caught.exception.code, INVALID_ARGUMENT)


class Shape(unittest.TestCase):
    def test_required_v2_keys_are_present(self):
        rep = report(FakeStudio(console="hello"))
        for key in ("schema", "verdict", "verdict_reason", "summary", "config", "place", "timestamps", "attempts", "signals", "failures", "limitations"):
            self.assertIn(key, rep)
        self.assertNotIn("newFailures", rep)
        self.assertNotIn("gates", rep)
        self.assertNotIn("command", rep)

    def test_timestamps_are_iso_utc_and_ordered(self):
        rep = report(FakeStudio(console="hello"))
        self.assertTrue(rep["timestamps"]["started_at"].endswith("Z"))
        self.assertLessEqual(rep["timestamps"]["started_at"], rep["timestamps"]["finished_at"])

    def test_protocol_lines_become_totals_and_failures(self):
        console = "PASS A.ok ok\nFAIL A.bad boom\nSKIP A.skip nope\nDONE pass=1 fail=1 skip=1 running=false"
        rep = report(FakeStudio(console=console))
        self.assertEqual(rep["verdict"], "fail")
        self.assertEqual(rep["verdict_reason"], "protocol_failures")
        self.assertEqual(rep["signals"]["protocol_totals"], {"pass": 1, "fail": 1, "skip": 1})
        self.assertEqual(rep["signals"]["protocol_failures"][0]["name"], "A.bad")

    def test_warnings_are_reported_without_failing(self):
        rep = report(FakeStudio(console="Warning: deprecated API"))
        self.assertEqual(rep["verdict"], "pass")
        self.assertIn("Warning: deprecated API", rep["signals"]["console_warnings"])

    def test_limitations_are_explicit(self):
        rep = report(FakeStudio(console="hello"))
        joined = "\n".join(rep["limitations"])
        self.assertIn("Single attempt", joined)
        self.assertIn("No timeout_seconds", joined)
        self.assertIn("No dev-hook protocol lines", joined)


if __name__ == "__main__":
    unittest.main()
