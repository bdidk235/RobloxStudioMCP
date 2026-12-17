r"""The tool -> flag map is pinned, and its two layers stay distinct.

Why this test exists
--------------------
'contract/upstream_tools.json' pins what the proxy relays; it cannot say why a
tool is missing. 'contract/upstream_flags.json' pins what flags default to; it
cannot say what they gate. This file closes that gap, and the case that forced it
is 'auto_setup_avatar' - it is relayed while the Assistant's registry gates it
behind a flag the settings file does not record, because the relay table offers
it unconditionally. Two layers, two answers, and a reader needs both.

So the suite holds four things:

1. **The snapshot is generated from a committed capture** and reproduces byte for
   byte, so the file cannot be edited under its inputs. The capture itself is
   tracker-derived and cannot be rebuilt offline - stated, not implied.
2. **The two layers stay separate.** Registry gates and relay availability are
   different fields; collapsing them to one boolean is the mistake this file was
   written to make impossible, and 'test_collapsing_the_layers_would_be_wrong'
   proves neither field alone reproduces the relayed set.
3. **The disagreements are pinned**, so a refresh cannot quietly change what the
   map claims: the tools the relay table offers unconditionally that the
   capture does not contain, and the two it contains whose gates resolve nowhere.
4. **Names are not derivable from internal names.** Ten of them differ from any
   case conversion; a "simplification" to conversion fails loudly here.
"""

import json
import os
import re
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "python", "src"))
sys.path.insert(0, _ROOT)

from contract.build_tool_gates import (  # noqa: E402
    ALWAYS,
    CAPTURE_PATH,
    NEVER,
    SNAPSHOT_PATH,
    build_snapshot,
)
from roblox_studio_mcp.upstream import TRUST_UPSTREAM  # noqa: E402

FLAGS_PATH = os.path.join(_ROOT, "contract", "upstream_flags.json")
TOOLS_PATH = os.path.join(_ROOT, "contract", "upstream_tools.json")

#: Internal name -> wire name where a case conversion would be wrong. These are
#: the ten that make the committed map necessary rather than convenient.
NOT_A_CONVERSION = {
    "ReadFile": "script_read",
    "FileSearch": "script_search",
    "GrepSearch": "script_grep",
    "GameTree": "search_game_tree",
    "AssetInsert": "insert_asset",
    "AssetSearch": "search_asset",
    "JobWait": "wait_job_finished",
    "AskInput": "ask_for_input",
    "QuestionAnswer": "ask_questions",
    "PlaytestLook": "look",
}

#: Offered to external clients unconditionally by the relay table, yet absent
#: from the relayed capture: the registry layer filters them out. `video_capture`
#: left this set on 2026-11-24 when the default-flag capture showed it relayed.
OFFERED_BUT_NOT_RELAYED = {
    "start_multi_player_agents",
    "stop_multi_player_agents",
    "multi_player_agents_communication",
    "wait_for_multi_player_agents_communication",
}

#: Relayed while every gate on them resolves nowhere - the settings file does
#: not record the flags, so a live build is the only authority on their value.
#: generate_avatar left this set on 2026-12-17 when Studio started recording
#: FFlagAssistantAvatarGenTool=true.
RELAYED_WITH_UNRESOLVED_GATES = {"open_cloud_invoke"}


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _convert(internal):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", internal).lower()


class SnapshotIsPinned(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.capture = _read(CAPTURE_PATH)
        with open(SNAPSHOT_PATH, encoding="utf-8") as handle:
            cls.committed = handle.read()
        cls.snapshot = json.loads(cls.committed)
        cls.tools = cls.snapshot["tools"]

    def test_a_fresh_build_reproduces_the_committed_snapshot(self):
        fresh = (
            json.dumps(
                build_snapshot(self.capture, _read(FLAGS_PATH), _read(TOOLS_PATH)),
                indent=2,
                sort_keys=False,
            )
            + "\n"
        )
        self.assertEqual(
            self.committed,
            fresh,
            "contract/upstream_tool_gates.json is not what build_snapshot() "
            "produces from the committed capture and the two contract files",
        )

    def test_the_capture_carries_provenance_for_all_three_inputs(self):
        sources = self.capture["sources"]
        for key in ("repo", "branch", "build", "commit", "names", "registry", "relay"):
            self.assertTrue(sources.get(key), "capture has no %s" % key)
        self.assertEqual(self.snapshot["sources"]["tracker"], sources)

    def test_the_capture_is_a_projection_of_the_names_it_parsed(self):
        self.assertEqual(self.capture["tool_count"], len(self.capture["tools"]))
        self.assertEqual(sorted(self.tools), sorted(self.capture["tools"]))
        self.assertEqual(self.snapshot["tool_count"], len(self.tools))
        self.assertEqual(
            self.snapshot["gated_count"],
            sum(1 for tool in self.tools.values() if tool["registry_gated_by"]),
        )
        self.assertEqual(
            self.snapshot["relayed_count"],
            sum(1 for tool in self.tools.values() if tool["relayed"]),
        )

    def test_the_trust_label_is_not_the_relayed_surface(self):
        self.assertEqual(self.snapshot["trust"], "upstream_tool_gates")
        self.assertNotEqual(self.snapshot["trust"], TRUST_UPSTREAM)

    def test_counts_are_pinned(self):
        """Deliberate surface numbers: a build that moves them is a build whose
        map changed, and that is a commit, not a silent refresh."""
        self.assertEqual(self.snapshot["tool_count"], 57)
        # 44, not 41: the 2026-12-17 default-profile refresh recorded
        # FFlagAssistantListPluginGuisTool / FFlagAssistantMcpListPlaceTool as
        # true (and CapturePluginGuiTool default flipped), so capture_plugin_gui,
        # list_place and list_plugin_guis are now relayed. The capture itself is
        # unchanged (57 tools, same tracker build); only the joined defaults
        # moved because upstream_flags.json/upstream_tools.json were refreshed.
        self.assertEqual(self.snapshot["relayed_count"], 44)
        self.assertEqual(self.snapshot["gated_count"], 24)


class NamesAreNotDerivable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = _read(SNAPSHOT_PATH)["tools"]

    def test_the_wire_names_are_unique_and_wire_shaped(self):
        self.assertEqual(len(self.tools), len(set(self.tools)))
        for wire in self.tools:
            self.assertRegex(wire, r"^[a-z][a-z0-9_]*$")

    def test_ten_names_differ_from_a_case_conversion(self):
        """Pins why the committed map exists. If the internal names are ever
        "tidied" this fails rather than letting a conversion stand in for it."""
        for internal, wire in NOT_A_CONVERSION.items():
            self.assertIn(wire, self.tools, "%s disappeared" % wire)
            self.assertEqual(self.tools[wire]["internal_name"], internal)
            self.assertNotEqual(
                _convert(internal),
                wire,
                "%s now converts cleanly; the irregular-name table needs pruning"
                % internal,
            )

    def test_every_relayed_tool_is_declared_here(self):
        relayed = {tool["name"] for tool in _read(TOOLS_PATH)["tools"]}
        # 50 as of the 2026-12-17 default capture (was 41 on 2026-11-24).
        self.assertEqual(len(relayed), 50)


class TheTwoLayersStayDistinct(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = _read(SNAPSHOT_PATH)["tools"]

    def test_auto_setup_avatar_is_relayed_while_its_registry_gate_is_unrecorded(self):
        """The case that forced this file: the relay table offers it
        unconditionally, the registry gates it, and the gate resolves nowhere."""
        tool = self.tools["auto_setup_avatar"]
        self.assertTrue(tool["relayed"])
        self.assertEqual(
            [entry["gate"] for entry in tool["registry_gated_by"]],
            ["FFlagAssistantAvatarAutoSetupTool"],
        )
        self.assertIsNone(tool["registry_gated_by"][0]["default"])
        self.assertEqual(tool["relay"]["external"], ALWAYS)

    def test_collapsing_the_layers_would_be_wrong(self):
        """Neither field alone reproduces the relayed set - which is the reason
        both are recorded rather than one derived boolean."""
        offered = {
            wire for wire, tool in self.tools.items()
            if tool["relay"] and tool["relay"]["external"] == ALWAYS
        }
        relayed = {wire for wire, tool in self.tools.items() if tool["relayed"]}
        unblocked = {
            wire for wire, tool in self.tools.items()
            if not tool["registry_gated_by"] or tool["listed_in"]
        }
        self.assertNotEqual(offered, relayed)
        self.assertNotEqual(unblocked, relayed)
        self.assertEqual(offered - relayed, OFFERED_BUT_NOT_RELAYED)

    def test_the_tools_offered_but_absent_from_the_capture_are_still_the_same_four(self):
        found = {
            wire for wire, tool in self.tools.items()
            if tool["relay"]
            and tool["relay"]["external"] == ALWAYS
            and not tool["relayed"]
        }
        self.assertEqual(found, OFFERED_BUT_NOT_RELAYED)

    def test_the_relayed_tools_with_no_resolvable_gate_are_still_the_same_two(self):
        def unresolved(values):
            if values in (ALWAYS, NEVER, None):
                return False
            return all(entry["default"] is None for entry in values)

        found = {
            wire for wire, tool in self.tools.items()
            if tool["relayed"] and tool["relay"] and unresolved(tool["relay"]["external"])
        }
        self.assertEqual(found, RELAYED_WITH_UNRESOLVED_GATES)

    def test_a_relay_cell_is_a_word_or_a_gate_list(self):
        kinds = {"always": 0, "never": 0, "gates": 0, "none": 0}
        for wire, tool in self.tools.items():
            cell = tool["relay"]
            if cell is None:
                kinds["none"] += 1
                continue
            for side in ("internal", "external"):
                value = cell[side]
                if value == ALWAYS:
                    kinds["always"] += 1
                elif value == NEVER:
                    kinds["never"] += 1
                else:
                    self.assertIsInstance(value, list, wire)
                    for entry in value:
                        self.assertEqual(sorted(entry), ["default", "gate"], wire)
                        self.assertIsInstance(entry["gate"], str)
                        kinds["gates"] += 1
        self.assertEqual(kinds["none"], 1, "exactly one name has no relay cell")
        self.assertGreater(kinds["always"], 0)
        self.assertGreater(kinds["never"], 0)


class DefaultsAreJoinedNotCopied(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = _read(SNAPSHOT_PATH)["tools"]
        cls.flags = _read(FLAGS_PATH)["flags"]

    def test_every_default_is_a_bool_or_null(self):
        for wire, tool in self.tools.items():
            for entry in tool["registry_gated_by"]:
                self.assertIn(entry["default"], (True, False, None), wire)
            cell = tool["relay"] or {}
            for side in ("internal", "external"):
                value = cell.get(side)
                if isinstance(value, list):
                    for entry in value:
                        self.assertIn(entry["default"], (True, False, None), wire)

    def test_null_means_unrecorded_and_nothing_else(self):
        """A null default is a fact about the settings file, not about the tool."""
        for wire, tool in self.tools.items():
            for entry in tool["registry_gated_by"]:
                if entry["default"] is None:
                    self.assertNotIn(entry["gate"], self.flags, wire)
                else:
                    self.assertEqual(self.flags[entry["gate"]]["default"], entry["default"])

    def test_the_relayed_flag_matches_the_captured_catalog(self):
        import json as _json
        with open(TOOLS_PATH, encoding="utf-8") as handle:
            relayed = {tool["name"] for tool in _json.load(handle)["tools"]}
        marked = {wire for wire, tool in self.tools.items() if tool["relayed"]}
        # The tracker-derived capture is from build 0.748.0.7481526 and cannot be
        # rebuilt offline. The 2026-12-17 default proxy capture added 9 relayed
        # tools; 6 of those are absent from the capture, so the gate snapshot
        # cannot mark them relayed until the capture is refreshed from a tracker
        # checkout (build_tool_gates.py --from <tracker>).
        missing_from_capture = relayed - set(self.tools)
        self.assertEqual(
            missing_from_capture,
            {
                "close_place",
                "generate_animation_from_video",
                "get_best_practices",
                "get_permissions",
                "open_place",
                "request_permission_change",
            },
            "relayed tools missing from tool-gates capture changed; refresh the "
            "capture from a tracker checkout or update this pinned gap",
        )
        self.assertEqual(marked, relayed - missing_from_capture)


if __name__ == "__main__":
    unittest.main()
