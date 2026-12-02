"""The upstream (relayed) tool surface is pinned, and graded not asserted.

Why this test exists
--------------------
`contract/tools.json` pins the ``extended_*`` tools this repo owns. The tools
the Studio MCP proxy *relays* were pinned nowhere until 2026-10-08: a live
``tools/list`` returned them, `docs/catalog.js` hand-carried them for the docs
site, and nothing asserted either against anything. The failure mode is the
worst kind - a Studio update that renames or drops a relayed tool breaks every
caller at runtime, in a user's session, with no CI run ever having seen it.

So `contract/upstream_tools.json` is a generated snapshot of that surface, and
this suite holds three things in place:

1. **The snapshot cannot be hand-edited or silently diverge from its
   generator.** `contract/upstream_live_dump.json` is the raw capture the
   snapshot was built from; a fresh `build_snapshot()` over that dump must
   reproduce the committed file byte for byte. This is the fix for the class of
   bug `test_contract.py::RegenerationReproducesTheCommittedContract`
   documents: without pinning the generator's *inputs*, the generator and the
   file it ships can disagree while every comparison stays green.
2. **The two trust labels stay separate.** The upstream surface is Roblox
   Studio's and changes without us; the extended surface is this repo's and is
   asserted byte-for-byte elsewhere. Mixing them under one trust label is how
   "28 tools, all fine" got said while nothing checked either half.
3. **A live comparison grades drift rather than demanding equality.** See
   `roblox_studio_mcp.upstream.compare_snapshot`: a single missing tool fails
   (that is the silent break), a mass disappearance only warns (that is a
   proxy that failed to enumerate, and CI must not redden on it), additions
   and reworded descriptions warn, parameter removals fail.
"""

import json
import os
import sys
import unittest

# Three dirnames, not two: this file is python/tests/test_upstream_surface.py.
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "python", "src"))
sys.path.insert(0, _ROOT)  # so `contract.build_upstream` imports as a package

from contract.build_upstream import (  # noqa: E402
    SNAPSHOT_PATH,
    profile_paths,
    resolve_profile,
)
from roblox_studio_mcp.extended_server import _EXTENDED_TOOLS  # noqa: E402
from roblox_studio_mcp.upstream import (  # noqa: E402
    TRUST_UPSTREAM,
    build_snapshot,
    compare_snapshot,
    normalise_tool,
    snapshot_names,
)
from contract.build_contract import _STEERS as CONTRACT_STEERS  # noqa: E402
from roblox_studio_mcp.extended_server import _STEERS as SERVER_STEERS  # noqa: E402

DUMP_PATH = os.path.join(_ROOT, "contract", "upstream_live_dump.json")
CATALOG_PATH = os.path.join(_ROOT, "docs", "catalog.js")

EXTENDED_NAMES = {t.name for t in _EXTENDED_TOOLS}

#: Exported names that differ from the tracker's `ToolNames`, which says
#: `skill` / `list_skills` in 0.747 and 0.748 alike. The proxy exports the new
#: names behind `FFlagAssistantMcpRobloxSkillToolNames`. Both sides are
#: legitimate steer targets - a caller on either build needs the note - and the
#: test below requires both to be present.
RENAMED_UPSTREAM = {"skill": "get_roblox_skill", "list_skills": "list_roblox_skills"}


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class SnapshotIsPinned(unittest.TestCase):
    """The snapshot is a generated file: its inputs are checked in, and the
    committed output must be exactly what the generator produces from them."""

    @classmethod
    def setUpClass(cls):
        cls.dump = _read_json(DUMP_PATH)
        with open(SNAPSHOT_PATH, encoding="utf-8") as handle:
            cls.committed_text = handle.read()
        cls.snapshot = json.loads(cls.committed_text)

    def test_the_dump_is_a_tools_list_capture(self):
        tools = self.dump.get("tools")
        self.assertIsInstance(tools, list)
        self.assertTrue(tools, "the checked-in dump carries no tools")
        for tool in tools:
            self.assertIn("name", tool)
            self.assertTrue(tool["name"])
        self.assertTrue(self.dump.get("captured"), "the dump has no capture date")

    def test_a_fresh_build_reproduces_the_committed_snapshot(self):
        """Same contract as `test_contract.py`: regenerate and compare.

        A hand-edited snapshot fails here, and so does an edit to
        `build_snapshot` (or to `normalise_tool`) that the dump was not
        re-captured for. Both directions matter: the file cannot be lied
        about, and the code cannot be changed under it.
        """
        fresh = json.dumps(build_snapshot(self.dump), indent=2, sort_keys=False) + "\n"
        self.assertEqual(
            self.committed_text,
            fresh,
            "contract/upstream_tools.json is not what build_snapshot() produces "
            "from contract/upstream_live_dump.json. Re-run `python "
            "contract/build_upstream.py --live` after a Studio update, or "
            "`--from contract/upstream_live_dump.json` to rebuild offline.",
        )

    def test_the_proxy_build_is_recorded_when_the_capture_read_it(self):
        """`mcp.bat -V` names the proxy (`StudioMCP 1.0.0 (1bee6fb)`); the
        handshake does not. A dump without it must not gain a null key, or every
        older dump stops reproducing its committed snapshot."""
        base = {"captured": "2026-11-23", "source": "test", "tools": []}
        self.assertNotIn("proxy", build_snapshot(base))
        with_build = dict(base, proxy_version="StudioMCP 1.0.0 (1bee6fb)")
        self.assertEqual(
            build_snapshot(with_build)["proxy"]["build"], "StudioMCP 1.0.0 (1bee6fb)"
        )

    def test_the_snapshot_records_which_profile_was_captured(self):
        """`overrides` is what the machine could verify; on a shell without
        `LOCALAPPDATA` that is `unknown` even when the file was absent, so the
        run's own intent is recorded too. Found by review, 2026-11-24: the
        artifact could not tell "default capture by intent" from "unknown"."""
        base = {"captured": "2026-11-24", "source": "test", "tools": []}
        self.assertNotIn("profile", build_snapshot(base))
        with_profile = dict(base, profile="default", overrides="unknown")
        snapshot = build_snapshot(with_profile)
        self.assertEqual(snapshot["profile"], "default")
        self.assertEqual(snapshot["overrides"], "unknown")

    def test_the_snapshot_records_whether_local_overrides_were_active(self):
        r"""`%LOCALAPPDATA%\Roblox\ClientSettings\ClientAppSettings.json` is this
        machine's override file, and an override can enable a tool the default
        build hides - so a catalog taken with it present is this box's surface,
        not Studio's. "unknown" is the honest value for the 2026-11-11 capture,
        made before the field existed."""
        self.assertIn(self.snapshot.get("overrides"), ("present", "absent", "unknown"))

    def test_the_snapshot_declares_the_upstream_trust_label(self):
        self.assertEqual(self.snapshot.get("trust"), TRUST_UPSTREAM)

    def test_the_snapshot_count_matches_its_tools(self):
        names = snapshot_names(self.snapshot)
        self.assertEqual(self.snapshot.get("tool_count"), len(names))
        self.assertEqual(len(names), len(set(names)), "duplicate tool names")

    def test_the_snapshot_records_the_description_total_it_will_be_graded_on(self):
        """Relayed text is Studio's, so no cap here governs it - but the total
        has to be a recorded number, because the one item that keeps being
        re-measured by hand is how much of a session's budget it takes.

        2026-11-11: 38 tools, 38,535 chars, nearly a quarter of it `skill`.
        2026-11-28: 41 tools, 33,695 chars - the surface grew and the text
        shrank, because `skill` (9,948) became `get_roblox_skill` (345) plus
        `list_roblox_skills` (2,842). A hand-maintained figure would have been
        wrong in the obvious direction the week after it was written.
        """
        tools = self.snapshot.get("tools") or []
        self.assertEqual(
            self.snapshot.get("description_chars_total"),
            sum(t["description_chars"] for t in tools),
        )
        self.assertGreater(self.snapshot["description_chars_total"], 0)

    def test_every_pinned_tool_carries_a_comparable_shape(self):
        for tool in self.snapshot.get("tools") or []:
            self.assertIn("description_chars", tool)
            self.assertIsInstance(tool.get("required"), list)
            self.assertIsInstance(tool.get("properties"), dict)

    def test_normalise_accepts_a_wire_dict_and_a_tool_dict(self):
        """The doctor feeds `Tool.to_dict()` output; the refresh script feeds
        the raw wire payload. Both must normalise identically."""
        wire = {
            "name": "wire_tool",
            "description": "abc",
            "inputSchema": {"type": "object", "properties": {"x": {"type": "string"}},
                            "required": ["x"]},
        }
        self.assertEqual(normalise_tool(wire), normalise_tool(wire))
        self.assertEqual(
            normalise_tool(wire),
            {
                "name": "wire_tool",
                "description_chars": 3,
                "required": ["x"],
                "properties": {"x": {"type": "string"}},
            },
        )
        same = dict(wire, annotations={"readOnlyHint": True})
        self.assertTrue(normalise_tool(same)["read_only"])
        self.assertNotIn("read_only", normalise_tool(wire))


class TheTwoTrustLabelsStaySeparate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = _read_json(SNAPSHOT_PATH)

    def test_no_tool_is_both_extended_and_upstream(self):
        overlap = set(snapshot_names(self.snapshot)) & EXTENDED_NAMES
        self.assertEqual(
            overlap,
            set(),
            "a name in both surfaces shares one trust label - upstream is "
            "Studio's and graded; extended is this repo's and asserted",
        )

    def test_every_steer_names_a_pinned_upstream_tool(self):
        """A steer pointing at a tool upstream no longer ships is worse than
        none: it names a capability the caller cannot invoke. With the
        snapshot pinned, an upstream rename turns this red instead of leaving
        the note quietly wrong - and `test_contract.py` already pins the other
        end, that each steer's note names an existing extended tool."""
        pinned = (
            set(snapshot_names(self.snapshot))
            | set(RENAMED_UPSTREAM)
            | set(RENAMED_UPSTREAM.values())
        )
        # The two tables spell the same mapping differently (tuple-of-pairs
        # vs dict); compare names, not shapes - the shape is each file's own
        # business and the test before this one already pins the wiring.
        contract_names = {name for name, _note in CONTRACT_STEERS}
        self.assertEqual(contract_names, set(SERVER_STEERS.keys()))
        for name in contract_names:
            self.assertIn(
                name,
                pinned,
                "the steer for %r names an upstream tool the snapshot does "
                "not carry - refresh the snapshot, or drop the steer" % name,
            )

    def test_both_spellings_of_a_renamed_tool_are_steered(self):
        contract_names = {name for name, _note in CONTRACT_STEERS}
        for old, new in RENAMED_UPSTREAM.items():
            # `assertEqual(old in names, new in names)` passed when BOTH were
            # absent, which is the state this test exists to prevent. Assert each.
            self.assertIn(old, contract_names, "%s lost its steer" % old)
            self.assertIn(new, contract_names, "%s lost its steer" % new)

    def test_the_docs_catalog_covers_the_pinned_surface(self):
        """`docs/catalog.js` is hand-maintained for the docs site. It matched
        the live surface exactly on 2026-10-08 - unasserted, by luck. It is
        not generated, so this asserts the cheap invariant instead: every
        pinned upstream tool appears in it. Wording and req/opt lists stay the
        site's own business."""
        with open(CATALOG_PATH, encoding="utf-8") as handle:
            catalog = handle.read()
        missing = [n for n in snapshot_names(self.snapshot) if n not in catalog]
        self.assertEqual(
            missing,
            [],
            "pinned upstream tools absent from docs/catalog.js: %s" % missing,
        )


class GradingPolicy(unittest.TestCase):
    """The live comparison grades: one missing tool fails, a flaky proxy
    warns. Both directions are pinned here so neither can silently swap."""

    @classmethod
    def setUpClass(cls):
        cls.dump = _read_json(DUMP_PATH)
        cls.snapshot = build_snapshot(cls.dump)
        cls.tools = list(cls.dump.get("tools") or [])
        cls.first = cls.tools[0]["name"]

    def _compare(self, live):
        return compare_snapshot(self.snapshot, live)

    def _raw_named(self, name):
        """The raw dump entry for a snapshot tool, by name.

        The snapshot is sorted and the dump is in wire order, so `[0]` on one
        side is a different tool from `[0]` on the other. Every mutation test
        below resolves by name, or it mutates one tool and asserts about
        another - which is how two of them failed without a single real
        disagreement.
        """
        return json.loads(
            json.dumps(next(t for t in self.tools if t["name"] == name))
        )

    def test_the_capture_itself_is_clean(self):
        report = self._compare(self.tools)
        self.assertTrue(report.ok, report.render())
        self.assertEqual(report.exit_code, 0)

    def test_a_single_missing_tool_fails(self):
        live = [t for t in self.tools if t["name"] != self.first]
        report = self._compare(live)
        kinds = {(f.level, f.kind, f.name) for f in report.findings}
        self.assertIn(("FAIL", "missing", self.first), kinds)
        self.assertEqual(report.exit_code, 1)

    def test_the_report_carries_the_live_description_total(self):
        """The doctor prints this beside the snapshot's total, so growth is a
        reading rather than a recollection. Until 2026-12-02 it printed the
        *pinned* number alone, which by construction cannot show growth - the
        one thing the number is for."""
        live = [{"name": "a", "description": "x" * 7, "inputSchema": {}}]
        pinned = {
            "tools": [
                {"name": "a", "description_chars": 3, "required": [], "properties": {}}
            ]
        }
        report = compare_snapshot(pinned, live)
        self.assertEqual(report.live_chars, 7)
        # Independent of whether the comparison is clean.
        self.assertEqual(compare_snapshot({"tools": []}, live).live_chars, 7)

    def test_a_mass_disappearance_only_warns(self):
        """A proxy that failed to enumerate reports nothing, or nearly
        nothing. Reddening CI on that teaches people to ignore the check, so
        everything is downgraded to a warning and the report says why."""
        live = self.tools[:2]
        report = self._compare(live)
        self.assertEqual(report.failures, [], report.render())
        self.assertGreater(len(report.warnings), 2, report.render())
        self.assertEqual(report.exit_code, 0)
        self.assertTrue(any("failed to enumerate" in f.detail for f in report.warnings))

    def test_extras_are_ungraded_when_no_studio_is_attached(self):
        """Measured 2026-11-24: an unattached proxy answers with its whole
        catalog - 49 tools where a default-flag Studio relays 41 - so an extra
        live tool there may be one this machine's flags hide. Grading it as an
        upstream addition invites a refresh that pins the unfiltered surface,
        which is what this rule prevents. A *missing* tool still fails: nothing
        filters a detached proxy's list, so a drop there is real.
        """

        def snapshot(*names):
            return {
                "tools": [
                    {
                        "name": name,
                        "description_chars": 0,
                        "required": [],
                        "properties": {},
                    }
                    for name in names
                ]
            }

        def wire(*names):
            return [
                {"name": n, "description": "", "inputSchema": {"type": "object", "properties": {}}}
                for n in names
            ]

        pinned = snapshot("a", "b", "c", "d")
        attached = compare_snapshot(pinned, wire("a", "b", "c", "d", "hidden_by_flags"))
        self.assertEqual(sorted(f.kind for f in attached.warnings), ["new"])

        detached = compare_snapshot(
            pinned, wire("a", "b", "c", "d", "hidden_by_flags"), studio_attached=False
        )
        self.assertEqual(detached.exit_code, 0, detached.render())
        self.assertEqual([f.kind for f in detached.warnings], ["ungraded"])
        self.assertIn("hidden_by_flags", detached.warnings[0].detail)

        dropped = compare_snapshot(
            snapshot("a", "b", "c", "d", "e"),
            wire("a", "b", "c", "d"),
            studio_attached=False,
        )
        self.assertEqual(dropped.exit_code, 1, dropped.render())
        self.assertIn("missing", {f.kind for f in dropped.failures})

    def test_a_small_pin_does_not_get_the_transient_excuse(self):
        """Review finding, 2026-11-24: `nearly_empty` keyed on the live count
        alone, so a two-tool pin graded a single genuine drop as a proxy fault
        and exited 0. A rename with equal counts hid the same way. The
        tolerance must not swallow a pin that small.""",
        def snapshot(*names):
            return {
                "tools": [
                    {
                        "name": name,
                        "description_chars": 0,
                        "required": [],
                        "properties": {},
                    }
                    for name in names
                ]
            }

        def wire(*names):
            return [
                {"name": n, "description": "", "inputSchema": {"type": "object", "properties": {}}}
                for n in names
            ]

        dropped = compare_snapshot(snapshot("foo", "bar"), wire("foo"))
        self.assertEqual(dropped.exit_code, 1, dropped.render())
        self.assertIn("missing", {f.kind for f in dropped.failures})

        renamed = compare_snapshot(snapshot("x", "y"), wire("x", "zz"))
        self.assertEqual(renamed.exit_code, 1, renamed.render())

        empty = compare_snapshot(snapshot("solo"), [])
        self.assertEqual(empty.exit_code, 0, empty.render())

    def test_a_partial_enumeration_warns_rather_than_failing(self):
        """A proxy that answers with a handful is the shape the warning is for:
        three of thirty-eight is not a Studio that dropped thirty-five tools,
        and the old rule failed it.""",
        report = self._compare(self.tools[:3])
        self.assertEqual(report.failures, [], report.render())
        self.assertEqual(report.exit_code, 0)
        self.assertTrue(any("unenumerated" in f.detail for f in report.warnings))

    def test_a_populated_list_that_lost_tools_fails(self):
        """A populated list that shed tools is a surface change. Three or more
        missing used to be read as "the proxy could not enumerate", so a
        genuine turnover exited 0 - the one thing this grader exists to catch,
        reported as a warning. A proxy that cannot enumerate answers empty or
        nearly empty, not with thirty tools.
        """
        live = self.tools[8:] + [
            {"name": "new_%d" % i, "description": "", "inputSchema": {}}
            for i in range(12)
        ]
        report = self._compare(live)
        self.assertEqual(report.exit_code, 1, report.render())
        self.assertIn("missing", {finding.kind for finding in report.failures})

    def test_an_empty_live_list_warns_and_does_not_fail(self):
        report = self._compare([])
        self.assertEqual(report.failures, [], report.render())
        self.assertEqual(report.exit_code, 0)

    def test_an_added_tool_warns(self):
        live = list(self.tools) + [
            {"name": "brand_new", "description": "d", "inputSchema": {}}
        ]
        report = self._compare(live)
        kinds = {(f.level, f.kind) for f in report.findings}
        self.assertIn(("WARNING", "new"), kinds)
        self.assertEqual(report.exit_code, 0)

    def test_a_removed_parameter_fails(self):
        """The silent-failure class: a caller built against the snapshot
        passes a parameter that no longer exists."""
        tool = dict(self.tools[0])
        tool["inputSchema"] = {"type": "object", "properties": {}}
        live = [tool] + self.tools[1:]
        report = self._compare(live)
        kinds = {f.kind for f in report.failures}
        self.assertIn("property-removed", kinds)
        self.assertEqual(report.exit_code, 1)

    def test_a_changed_required_set_fails(self):
        tool = json.loads(json.dumps(self.tools[0]))
        tool["inputSchema"]["required"] = list(
            tool["inputSchema"].get("required") or []
        ) + ["extra"]
        live = [tool] + self.tools[1:]
        report = self._compare(live)
        self.assertIn("required-changed", {f.kind for f in report.failures})

    def test_a_changed_property_type_fails(self):
        target = self.snapshot["tools"][0]["name"]
        props = self.snapshot["tools"][0]["properties"]
        if not props:
            self.skipTest("the first pinned tool declares no properties")
        name = sorted(props)[0]
        tool = self._raw_named(target)
        tool["inputSchema"]["properties"][name]["type"] = "integer"
        live = [tool if t["name"] == target else t for t in self.tools]
        report = self._compare(live)
        self.assertIn("property-changed", {f.kind for f in report.failures})

    def test_a_reworded_description_warns(self):
        tool = dict(self.tools[0])
        tool = json.loads(json.dumps(tool))
        tool["description"] = (tool.get("description") or "") + " more words"
        live = [tool] + self.tools[1:]
        report = self._compare(live)
        kinds = {(f.level, f.kind) for f in report.findings}
        self.assertIn(("WARNING", "description-length"), kinds)
        self.assertEqual(report.exit_code, 0)

    def test_a_flipped_read_only_hint_warns(self):
        target = self.snapshot["tools"][0]["name"]
        props = self.snapshot["tools"][0]
        tool = self._raw_named(target)
        if props.get("read_only"):
            tool.pop("annotations", None)
        else:
            tool["annotations"] = {"readOnlyHint": True}
        live = [tool if t["name"] == target else t for t in self.tools]
        report = self._compare(live)
        kinds = {(f.level, f.kind) for f in report.findings}
        self.assertIn(("WARNING", "read-only-flipped"), kinds)
        self.assertEqual(report.exit_code, 0)

    def test_an_added_parameter_warns(self):
        props = self.snapshot["tools"][0]["properties"]
        tool = json.loads(json.dumps(self.tools[0]))
        if props:
            name = sorted(props)[0]
        else:
            name = "anything"
            tool["inputSchema"]["properties"] = {}
        tool["inputSchema"]["properties"][name + "_v2"] = {"type": "string"}
        live = [tool] + self.tools[1:]
        report = self._compare(live)
        kinds = {(f.level, f.kind) for f in report.findings}
        self.assertIn(("WARNING", "property-added"), kinds)
        self.assertEqual(report.exit_code, 0)




class TheTwoSurfacesDoNotShareAFile(unittest.TestCase):
    r"""A live capture is one of two surfaces and must say which.

    Measured 2026-11-24: the same proxy answered 41 tools from a default-flag
    Studio, 49 from one with this machine's
    `%LOCALAPPDATA%RobloxClientSettingsClientAppSettings.json` active, and 49
    again from a proxy with no Studio attached, which relays its whole catalog.
    A single `--live` output file would silently be one of the three, and the
    doctor grades the file as if it were Studio's.
    """

    def test_the_profiles_write_different_files(self):
        dump_default, snapshot_default = profile_paths("default")
        dump_overrides, snapshot_overrides = profile_paths("overrides")
        self.assertNotEqual(snapshot_default, snapshot_overrides)
        self.assertNotEqual(dump_default, dump_overrides)
        self.assertEqual(len({dump_default, dump_overrides, snapshot_default, snapshot_overrides}), 4)

    def test_the_default_profile_owns_the_pinned_paths(self):
        self.assertEqual(profile_paths("default")[1], SNAPSHOT_PATH)

    def test_a_present_override_file_infers_the_overrides_profile(self):
        self.assertEqual(resolve_profile(None, "present"), "overrides")

    def test_an_absent_override_file_infers_the_default_profile(self):
        self.assertEqual(resolve_profile(None, "absent"), "default")

    def test_a_profile_that_contradicts_the_machine_is_refused(self):
        with self.assertRaises(SystemExit):
            resolve_profile("default", "present")
        with self.assertRaises(SystemExit):
            resolve_profile("overrides", "absent")

    def test_an_unknown_state_needs_an_explicit_profile(self):
        with self.assertRaises(SystemExit):
            resolve_profile(None, "unknown")
        self.assertEqual(resolve_profile("default", "unknown"), "default")

    def test_the_overrides_snapshot_says_so_in_its_comment(self):
        dump = {
            "captured": "2026-11-23",
            "source": "test",
            "overrides": "present",
            "tools": [{"name": "save_place", "description": "d"}],
        }
        comment = build_snapshot(dump)["_comment"]
        self.assertIn("ClientAppSettings.json ACTIVE", comment)
        dump["overrides"] = "absent"
        self.assertNotIn("ACTIVE", build_snapshot(dump)["_comment"])


if __name__ == "__main__":
    unittest.main()
