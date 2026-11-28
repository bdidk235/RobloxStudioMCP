"""Which flag gates which Studio tool, and which layer decides what a client sees.

Why a third file
----------------
'contract/upstream_tools.json' says which tools the proxy relays *today*.
'contract/upstream_flags.json' says what the build's flags default to. Neither
answers the question that decides whether a tool can appear: which flag gates it.

Two layers answer it, and they are not the same table:

* the **registry** - 'BuiltInStandalonePlugins/Assistant/Src/Util/StudioTools.luac.s'
  builds the Assistant's own tool tables ('DefaultTools', 'ExperimentalTools'),
  and an entry is absent from those tables when its flag is off.
* the **relay table** - 'BuiltInStandalonePlugins/Assistant/Src/Host/startMcpHost.luac.s'
  carries, per tool, 'internal' and 'external' availability: what the Assistant's
  model may call, and what an external MCP client is offered. That second value
  is what a relayed 'tools/list' reflects.

They disagree, and the disagreement is the finding:

* 'auto_setup_avatar' is relayed although the registry gates it behind
  'FFlagAssistantAvatarAutoSetupTool', which the settings file does not record.
  The relay table lists it 'internal = True, external = True' - unconditional.
  So the relay layer does not read the registry's gate at all.
* 'start_multi_player_agents', 'stop_multi_player_agents',
  'multi_player_agents_communication' and
  'wait_for_multi_player_agents_communication' are 'external = True' in the relay
  table yet absent from the relayed capture - the registry layer filtering them
  out. 'video_capture' sat in this set until the 2026-11-24 default-flag capture
  showed it relayed, which is the same observation from the other side: these
  edges are recorded because a flag decides them, not a name.
* 'generate_avatar' and 'open_cloud_invoke' are relayed while every gate on them
  reads unrecorded.

No single rule reproduces the relayed set - 41 tools from a default-flag
Studio (39 until Studio recorded `FFlagAssistantActivatePluginTool` true, later
on 2026-11-24), 49 with one machine's overrides, and 49 again from a proxy with
no Studio attached, which relays its whole catalog - which is why both edges
are recorded here rather than reduced to one boolean.

Scope
-----
Flag edges and relay availability only. The registry also carries the per-mode
allowlists ('AssistantModeToolsAllowlist': Agent, Plan) and
'ExperimentFeatureTools'; those answer "may this model call it in this mode", not
"can a client see it", and folding them in would make one file answer two
questions badly. Studio persists the user's own copy of that allowlist as
'AssistantModeToolStates' in its AssistantSettings file - measured 2026-11-24 as
{"Agent": {"execute_luau": true}}.

What is committed, and what that costs
--------------------------------------
The derived facts - names, registry gates, relay values, provenance - as
'contract/upstream_tool_gates_capture.json'. The disassembly is **not** committed:
it is another project's content and it is bytecode, and the useful part is 57
rows. The cost is stated rather than hidden: the capture cannot be re-derived
offline, because its inputs are not in this repository. Refreshing needs a
tracker checkout::

    python contract/build_tool_gates.py --from /path/to/tracker

Everything downstream is reproducible offline and pinned by the suite: the
snapshot is a pure function of the capture plus the two committed contract files,
whose defaults and relayed set it copies and never invents.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CAPTURE_PATH = os.path.join(HERE, "upstream_tool_gates_capture.json")
SNAPSHOT_PATH = os.path.join(HERE, "upstream_tool_gates.json")
FLAGS_PATH = os.path.join(HERE, "upstream_flags.json")
TOOLS_PATH = os.path.join(HERE, "upstream_tools.json")

TRUST = "upstream_tool_gates"

TRACKER_REPO = "MaximumADHD/Roblox-Client-Tracker"
TRACKER_BRANCH = "roblox"
BUILD = "0.748.0.7481526"
COMMIT = "4f0309a13265353b6f60979162b44160c7cff303"
NAMES_FILE = (
    "CompiledPackages/AssistantHarness/575fc8d9/AssistantHarness/Engine/"
    "Providers/ToolNames.luac.s"
)
REGISTRY_FILE = "BuiltInStandalonePlugins/Assistant/Src/Util/StudioTools.luac.s"
RELAY_FILE = "BuiltInStandalonePlugins/Assistant/Src/Host/startMcpHost.luac.s"

#: Registry tables that decide availability. 'ExperimentFeatureTools' is built
#: empty in the module and filled elsewhere, so no name can be attributed to it.
LISTS = {"7": "DefaultTools", "8": "ExperimentalTools"}

FLAG_PREFIXES = ("DFFlag", "FFlag", "FString", "FInt", "EngineFeature")

#: Exported names that differ from what the tracker's ``ToolNames`` says. Both
#: 0.747 and 0.748 carry ``skill`` / ``list_skills`` - the tracker file did not
#: change - while the proxy publishes ``get_roblox_skill`` /
#: ``list_roblox_skills`` when ``FFlagAssistantMcpRobloxSkillToolNames`` is on
#: (true in this build, measured 2026-11-24 against a default-flag Studio). The
#: pin records what a caller sees, so the capture is keyed by the exported name
#: and the mapping is stated in ``sources.aliases`` rather than implied.
WIRE_ALIASES: Dict[str, str] = {
    "skill": "get_roblox_skill",
    "list_skills": "list_roblox_skills",
}

#: How a relay value is recorded: a literal becomes a word, a flag becomes a
#: list of gates that must all hold. 'always' / 'never' are the literals; a list
#: is the flag form. Documented here because it is the one mixed-type field.
ALWAYS = "always"
NEVER = "never"

_COMMENT = (
    "Tool -> flag edges for the Studio Assistant, from the client's compiled "
    "scripts. Two layers are recorded because either alone misleads: "
    "registry_gated_by is the Assistant's own tool tables (StudioTools), where a "
    "gated-off entry is absent; relay is the per-tool internal/external "
    "availability table (startMcpHost), where external is what an MCP client is "
    "offered - and it is a literal or a list of gates, never a bare boolean. "
    "relay values read always/never for the literals. A null default means the "
    "gate is real and upstream_flags.json does not record it, not that the tool "
    "is off. Relayed is what upstream_tools.json captured. Generated file; do "
    "not hand-edit."
)

_INSTRUCTION = re.compile(r"^\s*(\d+) ([A-Z_]+)\s*(.*)$")
_REF = re.compile(r'R(\d+) R(\d+) K\d+ \["([^"]+)"\]')
_JUMP = re.compile(r"\[\+(\d+)\]")
_STORE = re.compile(r"R\d+ R([78]) R\d+$")


def _instructions(text: str) -> List[Tuple[int, str, str]]:
    out = []
    for line in text.splitlines():
        match = _INSTRUCTION.match(line)
        if match:
            out.append((int(match.group(1)), match.group(2), match.group(3)))
    return out


def parse_names(text: str) -> Dict[str, str]:
    """Internal name -> wire name, from the frozen 'ToolNames' table.

    Compiled as LOADK wire / SETTABLEKS ["Internal"] pairs. Only wire-shaped
    values are kept, which drops the module's helper functions without having to
    name them one by one.
    """
    loaded: Dict[str, str] = {}
    pairs: Dict[str, str] = {}
    for _, op, args in _instructions(text):
        if op == "LOADK":
            match = re.search(r'R(\d+) K\d+ \["([^"]+)"\]', args)
            if match:
                loaded[match.group(1)] = match.group(2)
        elif op == "SETTABLEKS":
            match = re.search(r'R(\d+) R\d+ K\d+ \["([^"]+)"\]', args)
            if not match:
                continue
            wire = loaded.get(match.group(1))
            if wire and re.fullmatch(r"[a-z][a-z0-9_]*", wire):
                pairs[match.group(2)] = wire
    return pairs


def parse_registry(text: str) -> Dict[str, Dict[str, Any]]:
    """Internal name -> {'listed_in', 'gated_by'}, from the registry module.

    Two gate shapes compile and both are needed:

    * 'table[X] = flag and BuiltinTools[X]' - the flag read sits in the same
      block as the store.
    * 'if flag then ... end' - a JUMPIFNOT over one or more stores, so the gate
      belongs to every store inside the jump range. That is how one flag gates
      four multi-player tools, and how the plugin-GUI tools nest.
    """
    stack: List[Tuple[int, str]] = []
    blob: List[str] = []
    listed: Dict[str, Dict[str, Any]] = {}
    tool: Optional[str] = None
    utility = False
    pending: Optional[str] = None

    for pc, op, args in _instructions(text):
        stack = [entry for entry in stack if pc < entry[0]]
        ref = _REF.search(args)
        if op == "GETTABLEKS" and ref:
            base, name = ref.group(2), ref.group(3)
            if base == "2" and name.startswith(FLAG_PREFIXES):
                blob.append(name)
                pending = name
            elif base == "4":
                tool = name
        elif op == "MOVE" and args.strip().endswith("R6"):
            utility = True
        elif op == "JUMPIFNOT" and pending:
            jump = _JUMP.search(args)
            if jump:
                stack.append((pc + 1 + int(jump.group(1)), pending))
            pending = None
        else:
            store = _STORE.match(args.strip())
            if store and tool:
                outer = [gate for end, gate in stack]
                gates = outer + [gate for gate in blob if gate not in outer]
                if utility:
                    gates.append("FlagUtils.getIsAnimationGenEnabled()")
                listed[tool] = {"listed_in": LISTS[store.group(1)], "gated_by": gates}
                blob, tool, utility = [], None, False
    return listed


def parse_relay(text: str) -> Dict[str, Dict[str, Any]]:
    """Internal name -> {'internal', 'external'}, from the relay table.

    Each entry stores a two-key table against the tool name; a key holds a
    literal or a flag read, and 'CapturePluginGui' short-circuits two flags into
    'external', so the flags seen since the last assignment are joined.
    """
    table: Dict[str, Dict[str, Any]] = {}
    tool: Optional[str] = None
    internal: Any = None
    external: Any = None
    pending: List[str] = []

    for _, op, args in _instructions(text):
        ref = _REF.search(args)
        if op == "GETTABLEKS" and ref:
            if ref.group(2) == "37":
                tool = ref.group(3)
            elif ref.group(2) == "5" and ref.group(3).startswith(FLAG_PREFIXES):
                pending.append(ref.group(3))
        elif op == "DUPTABLE" and "internal" in args:
            internal = external = None
            for key in ("internal", "external"):
                literal = re.search(r'\["%s"\] = (True|False)' % key, args)
                if literal:
                    value = literal.group(1) == "True"
                    if key == "internal":
                        internal = value
                    else:
                        external = value
        elif op == "SETTABLEKS" and "R44" in args:
            if '["internal"]' in args:
                internal = list(pending)
            elif '["external"]' in args:
                external = list(pending)
            pending = []
        elif op == "SETTABLE" and re.match(r"R44 R42 R43$", args.strip()) and tool:
            table[tool] = {"internal": internal, "external": external}
            tool, internal, external, pending = None, None, None, []
    return table


def _relay_value(value: Any) -> Any:
    """A relay cell in its recorded form: a word, or a gate list."""
    if value is True:
        return ALWAYS
    if value is False:
        return NEVER
    if isinstance(value, list) and value:
        return list(value)
    return None


def build_capture(
    names: Mapping[str, str],
    listed: Mapping[str, Mapping[str, Any]],
    relayed: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    """The pins: names, both gate layers, and provenance."""
    tools: Dict[str, Any] = {}
    for internal, wire in sorted(names.items(), key=lambda pair: pair[1]):
        wire = WIRE_ALIASES.get(wire, wire)
        entry = listed.get(internal) or {}
        cell = relayed.get(internal)
        tools[wire] = {
            "internal_name": internal,
            "listed_in": entry.get("listed_in"),
            "registry_gated_by": list(entry.get("gated_by") or []),
            "relay": (
                {
                    "internal": _relay_value(cell.get("internal")),
                    "external": _relay_value(cell.get("external")),
                }
                if cell
                else None
            ),
        }
    return {
        "_comment": (
            "Derived from the Roblox client tracker, not from StudioAppSettings.json. "
            "Inputs are not in this repository - refresh with "
            "'python contract/build_tool_gates.py --from <tracker checkout>'. "
            "Generated file; do not hand-edit."
        ),
        "trust": TRUST,
        "sources": {
            "repo": TRACKER_REPO,
            "branch": TRACKER_BRANCH,
            "build": BUILD,
            "commit": COMMIT,
            "names": NAMES_FILE,
            "registry": REGISTRY_FILE,
            "relay": RELAY_FILE,
            "aliases": dict(WIRE_ALIASES),
        },
        "tool_count": len(tools),
        "tools": tools,
    }


def _gates(values: Any, known: Mapping[str, Any]) -> Any:
    """A relay cell joined with the flag snapshot, keeping the recorded shape."""
    if values in (ALWAYS, NEVER) or values is None:
        return values
    out = []
    for gate in values:
        record = known.get(gate)
        out.append({"gate": gate, "default": record.get("default") if record else None})
    return out


def build_snapshot(
    capture: Mapping[str, Any],
    flags: Mapping[str, Any],
    relayed: Mapping[str, Any],
) -> Dict[str, Any]:
    """The snapshot: the capture joined with what the other two files know.

    Defaults and the relayed set are copied from those files, never guessed - a
    gate whose default this file cannot find is recorded as null rather than
    assumed off.
    """
    known = flags.get("flags") or {}
    relayed_names = {tool["name"] for tool in relayed.get("tools") or []}
    tools: Dict[str, Any] = {}
    for wire, entry in capture["tools"].items():
        cell = entry.get("relay")
        tools[wire] = {
            "internal_name": entry["internal_name"],
            "listed_in": entry.get("listed_in"),
            "registry_gated_by": _gates(entry.get("registry_gated_by") or [], known),
            "relay": (
                {
                    "internal": _gates(cell.get("internal"), known),
                    "external": _gates(cell.get("external"), known),
                }
                if cell
                else None
            ),
            "relayed": wire in relayed_names,
        }
    return {
        "_comment": _COMMENT,
        "trust": TRUST,
        "sources": {
            "tracker": dict(capture["sources"]),
            "defaults": "contract/upstream_flags.json",
            "relayed": "contract/upstream_tools.json",
        },
        "tool_count": len(tools),
        "gated_count": sum(1 for tool in tools.values() if tool["registry_gated_by"]),
        "relayed_count": sum(1 for tool in tools.values() if tool["relayed"]),
        "tools": tools,
    }


def read_json(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: str, payload: Mapping[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=False)
        handle.write("\n")


def capture_from(names_path: str, registry_path: str, relay_path: str) -> Dict[str, Any]:
    with open(names_path, encoding="utf-8") as handle:
        names = parse_names(handle.read())
    with open(registry_path, encoding="utf-8") as handle:
        listed = parse_registry(handle.read())
    with open(relay_path, encoding="utf-8") as handle:
        relayed = parse_relay(handle.read())
    if not names:
        raise SystemExit("no tool names parsed from %s" % names_path)
    if not relayed:
        raise SystemExit("no relay entries parsed from %s" % relay_path)
    if not listed:
        raise SystemExit(
            "no registry entries parsed from %s - the disassembly shape changed, "
            "and an empty registry would write a capture claiming every tool is "
            "ungated" % registry_path
        )
    return build_capture(names, listed, relayed)


def search(pattern: str) -> int:
    snapshot = read_json(SNAPSHOT_PATH)
    matcher = re.compile(pattern, re.IGNORECASE)
    hits = []
    for wire, tool in snapshot["tools"].items():
        text = " ".join(
            [wire, tool["internal_name"], json.dumps(tool["registry_gated_by"]),
             json.dumps(tool["relay"])]
        )
        if matcher.search(text):
            hits.append((wire, tool))
    for wire, tool in hits:
        print(
            "%-42s %-12s relay:%-22s registry:%-42s %s"
            % (
                wire,
                tool["listed_in"] or "-",
                json.dumps(tool["relay"]["external"]) if tool["relay"] else "-",
                ", ".join(
                    "%s=%s" % (e["gate"], e["default"])
                    for e in tool["registry_gated_by"]
                )
                or "unconditional",
                "relayed" if tool["relayed"] else "-",
            )
        )
    print("%d of %d tools match %r" % (len(hits), snapshot["tool_count"], pattern))
    return 0 if hits else 1


def main(argv: Optional[List[str]] = None) -> int:  # noqa: ANN401 - argparse passthrough
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--from",
        dest="tracker",
        default=None,
        metavar="DIR",
        help="a tracker checkout; reads the three files by basename",
    )
    parser.add_argument("--names", default=None, metavar="PATH", help="ToolNames.luac.s")
    parser.add_argument("--registry", default=None, metavar="PATH", help="StudioTools.luac.s")
    parser.add_argument("--relay", default=None, metavar="PATH", help="startMcpHost.luac.s")
    parser.add_argument(
        "--search",
        default=None,
        metavar="PATTERN",
        help="print matching tools from the committed snapshot and exit",
    )
    args = parser.parse_args(argv)

    if args.search:
        return search(args.search)

    names_path, registry_path, relay_path = args.names, args.registry, args.relay
    if args.tracker:
        names_path = names_path or os.path.join(args.tracker, os.path.basename(NAMES_FILE))
        registry_path = registry_path or os.path.join(
            args.tracker, os.path.basename(REGISTRY_FILE)
        )
        relay_path = relay_path or os.path.join(args.tracker, os.path.basename(RELAY_FILE))
    if names_path or registry_path or relay_path:
        if not (names_path and registry_path and relay_path):
            print("--names, --registry and --relay are all required", file=sys.stderr)
            return 2
        for path in (names_path, registry_path, relay_path):
            if not os.path.isfile(path):
                print("no such file: %s" % path, file=sys.stderr)
                return 2
        capture = capture_from(names_path, registry_path, relay_path)
        write_json(CAPTURE_PATH, capture)
        print(
            "captured %d names, %d registry-gated, %d with a relay cell -> %s"
            % (
                capture["tool_count"],
                sum(1 for t in capture["tools"].values() if t["registry_gated_by"]),
                sum(1 for t in capture["tools"].values() if t["relay"]),
                os.path.relpath(CAPTURE_PATH, ROOT),
            )
        )
    else:
        capture = read_json(CAPTURE_PATH)

    snapshot = build_snapshot(capture, read_json(FLAGS_PATH), read_json(TOOLS_PATH))
    write_json(SNAPSHOT_PATH, snapshot)
    print(
        "wrote %s: %d tools, %d registry-gated, %d relayed (trust: %s)"
        % (
            os.path.relpath(SNAPSHOT_PATH, ROOT),
            snapshot["tool_count"],
            snapshot["gated_count"],
            snapshot["relayed_count"],
            snapshot["trust"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
