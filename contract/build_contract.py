"""The Python tool contract, generated from the Python side.

Why a generated file rather than a hand-written list
---------------------------------------------------
The tool surface is the kind of thing that is *believed*
rather than enforced. It once drifted - three tools missing, and
six schemas differing - with nothing to notice, because the tests only
checked the tools loosely.

So the contract is a file, the suite reads it, and it cannot drift without a test
failing. Regenerating it is a deliberate act:

    python contract/build_contract.py

and the diff in the commit message is then the contract report.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONTRACT = os.path.join(HERE, "tools.json")

sys.path.insert(0, os.path.join(ROOT, "python", "src"))

#: Relayed Studio tools that have a better extended_* equivalent, and the
#: steer appended to each tool's own description.
#:
#: **Why the relayed tool's description and not a skill.** The model decides
#: which tool to call while reading the tool list, and the list is the only
#: always-on surface. A skill is opt-in, so a trap that lives only there has
#: already been chosen by the time anyone reads it - which is why
#: `screen_capture` capturing the wrong Studio was invisible: the trap was in
#: `rsx-capture`, not where the choice gets made.
#:
#: Every entry below is a **measured** reason, not a preference:
#:
#: ``multi_edit``      - fails the entire call if any one edit is invalid, and
#:   does not read the target first, so an edit against a stale read silently
#:   writes the wrong file.
#: ``screen_capture``  - JPEG only, and it smears 1px edges. It also does not
#:   name the ``studio_id`` it captured, whereas ``extended_capture`` returns it
#:   and can write to a file instead of shipping megabytes. (An earlier entry
#:   here claimed this tool took an *optional* ``studio_id`` and silently
#:   captured the wrong Studio. Measured 2026-10-01: the schema **requires**
#:   ``studio_id`` and refuses the call without it, so that hazard does not
#:   occur. The entry was corrected rather than kept, because a steer that
#:   names a failure the model would otherwise walk into is worth nothing once
#:   the failure cannot happen.)
#: ``script_grep``     - returns no context lines, so every hit costs a
#:   follow-up ``script_read`` to see the match.
#: ``get_console_output`` - returns the whole buffer every time, so polling it
#:   re-ships everything already seen. ``extended_watch_output`` returns only
#:   lines since the last call.
#: ``script_search``   - returns paths only; reading each one is a separate call.
#: ``execute_luau``    - fine for short snippets. Only steer when the code is
#:   long enough to be awkward to inline.
#:
#: Kept deliberately small. Every entry is permanent cost on every session, so
#: a steer must name a **failure the model would otherwise walk into**, not
#: merely a tool that exists. Notes are terse for the same reason.
#: One note per pair of spellings. `ToolNames` says `skill` / `list_skills` in
#: both builds; the proxy exports the `*_roblox_skills` names when
#: `FFlagAssistantMcpRobloxSkillToolNames` is on. Both are in the wild and two
#: identical literals in the table below is what drifts when one copy is edited.
_SKILL_FETCH_STEER = (
    "NOTE: prefer extended_skill - read it before starting work that "
    "touches this transport, then act on it; it serves the local rsx-* "
    "skills and relays any Studio skill by name, saying which answered."
)
_SKILL_LIST_STEER = (
    "NOTE: prefer extended_skill to read one of these by name - this is "
    "Studio roster data, names and descriptions only, and that tool also "
    "serves the local rsx-* skills."
)

_STEERS: Tuple[Tuple[str, str], ...] = (
    (
        "multi_edit",
        "NOTE: prefer extended_write_script for a full-file replacement, or "
        "extended_update_script for targeted edits - this fails the whole call "
        "if any one edit is invalid, and does not read the target first.",
    ),
    (
        "execute_luau",
        "NOTE: prefer extended_execute_luau_from_file when the code lives in a "
        "file. Pass datamodel_type either way: the default is Edit, Client is "
        "where PlayerGui and live GUI geometry live, and Client/Server exist "
        "only while playing.",
    ),
    (
        "screen_capture",
        "NOTE: prefer extended_capture when the pixels are the measurement - "
        "this is JPEG (smears 1px edges); extended_capture names the studio_id "
        "it captured and can save to a file instead of returning megabytes. "
        "Capture renders what Play draws; execute_luau reads data, and needs "
        "datamodel_type Client for PlayerGui.",
    ),
    (
        "script_grep",
        "NOTE: prefer extended_script_grep - this returns no context lines, so "
        "each hit costs a separate script_read to see.",
    ),
    (
        "get_console_output",
        "NOTE: prefer extended_watch_output when polling - this returns the "
        "whole buffer every time, re-sending lines you already have.",
    ),
    (
        "script_search",
        "NOTE: prefer extended_script_search_and_read to also batch-read the "
        "sources; this returns paths only.",
    ),
    (
        "skill",
        _SKILL_FETCH_STEER,
    ),
    (
        "get_roblox_skill",
        _SKILL_FETCH_STEER,
    ),
    (
        "list_skills",
        _SKILL_LIST_STEER,
    ),
    (
        "list_roblox_skills",
        _SKILL_LIST_STEER,
    ),
)


#: Per-tool and total description caps. Enforced by the suite; see the
#: "Remaining" section of TODO.md for why the total is the binding one.
PER_TOOL_CAP = 450
#: Raised from 2,700 on 2026-10-01. The old cap forced a choice between saying
#: what an action *returns* and staying under budget, which is the wrong trade:
#: an agent that does not know a launch hands back a `studio_id` will make a
#: second call to find one, and the cap was dictating tool behaviour. What the
#: cap is for is preventing prose that is not what/when/why - and that is
#: enforced by reading each description, not by starving them. The list is paid
#: on every call of every session, so the number still matters; it now covers
#: the information needed to *use* a tool, not only to recognise one.
#:
#: Raised to 4,200 on 2026-11-23 by decision, for three things the earlier cap
#: could not fit: the skill namespace (rsx-* local, everything else relayed,
#: with the Studio roster on a different tool), the video split
#: (extended_capture is PNG and motion is the relayed video_capture), and the
#: launch result a caller has to act on (started_but_unidentified means do not
#: relaunch). Headroom is not permission to pad - the test for a sentence is
#: still whether a caller gets something wrong without it.
TOTAL_CAP = 4200


def steers() -> List[Dict[str, str]]:
    """The relay-to-extended steering table, in the contract.

    Lives here rather than in the implementation so it is generated once and
    asserted by the suite, exactly like the tool surface. Two hand-written
    copies of this table would drift, and the failure mode is a model quietly
    choosing the worse tool - invisible, because the worse tool still works.
    """
    return [{"name": name, "note": note} for name, note in _STEERS]


def _normalise_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Reduce a schema to the parts that must match across implementations.

    Only the *shape* is contractual: the property names, their JSON types, which
    are required, and the read-only hint. Defaults are recorded but not compared,
    because one side may legitimately spell a default differently while behaving
    the same.

    **Parameter descriptions are neither compared nor budgeted.** An earlier
    version of this docstring said they were "separately budgeted". That was
    false: measured 2026-10-04, `TOTAL_CAP` counts tool descriptions only (3025
    against a 3200 cap) while parameter descriptions total 3591 and sit outside
    every ceiling. Corrected rather than acted on, because not comparing wording is
    still right - it only ever mattered for cross-implementation drift, and there
    is one implementation now. The false clause is removed instead of being
    papered over with a new budget.

    The place to spend documentation effort is therefore the parameter
    descriptions, where the cap does not bind and an agent's choices are actually
    made. The 14-way duplication of the `studio_id` description - which had
    already drifted into three variants - was the observable cost of there being
    no gate over that text; it is now one shared constant.

    `read_only` was added after measuring that 7 tools were marked read-only
    while a past variant marked **none**, with nothing able to notice. The hint is what tells a
    client a tool only observes, so it may run those in parallel; unmarked is read
    as "may mutate", so omitting it is *safe* but needlessly serial. A client that
    grants parallel execution from the hint is the reason it has to match.

    What this deliberately does **not** do is compare implementation internals.
    The point is that a caller gets a stable surface, not that the code matches.
    """
    properties = {}
    for name, spec in (schema.get("properties") or {}).items():
        entry: Dict[str, Any] = {"type": spec.get("type")}
        if "items" in spec:
            entry["items_type"] = (spec.get("items") or {}).get("type")
        if "default" in spec:
            entry["has_default"] = True
        if spec.get("enum"):
            entry["enum"] = list(spec["enum"])
        properties[name] = entry
    return {
        "properties": properties,
        "required": sorted(schema.get("required") or []),
    }


def build() -> Dict[str, Any]:
    from roblox_studio_mcp.extended_server import _EXTENDED_TOOLS

    tools: List[Dict[str, Any]] = []
    for tool in sorted(_EXTENDED_TOOLS, key=lambda t: t.name):
        tools.append(
            {
                "name": tool.name,
                "description_chars": len(tool.description),
                "read_only": bool(getattr(tool, "read_only", False)),
                "schema": _normalise_schema(tool.input_schema),
            }
        )

    total = sum(t["description_chars"] for t in tools)
    return {
        "_comment": (
            "Generated by contract/build_contract.py from the Python server. "
            "The test suite asserts against this file; do not hand-edit. "
            "Regenerate when the tool surface changes on purpose."
        ),
        "per_tool_description_cap": PER_TOOL_CAP,
        "total_description_cap": TOTAL_CAP,
        "total_description_chars": total,
        "tool_count": len(tools),
        "steers": steers(),
        "tools": tools,
    }


def main() -> int:
    contract = build()
    with open(CONTRACT, "w", encoding="utf-8") as handle:
        json.dump(contract, handle, indent=2, sort_keys=False)
        handle.write("\n")
    print(
        "wrote %s: %d tools, %d/%d description chars"
        % (
            os.path.relpath(CONTRACT, ROOT),
            contract["tool_count"],
            contract["total_description_chars"],
            contract["total_description_cap"],
        )
    )
    over = [
        t["name"]
        for t in contract["tools"]
        if t["description_chars"] > contract["per_tool_description_cap"]
    ]
    if over:
        print("WARNING: over the per-tool cap: %s" % ", ".join(over))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
