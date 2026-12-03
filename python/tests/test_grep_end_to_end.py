"""End-to-end `extended_script_grep` over a *simulated* relay, no Studio needed.

Why simulated rather than mocked-at-the-parser: the bug had two parts, and only
one of them was in the parser. The other was in the enrichment loop, where a
`list[str]` reached `hit.get("path")`. Testing `_parse_grep_raw` alone would have
caught the silent-empty half and missed the crash.

So this drives the real `extended_script_grep` with a fake Studio that returns
the **captured live reply** and a real script body, and asserts the full output
shape.

Live verification still needs an MCP server restart, because the running process
holds the old module. Recorded rather than implied: these tests prove the code is
correct, not that the deployed server is running it.
"""

import asyncio
import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "python", "src"))

from roblox_studio_mcp.extended.errors import INVALID_ARGUMENT, ToolError  # noqa: E402
from roblox_studio_mcp.extended.grep import extended_script_grep  # noqa: E402

# Captured from a live `script_grep(query="print")` on Studio 0_186489.
LIVE_TEXT_REPLY = (
    'Path: game.ServerScriptService.UsabilityProbe | Line: 2 | print(42)\n'
    'Path: game.ServerScriptService.Helper | Line: 10 | print("x")\n'
    '... Search stopped after reaching the limit of 50 matches.'
)

# What a bare JSON reply looks like, for the case that must keep working.
JSON_ARRAY_REPLY = '[{"path": "game.ServerScriptService.A", "line_number": 4, "content": "print(1)"}]'


class _Result:
    def __init__(self, text):
        self._text = text

    def text(self):
        return self._text

    def json(self):
        import json as _json

        return _json.loads(self._text)


class _Studio:
    """Minimal Studio stand-in. Records calls so the tests can assert the
    ``script_read`` fallback happened exactly once per hit, and not at all when
    the relay already supplied content."""

    def __init__(self, reply, source="print(42)\nlocal x = 1\nprint(x)\n"):
        self.reply = reply
        self.source = source
        self.reads = []

    async def call(self, tool, kwargs):
        assert tool == "script_grep", tool
        return _Result(self.reply)

    async def script_read(self, target_file):
        self.reads.append(target_file)

        class R:
            def text(_self):
                return self.source

        return R()


def run(reply, source="print(42)\nlocal x = 1\nprint(x)\n", **kwargs):
    studio = _Studio(reply, source=source)
    hits = asyncio.run(extended_script_grep(studio, "print", **kwargs))
    return hits, studio


class LiveTextReply(unittest.TestCase):
    def test_it_returns_hits_rather_than_an_empty_list(self):
        """The regression. This exact reply produced ``[]`` with a success status
        and, with ``root_path``, an unhandled ``AttributeError``."""
        hits, _ = run(LIVE_TEXT_REPLY)
        self.assertEqual(len(hits), 2, hits)

    def test_paths_and_line_numbers_come_through(self):
        hits, _ = run(LIVE_TEXT_REPLY)
        self.assertEqual(hits[0]["path"], "game.ServerScriptService.UsabilityProbe")
        self.assertEqual(hits[0]["line_number"], 2)
        self.assertEqual(hits[1]["line_number"], 10)

    def test_the_truncation_notice_is_not_reported_as_a_hit(self):
        hits, _ = run(LIVE_TEXT_REPLY)
        self.assertFalse(any("Search stopped" in h["path"] for h in hits))

    def test_every_hit_has_exactly_the_four_output_keys(self):
        hits, _ = run(LIVE_TEXT_REPLY)
        for hit in hits:
            self.assertEqual(
                set(hit), {"path", "line_number", "excerpt", "context_lines"}, hit
            )

    def test_content_from_the_reply_is_used_when_no_context_is_asked_for(self):
        """context_lines=0 is the cheap path: the relay already sent the matching
        line, so a source read would be wasted work.

        It is not the default any more, and that is the fix. context_lines used to
        be copied into the output and never used, so a caller asking for three
        lines got one and the reply said context_lines: 3 - a field that reported
        the request rather than describing the excerpt.
        """
        hits, studio = run(LIVE_TEXT_REPLY, context_lines=0)
        self.assertIn("print(42)", hits[0]["excerpt"])
        self.assertEqual(studio.reads, [], "should not read when content was supplied")


class NoCrashOnAnyShape(unittest.TestCase):
    """The second defect: a non-dict must never reach ``hit.get``."""

    def test_a_json_array_of_strings_does_not_crash(self):
        """This is the exact input that produced
        ``'str' object has no attribute 'get'``."""
        hits, _ = run('["not", "a", "dict"]')
        self.assertEqual(hits, [])

    def test_mixed_junk_is_dropped_and_real_hits_survive(self):
        reply = '["junk", {"path": "game.S", "line_number": 2, "content": "print(1)"}]'
        hits, _ = run(reply)
        self.assertEqual([h["path"] for h in hits], ["game.S"])

    def test_unparseable_reply_is_empty_not_an_exception(self):
        hits, _ = run("something unexpected entirely")
        self.assertEqual(hits, [])


class JsonStillWorks(unittest.TestCase):
    def test_a_json_array_reply_is_unchanged(self):
        """The new text branch must not shadow the formats that already worked."""
        hits, _ = run(JSON_ARRAY_REPLY)
        self.assertEqual([h["path"] for h in hits], ["game.ServerScriptService.A"])
        self.assertEqual(hits[0]["line_number"], 4)

    def test_source_is_read_when_the_reply_omits_content(self):
        """The enrichment fallback, which is the whole point of the tool over raw
        ``script_grep``: context lines the relay did not send."""
        reply = '[{"path": "game.ServerScriptService.A", "line_number": 2}]'
        hits, studio = run(reply, context_lines=1)
        self.assertEqual(studio.reads, ["game.ServerScriptService.A"])
        self.assertEqual(hits[0]["context_lines"], 1)
        # context_lines=1 is one line either side, so line 2 of a 3-line source
        # yields all three. An earlier version of this test expected two lines and
        # was wrong - `context_lines` is a radius, not a total.
        self.assertEqual(hits[0]["excerpt"], "print(42)\nlocal x = 1\nprint(x)")


class LinePrefixesAreStripped(unittest.TestCase):
    """``script_read`` numbers its lines (``     2→print(42)``); ``script_grep``
    does not. Measured live 2026-11-11 on a 39 MB place: every raw grep line was
    ``Path: … | Line: N | <content>`` with no prefix, and the enriched excerpt
    came back as bare source. So the strip matters on the *fallback* path and is
    defensive on the relay path - it must not corrupt an excerpt that has none.
    """

    def test_a_prefixed_excerpt_from_the_relay_is_stripped(self):
        reply = "Path: game.ServerScriptService.A | Line: 2 |      2\u2192print(42)"
        hits, studio = run(reply, context_lines=0)
        self.assertEqual(hits[0]["excerpt"], "print(42)")
        self.assertEqual(studio.reads, [], "content was supplied; no read needed")

    def test_an_unprefixed_excerpt_is_left_byte_identical(self):
        reply = "Path: game.ServerScriptService.A | Line: 2 | local x = 1"
        hits, _ = run(reply, context_lines=0)
        self.assertEqual(hits[0]["excerpt"], "local x = 1")

    def test_the_read_fallback_strips_prefixes_before_excerpting(self):
        """The fallback reads a whole script, and that body *is* prefixed."""
        reply = '[{"path": "game.ServerScriptService.A", "line_number": 2}]'
        prefixed = "     1\u2192print(42)\n     2\u2192local x = 1\n     3\u2192print(x)\n"
        hits, studio = run(reply, context_lines=1, source=prefixed)
        self.assertEqual(studio.reads, ["game.ServerScriptService.A"])
        self.assertEqual(hits[0]["excerpt"], "print(42)\nlocal x = 1\nprint(x)")


class RelayArgumentsAreHonoured(unittest.TestCase):
    """Three arguments the relay cannot answer, and the tool silently ignored.

    Measured 2026-12-03 against a live Studio, with the relayed schema in hand:
    script_grep accepts only query and studio_id. So root_path, context_lines
    and any max_results above 50 have to be implemented here or refused - the
    one thing they must not do is look applied.
    """

    REPLY = (
        "Path: Workspace.Nest.Nest2.DeepScript | Line: 1 | print('a')\n"
        "Path: ReplicatedStorage.Zeta.ZedScript | Line: 2 | print('b')\n"
    )

    def test_root_path_filters_the_hits_it_gets_back(self):
        """Before the fix, a ReplicatedStorage root still returned Workspace
        hits: the argument went to the relay and was dropped there."""
        hits, _ = run(self.REPLY, root_path="game.ReplicatedStorage", context_lines=0)
        self.assertEqual(
            [h["path"] for h in hits], ["ReplicatedStorage.Zeta.ZedScript"]
        )

    def test_root_path_matches_the_root_itself_and_its_children(self):
        hits, _ = run(self.REPLY, root_path="game.Workspace.Nest", context_lines=0)
        self.assertEqual([h["path"] for h in hits], ["Workspace.Nest.Nest2.DeepScript"])

    def test_a_prefix_that_is_not_a_path_segment_does_not_match(self):
        """Workspace2 is not inside Workspace."""
        reply = "Path: Workspace2.Thing | Line: 1 | print('x')\n"
        hits, _ = run(reply, root_path="game.Workspace", context_lines=0)
        self.assertEqual(hits, [])

    def test_more_than_fifty_results_is_refused_not_silently_short(self):
        """The relay stops at fifty. A cap of eighty used to come back with fifty
        and no word about it, which reads as 'that is all there is' in an audit."""
        with self.assertRaises(ToolError) as caught:
            run(self.REPLY, max_results=80, context_lines=0)
        self.assertEqual(caught.exception.code, INVALID_ARGUMENT)
        self.assertIn("50", caught.exception.message)

    def test_fifty_is_accepted(self):
        hits, _ = run(self.REPLY, max_results=50, context_lines=0)
        self.assertEqual(len(hits), 2)

    def test_context_lines_are_read_from_the_source(self):
        """The reply carries one line, so 'two lines of context' means a read.
        The field used to echo the request while the excerpt stayed one line."""
        source = "local a = 1\nlocal b = 2\nprint('b')\nlocal d = 4\n"
        hits, studio = run(self.REPLY, context_lines=1, source=source)
        self.assertEqual(studio.reads, ["Workspace.Nest.Nest2.DeepScript",
                                        "ReplicatedStorage.Zeta.ZedScript"])
        # Hit one is line 1, so a radius of one has nothing above it to show.
        self.assertEqual(hits[0]["excerpt"], "local a = 1\nlocal b = 2")
        # Hit two is line 2, which is the case that matters: both neighbours.
        self.assertEqual(
            hits[1]["excerpt"], "local a = 1\nlocal b = 2\nprint('b')"
        )
        self.assertEqual(hits[0]["context_lines"], 1)

    def test_zero_context_does_not_read(self):
        hits, studio = run(self.REPLY, context_lines=0)
        self.assertEqual(studio.reads, [])
        self.assertEqual(hits[0]["excerpt"], "print('a')")


if __name__ == "__main__":
    unittest.main()
