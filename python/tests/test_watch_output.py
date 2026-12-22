"""`extended_watch_output` behaviour, which had no test at all.

The only prior coverage asserted the tool's *description*. That is how a handler
which returned `{"returned": 0}` on every call, with `isError: false`, survived:
the surface looked right and nothing ever checked the payload.

The bug: the handler read ``result["text"]``, but ``watch_output`` returns a dict
keyed ``new_lines`` / ``total_lines`` / ``last_line``. ``.get`` supplied the
default, the split produced nothing, and every call reported an empty result as
a success. Live confirmation: ``total_seen: 0`` against a live Studio.

These tests pin the payload, not the prose. The filter and cap are also the only
protection against a bulk console dump, and the rsx-breakpoints skill depends on
``pattern`` to read hits, so both are behaviour, not decoration.
"""

import asyncio
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from roblox_studio_mcp import extended_server as es  # noqa: E402

CONSOLE = [
    "MARKER alpha hit i=1",
    "noise one",
    "MARKER beta hit i=2",
    "noise two",
    "MARKER gamma hit i=3",
]


def _watch_returning(lines):
    """Stand in for `watch_output`, returning the real watch's shape."""
    return {"new_lines": list(lines), "total_lines": len(lines), "last_line": lines[-1] if lines else None}


class WatchOutput(unittest.TestCase):
    def _call(self, watch_result, **arguments):
        arguments.setdefault("studio_id", "studio-1")
        with mock.patch.object(es, "_RobloxStudio", mock.Mock()), \
             mock.patch("roblox_studio_mcp.extended.extensions.watch_output",
                        new=mock.AsyncMock(return_value=watch_result)), \
             mock.patch("roblox_studio_mcp.extended.extensions.get_watch_state",
                        new=mock.Mock(return_value=mock.Mock())):
            return asyncio.run(es._call_watch_output(mock.Mock(), arguments))

    @staticmethod
    def _payload(result):
        import json
        return json.loads(result["content"][0]["text"])

    # -- the regression ----------------------------------------------------- #

    def test_lines_from_the_watch_are_returned(self):
        """The exact bug: the payload used to be empty on every call."""
        got = self._payload(self._call(_watch_returning(CONSOLE)))
        self.assertEqual(got["total_seen"], len(CONSOLE))
        self.assertEqual(got["returned"], len(CONSOLE))
        self.assertTrue(got["lines"])

    def test_it_is_not_an_error_when_there_is_output(self):
        result = self._call(_watch_returning(CONSOLE))
        self.assertFalse(result["isError"])

    def test_new_lines_is_the_key_that_exists(self):
        """Pins the shape, so a rename upstream fails here rather than silently
        returning nothing again."""
        result = self._payload(self._call({"new_lines": ["one"], "total_lines": 1,
                                           "last_line": "one"}))
        self.assertEqual(result["lines"], ["one"])

    def test_an_unknown_shape_still_degrades_rather_than_raising(self):
        """If the watch's shape changes again, the fallback must not throw."""
        result = self._payload(self._call({"text": "a\\nb\\nc"}))
        self.assertEqual(result["total_seen"], 3)

    # -- filter ------------------------------------------------------------- #

    def test_pattern_filters(self):
        got = self._payload(self._call(_watch_returning(CONSOLE), pattern="^MARKER"))
        self.assertEqual(got["matched"], 3)
        self.assertEqual(got["returned"], 3)
        self.assertNotIn("noise one", got["text"])

    def test_pattern_that_matches_nothing_is_empty_not_an_error(self):
        got = self._payload(self._call(_watch_returning(CONSOLE), pattern="^NOPE"))
        self.assertEqual(got["matched"], 0)
        self.assertEqual(got["returned"], 0)

    def test_a_bad_pattern_is_rejected_with_a_code(self):
        """This is the case the breakpoints skill depends on: `pattern` is how a
        hit is read out of a noisy console, so a silently-ignored pattern would
        look like "no breakpoint was hit"."""
        with self.assertRaises(es.ToolError) as caught:
            self._call(_watch_returning(CONSOLE), pattern="([unclosed")
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_pattern_too_long_is_rejected(self):
        with self.assertRaises(es.ToolError) as caught:
            self._call(_watch_returning(CONSOLE), pattern="a" * 257)
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_nested_quantifier_pattern_is_rejected(self):
        # Guard against catastrophic backtracking-style patterns.
        with self.assertRaises(es.ToolError) as caught:
            self._call(_watch_returning(CONSOLE), pattern="(a+)+$")
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    # -- cap ---------------------------------------------------------------- #

    def test_max_lines_caps_and_keeps_the_newest(self):
        got = self._payload(self._call(_watch_returning(CONSOLE), max_lines=2))
        self.assertEqual(got["returned"], 2)
        self.assertEqual(got["matched"], 5)
        self.assertTrue(got["truncated"])
        self.assertIn("MARKER gamma", got["text"])
        self.assertNotIn("MARKER alpha", got["text"])

    def test_the_cap_applies_after_filtering(self):
        got = self._payload(self._call(_watch_returning(CONSOLE), pattern="^MARKER",
                                       max_lines=1))
        self.assertEqual(got["matched"], 3)
        self.assertEqual(got["returned"], 1)
        self.assertIn("MARKER gamma", got["text"])

    def test_max_lines_below_one_is_rejected(self):
        for bad in (0, -5):
            with self.assertRaises(es.ToolError) as caught:
                self._call(_watch_returning(CONSOLE), max_lines=bad)
            self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_a_non_integer_cap_is_rejected(self):
        for bad in ("lots", [3], {"n": 3}, object()):
            with self.assertRaises(es.ToolError) as caught:
                self._call(_watch_returning(CONSOLE), max_lines=bad)
            self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_a_numeric_string_cap_is_rejected(self):
        """The schema declares an integer; silently coercing strings hides
        caller bugs and diverges from strict argument validation elsewhere."""
        with self.assertRaises(es.ToolError) as caught:
            self._call(_watch_returning(CONSOLE), max_lines="2")
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_a_fractional_cap_is_rejected(self):
        """Fractional caps are not an integer contract; reject them rather than
        silently truncating."""
        with self.assertRaises(es.ToolError) as caught:
            self._call(_watch_returning(CONSOLE), max_lines=1.5)
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_max_lines_upper_bound_is_rejected(self):
        with self.assertRaises(es.ToolError) as caught:
            self._call(_watch_returning(CONSOLE), max_lines=5001)
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
        self.assertIn("5000", caught.exception.message)

    def test_zero_is_not_silently_the_default(self):
        """`0 or 200` used to swallow this: 0 is falsy, so a caller asking for
        no lines got 200 - a default in disguise, and a bulk-data hazard."""
        with self.assertRaises(es.ToolError):
            self._call(_watch_returning(CONSOLE), max_lines=0)

    def test_an_omitted_cap_takes_the_default(self):
        """The other half: absent really is absent, and means 200."""
        many = ["line %d" % i for i in range(500)]
        got = self._payload(self._call(_watch_returning(many), studio_id="studio-1"))
        self.assertEqual(got["returned"], 200)

    def test_the_default_cap_is_200(self):
        many = ["line %d" % i for i in range(500)]
        got = self._payload(self._call(_watch_returning(many)))
        self.assertEqual(got["matched"], 500)
        self.assertEqual(got["returned"], 200)
        self.assertTrue(got["truncated"])


class SurfaceParity(unittest.TestCase):
    """The contract schema must accept what the Python schema accepts.

    Found by measurement: a past `extended_watch_output` variant had only
    `studio_id`, so the filter and the cap existed in the contract alone.
    Because unknown parameters are silently ignored (request P0.2a), passing
    `pattern` then did not fail - it returned the whole buffer, which reads
    exactly like "no hits".
    """

    def _props(self, tool_name):
        for tool in es._EXTENDED_TOOLS:
            if tool.name == tool_name:
                return set(tool.input_schema.get("properties", {}))
        self.fail("no such tool: %s" % tool_name)

    def test_watch_output_advertises_the_filter_and_the_cap(self):
        props = self._props("extended_watch_output")
        self.assertIn("pattern", props)
        self.assertIn("max_lines", props)


class _MeshClient:
    """Fake proxy with a settable mesh and console, for cursor-keying tests.

    Goes through the real `get_watch_state` and the real `watch_output`, so
    the test pins which cursor a handler call actually uses. Mesh ids are
    unique per test because `_WATCH_STATES` is process-global.
    """

    def __init__(self, studios, console):
        self.studios = studios
        self.console = console

    async def list_tools(self):
        from roblox_studio_mcp import Tool

        return [Tool("list_roblox_studios"), Tool("get_console_output")]

    async def call_tool(self, name, arguments):
        import json

        from roblox_studio_mcp import CallToolResult

        if name == "list_roblox_studios":
            return CallToolResult.from_dict(
                {
                    "content": [
                        {"type": "text", "text": json.dumps({"studios": self.studios})}
                    ]
                }
            )
        if name == "get_console_output":
            return CallToolResult.from_dict(
                {"content": [{"type": "text", "text": "\n".join(self.console)}]}
            )
        raise AssertionError(f"unexpected tool call: {name}")


def _new_lines(result):
    import json

    return json.loads(result["content"][0]["text"])["lines"]


class CursorKeying(unittest.TestCase):
    def tearDown(self):
        from roblox_studio_mcp.extended import extensions as ext

        for key in [k for k in ext._WATCH_STATES if k.startswith("cursor-")]:
            del ext._WATCH_STATES[key]

    def test_non_string_studio_id_is_rejected(self):
        import asyncio
        client = _MeshClient([{"id": "cursor-a", "name": "A"}], ["line one"])
        with self.assertRaises(es.ToolError) as caught:
            asyncio.run(es._call_watch_output(client, {"studio_id": 123}))
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
        self.assertIn("studio_id must be a string", caught.exception.message)

    def test_unhashable_studio_id_is_rejected_as_invalid_argument(self):
        import asyncio
        client = _MeshClient([{"id": "cursor-a", "name": "A"}], ["line one"])
        with self.assertRaises(es.ToolError) as caught:
            asyncio.run(es._call_watch_output(client, {"studio_id": {"bad": True}}))
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_non_string_studio_id_is_rejected(self):
        import asyncio
        client = _MeshClient([{"id": "cursor-a", "name": "A"}], ["line one"])
        with self.assertRaises(es.ToolError) as caught:
            asyncio.run(es._call_watch_output(client, {"studio_id": 123}))
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")
        self.assertIn("studio_id must be a string", caught.exception.message)

    def test_unhashable_studio_id_is_rejected_as_invalid_argument(self):
        import asyncio
        client = _MeshClient([{"id": "cursor-a", "name": "A"}], ["line one"])
        with self.assertRaises(es.ToolError) as caught:
            asyncio.run(es._call_watch_output(client, {"studio_id": {"bad": True}}))
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_an_omitted_pin_shares_the_explicit_pins_cursor(self):
        """One Studio polled both ways must not report everything twice.

        The handler used to key an omitted pin as "default", giving one Studio
        two cursors: the second poll re-reported the whole console as new.
        """
        client = _MeshClient(
            [{"id": "cursor-a", "name": "A"}], ["line one", "line two"]
        )
        first = asyncio.run(es._call_watch_output(client, {"studio_id": "cursor-a"}))
        self.assertEqual(_new_lines(first), ["line one", "line two"])
        second = asyncio.run(es._call_watch_output(client, {}))
        self.assertEqual(
            _new_lines(second),
            [],
            "the unpinned poll re-read the pinned poll's console",
        )

    def test_a_cursor_does_not_migrate_to_a_new_studio(self):
        """A closed Studio's cursor must not skip the next Studio's lines.

        Under "default" keying, polling unpinned against sid-A seeded a cursor
        that a later sid-B inherited positionally: where the consoles overlap -
        the normal case, a restarted place replays its startup lines - sid-B's
        earlier lines were silently dropped. Keyed by resolved id, sid-B
        starts fresh on its own console.
        """
        client = _MeshClient([{"id": "cursor-a", "name": "A"}], ["boot", "alpha"])
        asyncio.run(es._call_watch_output(client, {}))
        client.studios = [{"id": "cursor-b", "name": "B"}]
        client.console = ["boot", "alpha", "beta"]
        result = asyncio.run(es._call_watch_output(client, {}))
        self.assertEqual(
            _new_lines(result),
            ["boot", "alpha", "beta"],
            "sid-B inherited sid-A's cursor and dropped its earlier lines",
        )


if __name__ == "__main__":
    unittest.main()
