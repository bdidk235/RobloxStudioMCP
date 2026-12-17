r"""The upstream flag snapshot is pinned, and its values are typed, not strings.

Why this test exists
--------------------
`contract/upstream_tools.json` pins which tools the proxy *relays*; it cannot
explain an absence. Tool availability is flag-driven, and a flag can be defined
and defaulted **off** - the tool then never appears, while the relayed surface
disagrees with nothing. `contract/upstream_flags.json` records that other half
of the answer, and this suite holds four things in place:

1. **The snapshot is generated, and its inputs are checked in.** A fresh build
   over `contract/upstream_flags_dump.json` must reproduce the committed file
   byte for byte, so neither can be edited under the other.
2. **Values are typed.** The settings file stores every value as a string -
   ``"True"``, ``"False"`` - so a consumer filtering ``value is False`` finds
   nothing and reads that as "no flags are off". That is the specific mistake
   this file's builder was written around (`normalise` parses; it does not
   compare), and it is asserted from both ends: the snapshot's defaults are
   real bools, and the parsed form agrees with a raw string constant.
3. **The file describes upstream, not this machine.** The source is the build's
   own defaults; `%LOCALAPPDATA%\Roblox\ClientSettings\ClientAppSettings.json` is
   the local override file and no entry has a field for it. The entry shape is
   pinned exactly so a local "override" column cannot be added without failing.
4. **A build cannot start showing a hidden tool's flag on silently.** The
   flags known to gate tool visibility are pinned to their defaults.

Offline by construction: the capture is committed, so nothing here reads
``%LOCALAPPDATA%`` and no Studio is needed.
"""

import json
import os
import sys
import unittest

# Three dirnames, not two: this file is python/tests/test_upstream_flags.py.
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "python", "src"))
sys.path.insert(0, _ROOT)  # so `contract.build_upstream_flags` imports as a package

from contract.build_upstream_flags import (  # noqa: E402
    DUMP,
    SCOPE_PATTERN,
    SNAPSHOT_PATH,
    TRUST,
    build_flag_snapshot,
    flag_type,
    normalise,
)
from roblox_studio_mcp.upstream import TRUST_UPSTREAM  # noqa: E402

#: The flags whose default decides whether a tool can appear at all, on the day
#: this snapshot was captured. Pinned by name and value: if a build flips one,
#: the failure is here rather than in a wrong answer about what is hidden.
PINNED_DEFAULTS = {
    # Tool flags whose recorded defaults matter to tool visibility.
    "FFlagAssistantCapturePluginGuiTool": True,
    "FFlagMCPAssistantSlashCommandMenu2": False,
    "DFFlagSafetyServiceScreenshotAMCPublish": False,
    # A tool flag this build defines and shows: the contrast case. Without it,
    # "everything pinned is False" would pass even if every value were wrong.
    "FFlagAssistantSavePlaceTool": True,
}


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class SnapshotIsPinned(unittest.TestCase):
    """The snapshot is a generated file: the capture it was built from is
    checked in, and the committed output must be exactly what the builder
    produces from it."""

    @classmethod
    def setUpClass(cls):
        cls.dump = _read_json(DUMP)
        with open(SNAPSHOT_PATH, encoding="utf-8") as handle:
            cls.committed_text = handle.read()
        cls.snapshot = json.loads(cls.committed_text)
        cls.flags = cls.snapshot["flags"]

    def test_the_capture_is_a_flat_settings_record(self):
        values = self.dump.get("values")
        self.assertIsInstance(values, dict)
        self.assertTrue(values, "the checked-in capture carries no flags")
        for name, raw in values.items():
            self.assertIsInstance(
                raw,
                (str, bool, int, float),
                "%r is nested, not a flag value - the capture read the wrong file"
                % name,
            )
        self.assertTrue(self.dump.get("captured"), "the capture has no date")
        self.assertTrue(self.dump.get("source_modified"))
        self.assertEqual(self.dump.get("source"), "StudioAppSettings.json")

    def test_the_capture_stays_inside_its_scope(self):
        """Hand-adding an out-of-scope name, or widening the predicate without
        re-capturing, both fail here rather than enlarging the file silently."""
        outside = [n for n in self.dump["values"] if not SCOPE_PATTERN.search(n)]
        self.assertEqual(outside, [], "captured names outside the scope predicate")

    def test_a_fresh_build_reproduces_the_committed_snapshot(self):
        fresh = json.dumps(build_flag_snapshot(self.dump), indent=2, sort_keys=False) + "\n"
        self.assertEqual(
            self.committed_text,
            fresh,
            "contract/upstream_flags.json is not what build_flag_snapshot() "
            "produces from contract/upstream_flags_dump.json. Re-run "
            "`python contract/build_upstream_flags.py --live` on a Windows "
            "shell, or `--from contract/upstream_flags_dump.json` to rebuild "
            "offline.",
        )

    def test_the_snapshot_is_a_projection_of_the_capture(self):
        self.assertEqual(sorted(self.flags), sorted(self.dump["values"]))
        self.assertEqual(self.snapshot.get("flag_count"), len(self.flags))
        self.assertGreater(
            self.snapshot.get("source_total", 0),
            len(self.flags),
            "the scope must be a subset of the settings file, not all of it",
        )

    def test_the_file_describes_the_build_not_this_machine(self):
        r"""`%LOCALAPPDATA%\Roblox\ClientSettings\ClientAppSettings.json` is the
        local override set. An entry has exactly two keys, so no "override" or
        "effective value" column can be added without failing here - which is
        the correction this file was written under."""
        self.assertEqual(self.snapshot.get("trust"), TRUST)
        self.assertNotEqual(
            self.snapshot.get("trust"),
            TRUST_UPSTREAM,
            "build defaults are not a relayed surface: they are not proxied by "
            "Studio and must not share the graded-catalog label",
        )
        for name, entry in self.flags.items():
            self.assertEqual(sorted(entry), ["default", "type"], name)


#: Names the snapshot does not carry, and why that is a documented limit rather
#: than a gap: the settings file is what Studio records, not every flag the
#: client reads. Matched as a substring, so a prefixed variant
#: (``FStringAssistantModeToolsAllowlist``) trips it too.
NOT_RECORDED = (
    "AssistantMultiPlayerAgents",
    "ModeToolsAllowlist",
    "SubagentOnlyTools",
    "MultiPlayerTestTools",
    "AssistantDisabledToolsKey",
)


class TheSettingsFileIsNotASymbolTable(unittest.TestCase):
    """Pins the limitation the builder documents, so it cannot quietly become
    false. If one of these starts being recorded, the scope statement is out of
    date: update it and pin the new default rather than deleting this."""

    def test_flags_the_client_reads_but_studio_does_not_record_stay_unrecorded(self):
        flags = _read_json(SNAPSHOT_PATH)["flags"]
        found = [
            "%s (%s)" % (name, token)
            for token in NOT_RECORDED
            for name in flags
            if token.lower() in name.lower()
        ]
        self.assertEqual(
            found,
            [],
            "Studio now records a flag the snapshot's scope statement says it "
            "does not: update contract/build_upstream_flags.py and the file's "
            "_comment, then pin its default here",
        )


class DefaultsAreTyped(unittest.TestCase):
    """The type has to be real, because the settings file stores all of them as
    text and a comparison against ``False`` would match nothing."""

    @classmethod
    def setUpClass(cls):
        cls.snapshot = _read_json(SNAPSHOT_PATH)
        cls.flags = cls.snapshot["flags"]

    def test_every_default_matches_its_declared_type(self):
        for name, entry in self.flags.items():
            kind, default = entry["type"], entry["default"]
            if kind == "bool":
                self.assertIsInstance(default, bool, name)
            elif kind == "int":
                self.assertIsInstance(default, int, name)
                self.assertNotIsInstance(default, bool, name)
            elif kind == "float":
                self.assertIsInstance(default, float, name)
            elif kind == "str":
                self.assertIsInstance(default, str, name)
            else:
                self.fail("%s carries type %r" % (name, kind))

    def test_no_bool_default_is_the_raw_text(self):
        wrong = [
            name
            for name, entry in self.flags.items()
            if entry["type"] == "bool" and entry["default"] in ("True", "False")
        ]
        self.assertEqual(wrong, [], "defaults left as the settings file's strings")

    def test_the_default_off_set_is_not_empty(self):
        """A positive control for the trap above: this build defines flags and
        ships them off. A filter that reports none has stopped parsing."""
        off = [
            name
            for name, entry in self.flags.items()
            if entry["type"] == "bool" and entry["default"] is False
        ]
        self.assertGreater(len(off), 2, "no default-off flags found at all")

    def test_the_pinned_tool_flags_keep_their_defaults(self):
        for name, expected in PINNED_DEFAULTS.items():
            self.assertIn(name, self.flags, "%s disappeared from the capture" % name)
            self.assertIs(
                self.flags[name]["default"],
                expected,
                "%s now defaults to %r; that changes which tools can appear and "
                "needs a deliberate update here"
                % (name, self.flags[name]["default"]),
            )


class Normalise(unittest.TestCase):
    """The parsing rule itself, independent of the committed capture: these are
    the forms the settings file and the client's own flag reader disagree
    about."""

    def test_a_quoted_false_is_false(self):
        self.assertEqual(normalise("FFlagSomething", "False"), {"type": "bool", "default": False})

    def test_a_rollout_suffix_keeps_the_value_before_it(self):
        """Bool flags in this build can carry ``;189707`` after the value."""
        self.assertEqual(normalise("DFFlagSomething", "true;189707"), {"type": "bool", "default": True})
        self.assertEqual(normalise("FFlagSomething", "False;5"), {"type": "bool", "default": False})

    def test_the_prefix_decides_the_type_before_the_value_does(self):
        """A string flag whose text is ``True`` is a string, not a bool: read
        the value first and this stops being reconstructible."""
        self.assertEqual(normalise("FStringSomething", "True"), {"type": "str", "default": "True"})
        self.assertEqual(normalise("FIntSomething", "0"), {"type": "int", "default": 0})

    def test_an_unprefixed_name_is_typed_from_its_value(self):
        self.assertEqual(
            normalise("EnableSomething", "True"), {"type": "bool", "default": True}
        )
        self.assertEqual(normalise("SomeCount", "12"), {"type": "int", "default": 12})
        self.assertEqual(normalise("SomeName", "abc"), {"type": "str", "default": "abc"})

    def test_a_value_that_does_not_parse_is_visible_not_dropped(self):
        self.assertEqual(
            normalise("FFlagSomething", "maybe"), {"type": "unparsed", "default": "maybe"}
        )
        self.assertEqual(
            normalise("FIntSomething", "lots"), {"type": "unparsed", "default": "lots"}
        )

    def test_an_unparsed_entry_survives_the_build(self):
        snapshot = build_flag_snapshot(
            {"captured": "2026-01-01", "values": {"FFlagSomething": "maybe"}}
        )
        self.assertEqual(snapshot["flags"]["FFlagSomething"]["type"], "unparsed")
        self.assertEqual(snapshot["flag_count"], 1)

    def test_flag_type_reads_the_known_prefixes(self):
        self.assertEqual(flag_type("FFlagX"), "bool")
        self.assertEqual(flag_type("DFFlagX"), "bool")
        self.assertEqual(flag_type("FIntX"), "int")
        self.assertEqual(flag_type("FStringX"), "str")
        self.assertEqual(flag_type("FLogX"), "str")
        self.assertIsNone(flag_type("EnableAssistantScreenCapture2"))


if __name__ == "__main__":
    unittest.main()
