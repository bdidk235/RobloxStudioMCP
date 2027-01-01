"""Extended stdio MCP server that wraps the Studio MCP with write/update tools.

This server is a thin layer over the standard Studio MCP proxy that adds
extended tools on top of the raw Studio MCP tools; ``_EXTENDED_TOOLS`` is the
single source of truth for the current list and schemas (scripts, discovery,
capture, playtests, sessions, places, skills).

The server connects to a running Studio instance via the standard Studio MCP
proxy, then exposes the extended tools alongside the raw ones.  Claude Code (or
any MCP client) points at this server instead of the base one.

Launch it as a stdio server::

    python -m roblox_studio_mcp.extended_server

In Claude Code's settings.json, point the MCP server at this module::

    "mcpServers": {
        "roblox-studio-extended": {
            "command": "python",
            "args": ["-m", "roblox_studio_mcp.extended_server"]
        }
    }
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import sys
from typing import (
    Any,
    Awaitable,
    Callable,
    Dict,
    Iterable,
    List,
    Optional,
)

from .client import MCPClient
from .errors import JSONRPCError
from .extended.errors import ToolError, WITNESS_MISMATCH, classify, describe
from .roblox import default_args, default_command, default_shell
from .types import Tool

from .extended import RobloxStudio as _RobloxStudio
from .extended.grep import extended_script_grep as _grep
from .extended.writer import write_script as _write
from .extended.updater import update_script as _update, UpdateResult


#: Relayed tools that have a better `extended_*` equivalent, and the steer
#: appended to each relayed description. Mirrored into `contract/tools.json` by
#: `contract/build_contract.py` and asserted by the Python suite, because a
#: hand-written copy would drift - and the failure mode is a model
#: quietly choosing the worse tool, which is invisible because the worse tool
#: still works. See `contract/build_contract.py::_STEERS` for the measured reason
#: behind each entry.
#:
#: Why the relayed description rather than a skill: the model chooses a tool
#: while reading the tool list, which is the only always-on surface. A skill is
#: opt-in, so a trap living only there has already been walked into by the time
#: anyone reads it.
#: The skill tools come in two exported spellings: the tracker's `ToolNames`
#: still says `skill` / `list_skills` in both 0.747 and 0.748, while the proxy
#: exports `get_roblox_skill` / `list_roblox_skills` when
#: `FFlagAssistantMcpRobloxSkillToolNames` is on (true in this build). One note
#: serves both, written once: two identical literals in the table below is
#: exactly what drifts when one copy is edited.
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


_STEERS: Dict[str, str] = {
    "multi_edit": (
        "NOTE: prefer extended_write_script for a full-file replacement, or "
        "extended_update_script for targeted edits - this fails the whole call "
        "if any one edit is invalid, and does not read the target first."
    ),
    "execute_luau": (
        "NOTE: prefer extended_execute_luau_from_file for file code. Pass "
        "datamodel_type (default Edit; Client/Server only while playing; "
        "Client for PlayerGui). Read extended_skill rsx-transport for "
        "return/size/shape traps."
    ),
    "screen_capture": (
        "NOTE: prefer extended_capture when the pixels are the measurement - "
        "this is JPEG (smears 1px edges); extended_capture names the studio_id "
        "it captured and can save to a file instead of returning megabytes. "
        "Capture renders what Play draws; execute_luau reads data, and needs "
        "datamodel_type Client for PlayerGui."
    ),
    "script_grep": (
        "NOTE: prefer extended_script_grep - this returns no context lines, so "
        "each hit costs a separate script_read to see."
    ),
    "get_console_output": (
        "NOTE: prefer extended_watch_output when polling - this returns the "
        "whole buffer every time, re-sending lines you already have."
    ),
    "script_search": (
        "NOTE: prefer extended_script_search_and_read to also batch-read the "
        "sources; this returns paths only."
    ),
    "skill": _SKILL_FETCH_STEER,
    "get_roblox_skill": _SKILL_FETCH_STEER,
    "list_skills": _SKILL_LIST_STEER,
    "list_roblox_skills": _SKILL_LIST_STEER,
}


# --------------------------------------------------------------------------- #
# Extended tool definitions (for tools/list)
# --------------------------------------------------------------------------- #

#: One description for the ``studio_id`` argument, shared by every tool that takes
#: it. It was previously inlined 14 times and had already drifted into three
#: variants - ten said only "Optional explicit studio_id to target", three added
#: "Auto-detected if omitted", and one said "For stop: which Studio to terminate".
#:
#: A shared constant because duplicated text drifts, and because the rule an agent
#: most needs is the one no schema can state on its own: **omitting this is safe
#: only when the answer is unambiguous.** With several Studios attached there is no
#: single right target, so the call is refused and the candidate ids come back in
#: the error. An agent reading ten identically-shaped hints has no way to know that,
#: and the failure arrives as a refusal that reads like a broken tool.
#:
#: Parameter descriptions are deliberately *not* counted by
#: ``total_description_cap`` - measured 2026-10-04: tool descriptions total 3025
#: against a 3200 cap, while parameter descriptions total 3591 and sit outside it.
#: So the accurate place to spend documentation effort is here, where the cap does
#: not bind, rather than in a tool description where it does.
_STUDIO_ID_DESCRIPTION = (
    "Optional explicit studio_id to target. Auto-detected when exactly one "
    "Studio is attached. Omit it, or pass the id from extended_list_studios when "
    "several are: with more than one there is no single right target, so the call "
    "is refused and the candidate ids come back in the error."
)

_EXTENDED_TOOLS: List[Tool] = [
    Tool(
        name="extended_write_script",
        description=(
            "Replace a game-tree script's whole body. Atomic, and returns "
            '"unchanged" without writing when the content already matches. '
            "Prefer over raw multi_edit, which fails the entire call if any one "
            "part is invalid."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "target_path": {
                    "type": "string",
                    "description": (
                        'DataModel dot-path (e.g. game.ServerScriptService.MyScript).  '
                        'Must start with "game.".'
                    ),
                },
                "content": {
                    "type": "string",
                    "description": "The new full text of the script.",
                },
                "className": {
                    "type": "string",
                    "default": "Script",
                    "description": (
                        "Roblox class when creating a new script (Script, "
                        "LocalScript, ModuleScript).  Only used with "
                        "create_if_missing.  Default: Script."
                    ),
                },
                "create_if_missing": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "If true, create the script via execute_luau when it "
                        "doesn't exist yet.  If false (default), a missing "
                        "script is an error."
                    ),
                },
                "studio_id": {
                    "type": "string",
                    "description": _STUDIO_ID_DESCRIPTION,
                },
            },
            "required": ["target_path", "content"],
        },
    ),
    Tool(
        name="extended_update_script",
        description=(
            "Batch replacements in a game-tree script; one bad edit skips "
            "instead of sinking the call, unlike multi_edit. Anchors exact, "
            "then without script_read line numbers, then ignoring trailing "
            "whitespace, and says which. strict:true refuses a fallback."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "target_path": {
                    "type": "string",
                    "description": (
                        'DataModel dot-path (e.g. game.ServerScriptService.MyScript).  '
                        'Must start with "game.".'
                    ),
                },
                "edits": {
                    "type": "array",
                    "description": (
                        "List of edit objects.  Edits are applied in order; each "
                        "operates on the result of the previous edit.  Edits whose "
                        "old_string is not found or matches new_string are skipped "
                        "with a warning by default."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "old_string": {
                                "type": "string",
                                "description": (
                                    "Exact text to match (must appear exactly once "
                                    "unless replace_all is true)."
                                ),
                            },
                            "new_string": {
                                "type": "string",
                                "description": (
                                    "Replacement text (must differ from old_string)."
                                ),
                            },
                            "replace_all": {
                                "type": "boolean",
                                "default": False,
                                "description": (
                                    "Like Edit's replaceAll: replace every occurrence "
                                    "of old_string instead of requiring exactly one match."
                                ),
                            },
                        },
                        "required": ["old_string", "new_string"],
                    },
                },
                "skip_missing": {
                    "type": "boolean",
                    "default": True,
                    "description": (
                        "If true (default), skip edits whose old_string is missing "
                        "or ambiguous.  If false, raise an Edit-like error instead."
                    ),
                },
                "skip_no_ops": {
                    "type": "boolean",
                    "default": True,
                    "description": (
                        "If true (default), skip edits where old_string == "
                        "new_string.  If false, raise an error instead."
                    ),
                },
                "strict": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "If true, only a byte-exact old_string is applied; a match "
                        "that needed the prefix-stripped or trailing-whitespace "
                        "fallback raises instead.  Off by default."
                    ),
                },
                "studio_id": {
                    "type": "string",
                    "description": _STUDIO_ID_DESCRIPTION,
                },
            },
            "required": ["target_path", "edits"],
        },
    ),
    Tool(
        name="extended_script_grep",
        description=(
            "Search script contents with surrounding context, in file order (not "
            "ranked). Substring by default, regex with regex:true. Prefer over "
            "raw script_grep, which returns no context."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Substring or regex to grep for (depending on regex flag).",
                },
                "root_path": {
                    "type": "string",
                    "description": (
                        "Dot-path to start from (e.g. game.ServerScriptService). "
                        "Filtered here: the relayed script_grep takes no path and "
                        "answers from the whole game."
                    ),
                },
                "context_lines": {
                    "type": "integer",
                    "default": 3,
                    "description": "Number of context lines around each hit (0-10, default 3).",
                },
                "regex": {
                    "type": "boolean",
                    "default": False,
                    "description": "When true, treat query as a Luau/PCRE regex.",
                },
                "instance_type": {
                    "type": "string",
                    "description": "Only match Luau containers of this Instance type.",
                },
                "max_results": {
                    "type": "integer",
                    "default": 30,
                    "description": (
                        "Cap on returned hits (1-50, default 30). The relayed "
                        "script_grep stops at 50 matches, so a larger cap is "
                        "refused rather than silently short."
                    ),
                },
                "studio_id": {
                    "type": "string",
                    "description": _STUDIO_ID_DESCRIPTION,
                },
            },
            "required": ["query"],
        },
    ),
]


# --------------------------------------------------------------------------- #
# Tool implementations
# --------------------------------------------------------------------------- #

def _require_str(arguments: Dict[str, Any], field: str) -> str:
    value = arguments.get(field)
    if not isinstance(value, str) or not value:
        # The received value is in the message because "must be a non-empty
        # string" alone cannot tell the caller whether it sent `""`, `42` or
        # `null`, and those three need three different fixes.
        raise ToolError(
            "INVALID_ARGUMENT",
            f"{field} must be a non-empty string, got {describe(value)}.",
        )
    return value


def _optional_int(
    arguments: Dict[str, Any], field: str, *, minimum: int
) -> Optional[int]:
    value = arguments.get(field)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"{field} must be an integer, got {describe(value)}.",
        )
    if value < minimum:
        raise ToolError(
            "INVALID_ARGUMENT",
            f"{field} must be at least {minimum}, got {describe(value)}.",
        )
    return value


def _error_payload(exc: BaseException) -> Dict[str, Any]:
    """A JSON-RPC error carrying a stable code and structured data.

    ``-32000`` stays the JSON-RPC numeric code because that is what the
    transport and existing clients expect. The stable string code lives in
    ``data.code`` for callers that want to branch; ``error.code`` is never the
    stable string.
    """
    err = classify(exc)
    return {
        "code": -32000,
        "message": err.message,
        # Flat: the tool-specific keys sit beside `code`, not nested under it.
        # They used to nest under `data.details`, so a caller branching on
        # `data.unknown` read nothing. A nested payload fails silently on
        # exactly the branch a caller wrote.
        "data": {"code": err.code, **err.data},
    }


async def _call_extended_write(
    client: MCPClient,
    arguments: Dict[str, Any],
) -> Dict[str, Any]:
    target_path: str = _require_str(arguments, "target_path")
    if "content" not in arguments:
        raise ToolError(
            "INVALID_ARGUMENT",
            "content is required. Pass an empty string (\"\" ) to blank a script.",
        )
    content = arguments["content"]
    if not isinstance(content, str):
        # Empty content is legal here - it blanks a script - so only the type
        # is checked, and the message says which type.
        raise ToolError(
            "INVALID_ARGUMENT",
            f"content must be a string, got {describe(content)}. "
            f"Use \"\" to blank a script.",
        )
    class_name: Optional[str] = arguments.get("className")
    create_if_missing = arguments.get("create_if_missing", False)
    if not isinstance(create_if_missing, bool):
        raise ToolError("INVALID_ARGUMENT", f"create_if_missing must be a boolean, got {describe(create_if_missing)}.")
    studio_id: Optional[str] = arguments.get("studio_id")

    # The shared client is not closed here: the server owns it for its whole
    # lifetime. The `try`/`finally: pass` this note sat in was a no-op block.
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    status = await _write(
        studio,
        target_path,
        content,
        className=class_name,
        create_if_missing=create_if_missing,
    )

    return {"content": [{"type": "text", "text": status}], "isError": False, "is_error": False}


async def _call_extended_update(
    client: MCPClient,
    arguments: Dict[str, Any],
) -> Dict[str, Any]:
    target_path: str = _require_str(arguments, "target_path")
    edits_raw = arguments.get("edits")
    if not isinstance(edits_raw, list) or not edits_raw:
        raise ToolError(
            "INVALID_ARGUMENT",
            f"edits must be a non-empty list, got {describe(edits_raw)}. "
            f"Send [{{\"old_string\": ..., \"new_string\": ...}}].",
        )
    skip_missing = arguments.get("skip_missing", True)
    if not isinstance(skip_missing, bool):
        raise ToolError("INVALID_ARGUMENT", f"skip_missing must be a boolean, got {describe(skip_missing)}.")
    skip_no_ops = arguments.get("skip_no_ops", True)
    if not isinstance(skip_no_ops, bool):
        raise ToolError("INVALID_ARGUMENT", f"skip_no_ops must be a boolean, got {describe(skip_no_ops)}.")
    strict = arguments.get("strict", False)
    if not isinstance(strict, bool):
        raise ToolError("INVALID_ARGUMENT", f"strict must be a boolean, got {describe(strict)}.")
    studio_id: Optional[str] = arguments.get("studio_id")

    # Was annotated `Sequence`, which has no `append`. The annotation was wrong,
    # not the code: this genuinely is a growing list of edit dicts. Found by
    # type checking, and a good example of why - the mismatch was invisible to
    # every runtime path here.
    edits: List[Dict[str, Any]] = []
    allowed_edit_keys = {"old_string", "new_string", "replace_all", "oldString", "newString", "replaceAll"}
    for index, e in enumerate(edits_raw):
        # Each message names the offending index and shows the received value.
        # "Each edit must be {old_string, new_string}" is unactionable from a
        # batch of ten: the caller has to re-send to find out which one it was,
        # and `""` / `42` / absent all read the same.
        if not isinstance(e, dict):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"edits[{index}] must be an object "
                f"{{old_string, new_string}}, got {describe(e)}.",
            )
        unknown = sorted(set(e) - allowed_edit_keys)
        if unknown:
            raise ToolError(
                "INVALID_ARGUMENT",
                f"edits[{index}] has unknown key(s): {', '.join(unknown)}. "
                f"Accepted: old_string, new_string, replace_all.",
                unknown=unknown,
            )
        old_string = e.get("old_string", e.get("oldString"))
        new_string = e.get("new_string", e.get("newString"))
        if not isinstance(old_string, str) or not old_string:
            raise ToolError(
                "INVALID_ARGUMENT",
                f"edits[{index}].old_string must be a non-empty string, "
                f"got {describe(old_string)}.",
            )
        if not isinstance(new_string, str):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"edits[{index}].new_string must be a string "
                f"(it may be \"\"), got {describe(new_string)}.",
            )
        replace_all = e.get("replace_all", e.get("replaceAll", False))
        if not isinstance(replace_all, bool):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"edits[{index}].replace_all must be a boolean, got {describe(replace_all)}.",
            )
        edits.append(
            {"old_string": old_string, "new_string": new_string, "replace_all": replace_all}
        )

    # As in `_call_extended_write`: the shared client belongs to the server, so
    # this must not close it.
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    result: UpdateResult = await _update(
        studio,
        target_path,
        edits,
        skip_missing=skip_missing,
        skip_no_ops=skip_no_ops,
        strict=strict,
    )

    text = str(result)
    if result.warnings:
        text += "\n" + "\n".join(f"  WARNING: {w}" for w in result.warnings)

    return {"content": [{"type": "text", "text": text}], "isError": False, "is_error": False}


# --------------------------------------------------------------------------------- #
# Additional extended tools: search_and_read, insert_asset_from_file, watch_output,
# run_tests
# --------------------------------------------------------------------------------- #

_EXTENDED_TOOLS.extend(
    [
        Tool(
            name="extended_script_search_and_read",
            description=(
                "Find scripts under a DataModel path and batch-read their "
                "sources. Sources truncate at max_chars_per_source, so pass 0 "
                "when you need them whole. A path that does not exist raises "
                "INVALID_ARGUMENT rather than returning an empty list."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "root_path": {
                        "type": "string",
                        "description": "DataModel path (e.g. game.ServerScriptService).",
                    },
                    "query": {
                        "type": "string",
                        "description": "Optional keyword filter for script names.",
                    },
                    "max_results": {
                        "type": "integer",
                        "default": 10,
                        "description": "Max number of results to return.",
                    },
                    "max_chars_per_source": {
                        "type": "integer",
                        "default": 2000,
                        "description": (
                            "Max characters of source per entry.  Longer sources "
                            "are truncated with truncated=true.  Pass 0 for full sources."
                        ),
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
                "required": ["root_path"],
            },
        ),
        Tool(
            name="extended_insert_asset_from_file",
            description=(
                "Insert a local script, model, or image file into the game tree. "
                "Path is confined to the server's file root."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Local file path, inside the server's file root.",
                    },
                    "file_type": {
                        "type": "string",
                        "enum": ["script", "model", "image"],
                        "default": "script",
                        "description": "Type of file: 'script' (luau/lua), 'model' (rbxm/rbxmx), or 'image' (png/jpg/jpeg).",
                    },
                    "asset_name": {
                        "type": "string",
                        "description": "Name to give the inserted instance (defaults to file basename).",
                    },
                    "parent_path": {
                        "type": "string",
                        "default": "game.Workspace",
                        "description": "Container path in the DataModel (e.g. game.ReplicatedStorage).",
                    },
                    "className": {
                        "type": "string",
                        "default": "Script",
                        "description": (
                            "Roblox class for script files (Script, LocalScript, ModuleScript). "
                            "Only used when file_type='script'. Default: Script."
                        ),
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
                "required": ["file_path"],
            },
        ),
        Tool(
            name="extended_watch_output",
            description=(
                "New console lines since your last call, filtered by pattern and "
                "capped by max_lines, so you get what matters instead of the whole "
                "buffer.  Use this instead of get_console_output in a loop."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Only return lines matching this regex.",
                    },
                    "max_lines": {
                        "type": "integer",
                        "default": 200,
                        "minimum": 1,
                        "maximum": 5000,
                        "description": "Cap on returned lines (1-5000), keeping the newest.",
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
        Tool(
            name="extended_run_tests",
            description=(
                "Play the place; console as {passed, console_lines, errors}. "
                "passed means no console errors and no missing tools, not that "
                "a test suite ran. Green-check only: it cannot say why a test "
                "failed. See rsx-playtest."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "test_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional list of test script paths.",
                    },
                    "wait_seconds": {
                        "type": "number",
                        "default": 2.0,
                        "description": "How long to let play-mode output accumulate.",
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
        Tool(
            name="extended_playtest_report",
            description=(
                "Play the place, verdict report (schema "
                "roblox-studio-mcp/playtest-report/v1): pass/flaky/fail/blocked/"
                "timeout, reason, attempts, signals, failures, limits. "
                "Console/protocol evidence only, not gameplay proof. Wraps run_tests."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "attempts": {
                        "type": "integer",
                        "default": 1,
                        "description": "Play runs (1-5); above 1 can report flaky.",
                    },
                    "test_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Scripts that must exist, else blocked.",
                    },
                    "targets": {
                        "type": "string",
                        "description": (
                            "Label for what is being tested, recorded in "
                            "config.targets; does not filter runs."
                        ),
                    },
                    "wait_seconds": {
                        "type": "number",
                        "default": 2.0,
                        "description": "Seconds of play-mode output per attempt.",
                    },
                    "timeout_seconds": {
                        "type": "number",
                        "description": (
                            "Wall-clock budget per attempt; past it the verdict "
                            "is timeout. Omit for none."
                        ),
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
        Tool(
            name="extended_breakpoints",
            description=(
                "Set or remove one breakpoint on a running server script. Needs "
                "a play session. Each hit prints one console line; read them "
                "with extended_watch_output.  log_expression MUST fail, or no "
                "hit is reported.  Toggles.  See the rsx-breakpoints skill."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "script_path": {
                        "type": "string",
                        "description": (
                            "Script name under ServerScriptService, e.g. 'BpTest'."
                        ),
                    },
                    "line": {
                        "type": "integer",
                        "description": "1-based source line.",
                    },
                    "log_expression": {
                        "type": "string",
                        "description": (
                            "Luau expression run on every hit; defaults to a bare "
                            "hit marker.  See the rsx-breakpoints skill."
                        ),
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
                "required": ["script_path", "line"],
            },
        ),
        Tool(
            name="extended_clear_breakpoints",
            description=(
                "Remove every breakpoint and clear the registry.  Needs a play "
                "session.  See the rsx-breakpoints skill."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
        Tool(
            name="extended_skill",
            description=(
                "Fetch a transport skill (traps, not the engine); omit "
                "skill_name for the index. rsx-* are ours; other names relay "
                "to Studio's built-in skill tool, and list_roblox_skills is "
                "the Studio roster. A skill you create must not start with "
                "rbx- (reserved), and is capped at 64 characters."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "skill_name": {
                        "type": "string",
                        "description": "Skill to fetch. Omit to list what is available.",
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
        Tool(
            name="extended_manage_instance",
            description=(
                "Studios/places: list, launch (place_path; headless=true also "
                "accepts place_id or none), launch_uri (place_id by URI), stop "
                "(IRREVERSIBLE; dry-run it first), places (cached), make_place "
                "(default 95206881). Unaddressed launch: started_but_unidentified, "
                "no relaunch. Headless: save_place, close_place (not stop). list "
                "processes/mesh unjoined."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["list", "launch", "launch_uri", "stop", "places", "make_place"],
                        # No `default`. `action` is required, so a default could
                        # never apply - and advertising one tells the caller the
                        # argument is optional, which is the "default in
                        # disguise" this project rejects. Caught by
                        # `test_contract.py::test_no_required_argument_is_shadowed_by_a_default`.
                        "description": "What to do.",
                    },
                    "studio_id": {
                        "type": "string",
                        "description": "Required for action='stop'. " + _STUDIO_ID_DESCRIPTION,
                    },
                    "dry_run": {
                        "type": "boolean",
                        # No `default`: this project's rule is that a default on
                        # a non-required argument is "the default in disguise",
                        # and the contract test pins that. The absent value
                        # behaves as false.
                        "description": (
                            "For action='stop' only: resolve and check, then "
                            "report instead of terminating. Returns the pid "
                            "that WOULD be stopped, what resolved it, and "
                            "whether an independent witness confirms it - so "
                            "the target can be inspected at zero risk. "
                            "Nothing is killed and no token is printed."
                        ),
                    },
                    "place_path": {
                        "type": "string",
                        "description": (
                            "For launch: the local place file to open. With "
                            "headless=true it may be omitted (then place_id or "
                            "no place)."
                        ),
                    },
                    "place_id": {
                        "type": "integer",
                        "description": (
                            "For launch_uri, make_place, or launch with "
                            "headless=true: Roblox place id. make_place defaults "
                            "to 95206881 (baseplate)."
                        ),
                    },
                    "headless": {
                        "type": "boolean",
                        "description": (
                            "For action='launch' only: launch Studio headless "
                            "(--headless; Early Access build). Accepts place_path, "
                            "place_id, or neither; needs a signed-in Studio user. "
                            "Finish with save_place then close_place (process exits)."
                        ),
                    },
                    "universe_id": {
                        "type": "integer",
                        "description": (
                            "For launch_uri only: universe id. Omit to derive "
                            "it from place_id; pass 0 for a template/no universe."
                        ),
                    },
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="extended_wait_for",
            description=(
                "Wait until a Luau condition is true, polling host-side, then "
                "return a verdict with the last value.  Use it when a result "
                "takes time: you cannot sleep between calls.  Return true, "
                "false or nil; anything else errors - 0 is truthy in Lua.  "
                "An unparseable condition wedges Studio-side: fix the "
                "condition, never raise the budget."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "condition": {
                        "type": "string",
                        "description": (
                            "Luau expression, e.g. "
                            "'#game:GetService(\"Players\"):GetPlayers() >= 3'.  "
                            "true, false or nil; anything else is an error."
                        ),
                    },
                    "timeout_seconds": {
                        "type": "number",
                        "default": 30.0,
                        "description": "How long to wait. Capped at 90.",
                    },
                    "datamodel_type": {
                        "type": "string",
                        "default": "Edit",
                        "description": "DataModel to evaluate in (Edit, Client, Server).",
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
                "required": ["condition"],
            },
        ),
        Tool(
            name="extended_capture",
            description=(
                "Lossless PNG of the viewport, for when the pixels are the "
                "measurement.  screen_capture is JPEG-only and smears 1px edges: "
                "use it for a look, this to measure.  This survives an "
                "invisible Studio; screen_capture returns null there.  Costs "
                "seconds and megabytes.  Motion is not here: the relayed "
                "video_capture records where the build offers it.  See the "
                "rsx-capture skill."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "save_path": {
                        "type": "string",
                        "description": (
                            "Local path to write the PNG to.  Omit to receive the "
                            "PNG as base64 in the response instead, which is "
                            "large (roughly 1 KB per 1000 px of viewport)."
                        ),
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
        Tool(
            name="extended_studio_identity",
            description=(
                "This Studio's game:GetDebugId(). Separates two Studios on one "
                "place; does NOT survive a restart and is not a unique ID; "
                "session-scoped only.  Prefers Edit; falls back to a play-session "
                "read when unavailable, and reports which datamodel answered.  "
                "See the rsx-targeting skill."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
        Tool(
            name="extended_list_studios",
            description=(
                "List connected Studios, each with its current studio_id and "
                "debug_id.  Neither is durable: both change on restart, so this "
                "tracks a place, not an instance.  See the rsx-targeting skill."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "refresh": {
                        "type": "boolean",
                        "default": True,
                        "description": (
                            "Re-query Studio and re-read each GetDebugId.  Set "
                            "false to report the registry as-is, with no round trip."
                        ),
                    },
                    "resolve": {
                        "type": "object",
                        "description": (
                            "Look one registered instance up instead of listing.  "
                            "Give debug_id for an exact match, or name/place_id "
                            "together.  Ambiguous selectors return every candidate "
                            "rather than guessing."
                        ),
                        "properties": {
                            "debug_id": {"type": "string"},
                            "name": {"type": "string"},
                            "place_id": {"type": "number"},
                        },
                    },
                },
            },
        ),
        Tool(
            name="extended_execute_luau_from_file",
            description=(
                "execute_luau with code read from a local .luau file (for long "
                "code). Confined to server file root. datamodel_type default "
                "Edit; Client/Server only while playing (get_studio_state); "
                "PlayerGui is Client-only. Read extended_skill rsx-transport "
                "before bulk/structured returns (truncation + array mangling)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Local .luau/.lua file to execute.",
                    },
                    "datamodel_type": {
                        "type": "string",
                        "default": "Edit",
                        "description": "DataModel to run in (Edit, Client, Server).",
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
                "required": ["file_path"],
            },
        ),
        Tool(
            name="extended_tree_snapshot",
            description=(
                "Read the instance tree under a path, bounded: nodes with "
                "className, child counts and a per-instance debugId, plus "
                "truncated flags. A snapshot, not a diff - use "
                "search_game_tree to find a path."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "default": "game",
                        "description": (
                            "DataModel dot-path to walk from (e.g. "
                            "game.Workspace). 'game' itself is the root. "
                            "Identifier-only, dot-separated Luau names - the "
                            "path is spliced into code, so a name with a "
                            "space cannot be addressed; use search_game_tree "
                            "to find one."
                        ),
                    },
                    "max_depth": {
                        "type": "integer",
                        "default": 3,
                        "description": (
                            "Levels below the root to include. 1 = direct "
                            "children only; 10 max."
                        ),
                    },
                    "max_nodes": {
                        "type": "integer",
                        "default": 200,
                        "description": (
                            "Total nodes returned, the root included. 1000 "
                            "max; past that the walk is cut and says so."
                        ),
                    },
                    "studio_id": {
                        "type": "string",
                        "description": _STUDIO_ID_DESCRIPTION,
                    },
                },
            },
        ),
    ]
)


async def _call_tree_snapshot(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    """Read the live instance tree, bounded. See `extended/snapshot.py`.

    A snapshot and not a diff: the comparison belongs to whoever holds the
    previous snapshot, and this server keeps no state. The report says what
    was left out, because a snapshot that silently dropped the bottom of a
    tree reads as a complete tree.
    """
    from .extended.snapshot import DEFAULT_DEPTH, DEFAULT_NODES, snapshot

    studio = _RobloxStudio(client=client, studio_id=arguments.get("studio_id"))
    raw_max_depth = arguments.get("max_depth", DEFAULT_DEPTH)
    if isinstance(raw_max_depth, bool) or not isinstance(raw_max_depth, int):
        raise ToolError("INVALID_ARGUMENT", f"max_depth must be an integer, got {describe(raw_max_depth)}.")
    raw_max_nodes = arguments.get("max_nodes", DEFAULT_NODES)
    if isinstance(raw_max_nodes, bool) or not isinstance(raw_max_nodes, int):
        raise ToolError("INVALID_ARGUMENT", f"max_nodes must be an integer, got {describe(raw_max_nodes)}.")
    report = await snapshot(
        studio,
        path=arguments.get("path") or "game",
        max_depth=raw_max_depth,
        max_nodes=raw_max_nodes,
    )
    return {
        "content": [{"type": "text", "text": json.dumps(report, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_script_search_read(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.extensions import script_search_and_read

    root_path: str = _require_str(arguments, "root_path")
    query = arguments.get("query")
    if query is not None and not isinstance(query, str):
        raise ToolError("INVALID_ARGUMENT", f"query must be a string, got {describe(query)}.")
    max_results_raw = arguments.get("max_results", 10)
    if isinstance(max_results_raw, bool) or not isinstance(max_results_raw, int):
        raise ToolError("INVALID_ARGUMENT", f"max_results must be an integer, got {describe(max_results_raw)}.")
    if max_results_raw < 1 or max_results_raw > 200:
        raise ToolError("INVALID_ARGUMENT", f"max_results must be between 1 and 200, got {max_results_raw}.")
    max_results = max_results_raw
    max_chars_raw = arguments.get("max_chars_per_source", arguments.get("maxCharsPerSource", 2000))
    if max_chars_raw is None:
        max_chars_per_source = None
    elif isinstance(max_chars_raw, bool) or not isinstance(max_chars_raw, int):
        raise ToolError("INVALID_ARGUMENT", f"max_chars_per_source must be an integer or null, got {describe(max_chars_raw)}.")
    elif max_chars_raw < 0:
        raise ToolError("INVALID_ARGUMENT", f"max_chars_per_source must be >= 0, got {max_chars_raw}.")
    else:
        max_chars_per_source = max_chars_raw
    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    results = await script_search_and_read(
        studio,
        root_path,
        query=query,
        max_results=max_results,
        max_chars_per_source=max_chars_per_source,
    )
    return {
        "content": [{"type": "text", "text": json.dumps(results, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_insert_asset(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.extensions import insert_asset_from_file

    file_path: str = _require_str(arguments, "file_path")
    file_type = arguments.get("file_type", "script")
    if not isinstance(file_type, str):
        raise ToolError("INVALID_ARGUMENT", f"file_type must be a string, got {describe(file_type)}.")
    asset_name = arguments.get("asset_name")
    if asset_name is not None and not isinstance(asset_name, str):
        raise ToolError("INVALID_ARGUMENT", f"asset_name must be a string, got {describe(asset_name)}.")
    parent_path = arguments.get("parent_path", "game.Workspace")
    if not isinstance(parent_path, str):
        raise ToolError("INVALID_ARGUMENT", f"parent_path must be a string, got {describe(parent_path)}.")
    className = arguments.get("className", "Script")
    if not isinstance(className, str):
        raise ToolError("INVALID_ARGUMENT", f"className must be a string, got {describe(className)}.")
    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    result = await insert_asset_from_file(
        studio, file_path, file_type=file_type, asset_name=asset_name,
        parent_path=parent_path, className=className,
    )
    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_watch_output(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    """New console lines since the last poll, optionally filtered.

    The filter is applied to the result of the existing watch call, never by
    re-invoking the tool. An earlier version called
    ``studio.call("extended_watch_output")`` through the underlying Studio
    client, which does not have that tool, and it failed with "Tool handler not
    found". The differential state lives here too, so routing through the raw
    client would have lost it as well.
    """
    from .extended.extensions import get_watch_state, watch_output

    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)

    pattern = arguments.get("pattern")
    rx = None
    if pattern is not None:
        if not isinstance(pattern, str):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"pattern must be a string, got {describe(pattern)}.",
            )
        if len(pattern) > 256:
            raise ToolError(
                "INVALID_ARGUMENT",
                f"pattern is too long ({len(pattern)} chars); max is 256.",
            )
        # Reject nested-quantifier constructs that commonly trigger catastrophic backtracking.
        if re.search(r"\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)\s*[+*{]", pattern):
            raise ToolError(
                "INVALID_ARGUMENT",
                "pattern is too complex (nested quantifiers are not allowed).",
            )
        try:
            rx = re.compile(pattern)
        except re.error as exc:
            raise ToolError("INVALID_ARGUMENT", f"bad pattern: {exc}") from None

    raw_cap = arguments.get("max_lines")
    if raw_cap is None:
        cap = 200
    elif isinstance(raw_cap, bool) or not isinstance(raw_cap, int):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"max_lines must be an integer, got {describe(raw_cap)}",
        )
    else:
        cap = raw_cap
    if cap < 1 or cap > 5000:
        # Says what to send instead: 0 means "no lines" and is refused on
        # purpose, because the falsy-default bug it used to trigger returned
        # 200 lines to a caller who asked for none.  The upper bound keeps a
        # single poll from materialising an unbounded in-memory copy.
        raise ToolError(
            "INVALID_ARGUMENT",
            f"max_lines must be between 1 and 5000, got {describe(raw_cap)}. "
            f"Omit it for the default of 200.",
        )

    # Key by the resolved Studio, never by the call shape. An omitted pin must
    # share the explicit pin's cursor: keying it "default" gives one Studio two
    # cursors (the second poll re-reports everything), and when that Studio
    # closes, the "default" cursor migrates to whatever attaches next and
    # silently skips its earlier lines. Ids are re-minted per restart, so a new
    # id correctly starts a fresh cursor on a new console.
    if studio_id is not None and not isinstance(studio_id, str):
        raise ToolError("INVALID_ARGUMENT", f"studio_id must be a string, got {describe(studio_id)}.")
    if isinstance(studio_id, str):
        studio_id = studio_id.strip() or None
    resolved = studio_id or await studio.resolve_studio_id()
    studio.set_studio_id(resolved)
    result = await watch_output(studio, watch_state=get_watch_state(resolved))

    # `watch_output` returns `new_lines` as a real list, already split by the
    # watch, so there is nothing to split here.
    raw_lines = result.get("new_lines")
    if isinstance(raw_lines, list):
        lines = [str(ln) for ln in raw_lines if str(ln).strip()]
    else:
        lines = [ln for ln in str(result.get("text", "")).split("\\n") if ln.strip()]

    matched = lines
    if rx is not None:
        matched = [ln for ln in lines if rx.search(ln)]
    shown = matched[-cap:]

    return {
        "content": [{"type": "text", "text": json.dumps({
            "text": "\n".join(shown),
            "lines": shown,
            "returned": len(shown),
            "matched": len(matched),
            "total_seen": len(lines),
            "truncated": len(shown) < len(matched),
        }, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_run_tests(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.extensions import run_tests

    test_paths = arguments.get("test_paths")
    if test_paths is not None:
        if not isinstance(test_paths, list) or not all(isinstance(p, str) and p for p in test_paths):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"test_paths must be a list of non-empty strings, got {describe(test_paths)}.",
            )
    raw_wait = arguments.get("wait_seconds", 2.0)
    if isinstance(raw_wait, bool):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"wait_seconds must be a number, got {describe(raw_wait)}.",
        )
    try:
        wait_seconds = float(raw_wait)
    except (TypeError, ValueError):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"wait_seconds must be a number, got {describe(raw_wait)}.",
        ) from None
    if not math.isfinite(wait_seconds) or wait_seconds < 0 or wait_seconds > 120:
        raise ToolError(
            "INVALID_ARGUMENT",
            f"wait_seconds must be between 0 and 120, got {describe(raw_wait)}.",
        )
    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    result = await run_tests(studio, test_paths=test_paths, wait_seconds=wait_seconds)
    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_playtest_report(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    """A machine-readable verdict report over the existing play-test run."""
    from .extended.extensions import playtest_report

    test_paths = arguments.get("test_paths")
    if test_paths is not None:
        if not isinstance(test_paths, list) or not all(isinstance(p, str) and p for p in test_paths):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"test_paths must be a list of non-empty strings, got {describe(test_paths)}.",
            )
    targets = arguments.get("targets")
    if targets is not None and not isinstance(targets, str):
        raise ToolError("INVALID_ARGUMENT", f"targets must be a string, got {describe(targets)}.")
    raw_attempts = arguments.get("attempts", 1)
    if isinstance(raw_attempts, bool) or not isinstance(raw_attempts, int):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"attempts must be an integer, got {describe(raw_attempts)}.",
        )
    attempts = raw_attempts
    if attempts < 1:
        raise ToolError(
            "INVALID_ARGUMENT",
            f"attempts must be >= 1, got {describe(raw_attempts)}.",
        )
    raw_wait = arguments.get("wait_seconds", 2.0)
    if isinstance(raw_wait, bool):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"wait_seconds must be a number, got {describe(raw_wait)}.",
        )
    try:
        wait_seconds = float(raw_wait)
    except (TypeError, ValueError):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"wait_seconds must be a number, got {describe(raw_wait)}.",
        ) from None
    if not math.isfinite(wait_seconds) or wait_seconds < 0 or wait_seconds > 120:
        raise ToolError(
            "INVALID_ARGUMENT",
            f"wait_seconds must be between 0 and 120, got {describe(raw_wait)}.",
        )
    raw_timeout = arguments.get("timeout_seconds")
    timeout_seconds = None
    if raw_timeout is not None:
        if isinstance(raw_timeout, bool):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"timeout_seconds must be a number > 0, got {describe(raw_timeout)}.",
            )
        try:
            timeout_seconds = float(raw_timeout)
        except (TypeError, ValueError):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"timeout_seconds must be a number > 0, got {describe(raw_timeout)}.",
            ) from None
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ToolError(
                "INVALID_ARGUMENT",
                f"timeout_seconds must be a number > 0, got {describe(raw_timeout)}.",
            )
    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    report = await playtest_report(
        studio,
        test_paths=test_paths,
        targets=targets,
        attempts=attempts,
        wait_seconds=wait_seconds,
        timeout_seconds=timeout_seconds,
    )
    return {
        "content": [{"type": "text", "text": json.dumps(report, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_execute_file(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.extensions import execute_luau_from_file

    file_path: str = _require_str(arguments, "file_path")
    datamodel_type = arguments.get("datamodel_type", "Edit")
    if not isinstance(datamodel_type, str) or not datamodel_type.strip():
        raise ToolError("INVALID_ARGUMENT", f"datamodel_type must be a non-empty string, got {describe(datamodel_type)}.")
    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    result = await execute_luau_from_file(
        studio, file_path, datamodel_type=datamodel_type,
    )
    return {"content": [{"type": "text", "text": result.text()}], "isError": False, "is_error": False}


async def _call_breakpoints(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    """Set or remove one breakpoint. Listing lives in the clear/registry path."""
    from .extended.breakpoints import remove_breakpoint, set_breakpoint

    script_path = _require_str(arguments, "script_path")
    # Parsed here, once, with the received value in the error. `int("x")` used
    # to raise a bare ValueError that classified as UNKNOWN, hiding the value
    # the caller actually sent.
    raw_line = arguments.get("line")
    if isinstance(raw_line, bool) or not isinstance(raw_line, int) or raw_line < 1:
        raise ToolError(
            "INVALID_ARGUMENT",
            f"line must be a 1-based positive integer, got {describe(raw_line)}.",
        )
    line = raw_line
    studio = _RobloxStudio(client=client, studio_id=arguments.get("studio_id"))

    # No `action` argument: the registry tells us whether this location already
    # has a breakpoint, so the caller says what they want ("here") rather than
    # restating the state.  That is the whole reason this is a branch and not a
    # required enum.
    from .extended.breakpoints import list_breakpoints

    existing = [
        b for b in await list_breakpoints(studio)
        if b.get("script_path") == script_path and b.get("line") == line
    ]
    if existing:
        await remove_breakpoint(studio, script_path, line)
        result: Dict[str, Any] = {
            "removed": {"script_path": script_path, "line": line},
        }
    else:
        log_expression = arguments.get("log_expression")
        if log_expression is not None and not isinstance(log_expression, str):
            raise ToolError(
                "INVALID_ARGUMENT",
                f"log_expression must be a string, got {describe(log_expression)}.",
            )
        result = await set_breakpoint(
            studio, script_path, line,
            log_expression=log_expression,
        )
        result: Dict[str, Any] = {"added": result}

    result["hit_prefix"] = "Breakpoint "
    result["how_to_read_hits"] = (
        "extended_watch_output with pattern='^Breakpoint '; each hit is one line."
    )
    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_clear_breakpoints(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.breakpoints import clear_breakpoints

    studio = _RobloxStudio(client=client, studio_id=arguments.get("studio_id"))
    await clear_breakpoints(studio)
    return {
        "content": [{"type": "text", "text": json.dumps({"cleared": True}, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_wait_for(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.waiting import wait_for

    condition = _require_str(arguments, "condition")
    raw_timeout = arguments.get("timeout_seconds")
    if raw_timeout is None:
        timeout = 30.0
    elif (
        isinstance(raw_timeout, bool)
        or not isinstance(raw_timeout, (int, float))
        or not math.isfinite(float(raw_timeout))
        or not raw_timeout > 0
    ):
        raise ToolError(
            "INVALID_ARGUMENT",
            "timeout_seconds must be a number above 0, got %s."
            % describe(raw_timeout),
        )
    else:
        timeout = float(raw_timeout)
    raw_datamodel = arguments.get("datamodel_type")
    if raw_datamodel is None:
        datamodel = "Edit"
    elif not isinstance(raw_datamodel, str) or not raw_datamodel.strip():
        raise ToolError(
            "INVALID_ARGUMENT",
            "datamodel_type must be a non-empty string, got %s." % describe(raw_datamodel),
        )
    else:
        datamodel = raw_datamodel
    studio = _RobloxStudio(
        client=client, studio_id=arguments.get("studio_id")
    )
    verdict = await wait_for(studio, condition, timeout, datamodel_type=datamodel)
    return {
        "content": [{"type": "text", "text": json.dumps(verdict, indent=2)}],
        "isError": False, "is_error": False,
    }


def _manage_instance_actions() -> List[str]:
    """The ``action`` values ``extended_manage_instance`` advertises.

    Read from the schema so the "Accepted:" list in the unknown-action error
    cannot drift from what ``tools/list`` told the caller it may send. The
    contract test checks the advertised set; this keeps the
    *error message* honest about the same thing.
    """
    for tool in _EXTENDED_TOOLS:
        if tool.name == "extended_manage_instance":
            return list(
                (tool.input_schema.get("properties") or {})["action"]["enum"]
            )
    return []  # pragma: no cover - the tool is declared above


async def _call_manage_instance(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended import instance as inst

    action = _require_str(arguments, "action")
    # A safety flag that is accepted and then ignored is the worse half of the
    # silently-dropped-parameter class: the caller passed it *to be safe*, and
    # the call reports success after doing the thing it was meant to prevent.
    # Measured 2026-10-21 - dry_run: true with action=launch launched a real
    # Studio and answered launched: true. Refused here rather than echoed back,
    # so the caller learns before the side effect exists.
    if "dry_run" in arguments and action != "stop":
        raise ToolError(
            "INVALID_ARGUMENT",
            "dry_run applies only to action='stop'; for action=%r it would be "
            "ignored, and a safety flag that is ignored is worse than an absent "
            "one. There is no dry run for %r - inspect first with action='list' "
            "or action='places'." % (action, action),
            tool="extended_manage_instance",
        )
    if "headless" in arguments and action != "launch":
        raise ToolError(
            "INVALID_ARGUMENT",
            "headless applies only to action='launch'; for action=%r it would be "
            "ignored." % action,
            tool="extended_manage_instance",
        )
    if action == "launch" and "headless" in arguments and not isinstance(
        arguments.get("headless"), bool
    ):
        raise ToolError(
            "INVALID_ARGUMENT",
            "headless must be a boolean, got %s." % describe(arguments.get("headless")),
            tool="extended_manage_instance",
        )
    if action == "launch" and "universe_id" in arguments:
        raise ToolError(
            "INVALID_ARGUMENT",
            "universe_id applies only to action='launch_uri'; headless place "
            "launches take place_id only.",
            tool="extended_manage_instance",
        )
    if action != "launch" and "place_path" in arguments:
        raise ToolError(
            "INVALID_ARGUMENT",
            "place_path applies only to action='launch'; for action=%r it would be ignored." % action,
            tool="extended_manage_instance",
        )
    if action not in {"launch", "launch_uri", "make_place"} and "place_id" in arguments:
        raise ToolError(
            "INVALID_ARGUMENT",
            "place_id applies only to action='launch' (headless), action='launch_uri', or action='make_place'; for action=%r it would be ignored." % action,
            tool="extended_manage_instance",
        )
    if action != "launch_uri" and "universe_id" in arguments:
        raise ToolError(
            "INVALID_ARGUMENT",
            "universe_id applies only to action='launch_uri'; for action=%r it would be ignored." % action,
            tool="extended_manage_instance",
        )

    studio_id: Optional[str] = arguments.get("studio_id")
    if studio_id is not None and (not isinstance(studio_id, str) or not studio_id.strip()):
        raise ToolError(
            "INVALID_ARGUMENT",
            "studio_id must be a non-empty string, got %s." % describe(studio_id),
            tool="extended_manage_instance",
        )
    # Needed by action=list, which reads the mesh so its rows carry the
    # studio_id that every other tool takes. Unpinned on purpose: this action is
    # a survey, not a targeted call, and pinning it would hide the other
    # Studios it exists to show you.
    studio = _RobloxStudio(client=client, studio_id=None)

    if action == "list":
        processes: List[Dict[str, Any]] = await asyncio.to_thread(
            inst.list_studio_processes
        )
        # The mesh rows come back alongside the process rows rather than joined
        # onto them, because the join is exactly what cannot be trusted here: two
        # Studios on one place both report the name "Place1", so pairing by name
        # is a guess, and this tool has a documented history of reporting a
        # confidently wrong Studio. Handing back both sides lets the caller use
        # the pair when it is unambiguous (the normal case) and see that it is
        # not when it is not - instead of receiving a fabricated match.
        #
        # This is the gap that made `list` useless as a first call: it returned
        # PIDs and no studio_id, so an agent had to follow it with
        # extended_list_studios and correlate the rows itself, guessing at the
        # same pairing.
        try:
            mesh_rows = [
                {
                    "studio_id": str(
                        row.get("id")
                        or row.get("studio_id")
                        or row.get("studioId")
                        or ""
                    ),
                    "name": row.get("name"),
                    "headless": bool(row.get("headless")),
                    "mode": row.get("mode"),
                    "state": row.get("state"),
                }
                for row in await studio.list_studios()
            ]
        except Exception as exc:  # noqa: BLE001 - mesh is advisory here
            mesh_rows = []
            mesh_error: Optional[str] = str(exc)
        else:
            mesh_error = None
        result: Dict[str, Any] = {
            "action": action,
            "processes": processes,
            "mesh": mesh_rows,
        }
        if mesh_error is not None:
            result["mesh_error"] = mesh_error
        result["note"] = (
            "One place can be many processes: a -task StartServer Studio spawns "
            "a -task StartClient Studio per player. `processes` are OS processes; "
            "`mesh` rows are what the proxy reports, each carrying the "
            "studio_id every other tool wants. They are NOT joined: pair a "
            "process's place_file with a mesh name yourself, and treat the pair "
            "as unproven when two Studios share one place name."
        )
    elif action == "places":
        result = {
            "action": action,
            "default_place_id": inst.DEFAULT_PLACE_ID,
            "cached": await asyncio.to_thread(inst.list_cached_places),
        }
    elif action == "make_place":
        requested = _optional_int(arguments, "place_id", minimum=1)
        try:
            info = await asyncio.to_thread(inst.make_throwaway_place_info, requested)
        except inst.PlaceDownloadError as exc:
            raise ToolError(
                exc.code, exc.message, tool="extended_manage_instance"
            ) from None
        result = {
            "action": action,
            **info,
            "next": "pass place_path to action=launch, or use action=launch_uri with the same place_id",
        }
    elif action == "launch":
        headless = bool(arguments.get("headless", False))
        place = arguments.get("place_path")
        requested_place = _optional_int(arguments, "place_id", minimum=1)
        if not headless:
            if requested_place is not None:
                raise ToolError(
                    "INVALID_ARGUMENT",
                    "place_id applies to action='launch' only with headless=true; "
                    "use action='launch_uri' for a desktop place-id launch.",
                    tool="extended_manage_instance",
                )
            if not place:
                raise ToolError(
                    "INVALID_ARGUMENT",
                    "place_path is required for action='launch'. Run action='places' "
                    "or action='make_place' to choose one.",
                )
            result = {"action": action, **await inst.launch_instance(place)}
        else:
            if place and requested_place is not None:
                raise ToolError(
                    "INVALID_ARGUMENT",
                    "pass at most one of place_path or place_id for a headless "
                    "launch; neither starts a no-place headless Studio.",
                    tool="extended_manage_instance",
                )
            if place is not None and (not isinstance(place, str) or not place):
                raise ToolError(
                    "INVALID_ARGUMENT",
                    "place_path must be a non-empty string when given, got %s."
                    % describe(place),
                    tool="extended_manage_instance",
                )
            result = {
                "action": action,
                **await inst.launch_instance(
                    place, place_id=requested_place, headless=True
                ),
            }
    elif action == "launch_uri":
        place_id = _optional_int(arguments, "place_id", minimum=1)
        if place_id is None:
            raise ToolError(
                "INVALID_ARGUMENT",
                "place_id is required for action='launch_uri' (95206881 is the "
                "baseplate template).",
            )
        universe_id = _optional_int(arguments, "universe_id", minimum=0)
        uri = await inst.launch_via_uri(place_id, universe_id)
        result = {
            "action": action,
            "place_id": place_id,
            "uri": uri,
            "dispatched": True,
            "attached": False,
            "note": (
                "The URI was handed to the protocol handler. Studio starts "
                "asynchronously and is not attached yet; call action='list' or "
                "extended_list_studios for the new studio_id."
            ),
        }
    elif action == "stop":
        if not studio_id:
            raise ToolError(
                "INVALID_ARGUMENT",
                "studio_id is required for action='stop'. Call action='list' "
                "with this tool - its mesh rows carry one.",
            )
        # THE AUTHORISATION POINT. Named rather than passed as a bare `True`
        # because the flag is a grant, not a tuning knob: it lets the resolver
        # fall back to printing a random RBXPID join token into the console of
        # the Studio named by studio_id, then read Studio's logs to see which
        # process echoed it. One line, in this caller's own Studio, but a
        # visible side effect on the user's session that they did not ask for.
        # `stop` grants it because the alternative is the refusal just below
        # (`needs_console_write: True`) stranding a destructive request - this
        # path would rather print one line than guess a PID and kill it.
        # A dry run withdraws the grant: it is inspecting, and an inspection
        # that leaves a mark on the user's console is not an inspection.
        raw_dry_run = arguments.get("dry_run", False)
        if not isinstance(raw_dry_run, bool):
            raise ToolError(
                "INVALID_ARGUMENT",
                "dry_run must be a boolean, got %s." % describe(raw_dry_run),
                tool="extended_manage_instance",
            )
        dry_run = raw_dry_run
        found = await inst.resolve_pid_for_studio(
            studio, studio_id, allow_console_write=not dry_run
        )
        if not found.get("resolved"):
            result = {"action": action, **found}
            if dry_run:
                result["dry_run"] = True
                result["stopped"] = False
        else:
            # Revalidated between resolve and kill: the resolve answer
            # describes a moment that has passed, and killing on stale evidence
            # hits the wrong process once the pid is reused. A refusal reports
            # instead of terminating; nothing here changes the tool's inputs.
            rechecked = await inst.revalidate_pid_for_stop(found["pid"], found)
            if dry_run:
                # Discovery is the whole purpose here, so every outcome is
                # reported rather than acted on - including the ones that would
                # refuse a real stop. A dry run must never raise for finding a
                # problem it was called to find.
                result = {
                    "action": action,
                    "studio_id": studio_id,
                    "resolved_by": found.get("how"),
                    "pid": found["pid"],
                    "dry_run": True,
                    "stopped": False,
                    "would_stop": bool(rechecked.get("ok")),
                }
                if rechecked.get("ok"):
                    result["witnessed_by"] = rechecked.get("witnessed_by")
                else:
                    result["would_refuse"] = rechecked.get("code") == WITNESS_MISMATCH
                    result["error"] = rechecked.get("error")
            elif not rechecked.get("ok"):
                # A witness refusal is an error, not a soft result (audit A5).
                # The revalidation already refuses without killing; this
                # distinguishes the case where the refusal is *because the
                # kill target could not be corroborated* from the ordinary
                # "that pid has gone", which stays a result so callers that
                # already branch on it keep working.
                if rechecked.get("code") == WITNESS_MISMATCH:
                    # A missing message is impossible - the code is only set
                    # alongside one - but the type says it could be, so name
                    # the invariant rather than let pyright's `None` through.
                    detail = rechecked.get("error") or (
                        "the kill target could not be corroborated by any "
                        "independent witness"
                    )
                    raise ToolError("WITNESS_MISMATCH", detail,
                                    tool="extended_manage_instance",
                                    studio_id=studio_id,
                                    pid=found["pid"])
                result = {
                    "action": action,
                    "studio_id": studio_id,
                    "resolved_by": found.get("how"),
                    "stopped": False,
                    "error": rechecked.get("error"),
                }
            else:
                result = {
                    "action": action,
                    "studio_id": studio_id,
                    "resolved_by": found.get("how"),
                    **await asyncio.to_thread(inst.terminate_process, found["pid"]),
                }
    else:
        # The accepted set goes in the message because this is the one error an
        # agent is guaranteed to hit at least once, and without it the caller
        # has to spend a whole extra turn reading the schema. It is read from
        # that schema rather than written out here, so the two cannot drift -
        # the same drift `test_contract.py` exists to catch.
        accepted = sorted(_manage_instance_actions())
        raise ToolError(
            "INVALID_ARGUMENT",
            "unknown action %s. Accepted: %s." % (describe(action), ", ".join(accepted)),
            tool="extended_manage_instance",
            received=action,
            accepted=accepted,
        )

    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_skill(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.skills import SkillError, call_skill

    name = arguments.get("skill_name")
    if name is not None and not isinstance(name, str):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"skill_name must be a string when given, got {describe(name)}. "
            f"Omit it for the index of available skills.",
        )
    studio_id = arguments.get("studio_id")
    if studio_id is not None and not isinstance(studio_id, str):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"studio_id must be a string when given, got {describe(studio_id)}. "
            f"Omit it when exactly one Studio is attached.",
        )
    if name is None:
        # The index is local-only. A studio_id alongside it answers nothing,
        # so it is ignored rather than refused - a caller that always passes
        # one stays working.
        text, _meta = call_skill(None)
        return {"content": [{"type": "text", "text": text}], "isError": False, "is_error": False}
    try:
        text, _meta = call_skill(name)
    except SkillError as exc:
        # Only this package's rsx-* set is local. Anything else may be
        # Studio's: its own rbx-* skills, or one created in Studio - whose
        # dialog refuses the rbx- prefix outright, so keying the relay on
        # that prefix made every skill a user could create unreachable.
        if name.startswith("rsx-"):
            msg = str(exc)
            if msg.startswith("no skill named "):
                raise ToolError(
                    "NOT_FOUND",
                    msg,
                    tool="extended_skill",
                    skill_name=name,
                ) from exc
            raise ToolError("INVALID_ARGUMENT", msg, tool="extended_skill", skill_name=name) from exc
        text = await _relay_builtin_skill(client, name, studio_id)
    return {"content": [{"type": "text", "text": text}], "isError": False, "is_error": False}


#: The built-in skill tool's exported spelling, newest first. The tracker's
#: ``ToolNames`` still says ``skill`` in 0.747 and 0.748 alike; the proxy exports
#: ``get_roblox_skill`` when ``FFlagAssistantMcpRobloxSkillToolNames`` is on (true
#: here, measured 2026-11-24) and ``skill`` otherwise, so both are in the wild: a
#: caller that assumes either spelling gets "unknown tool" for every rbx-* name
#: on the other build. Resolved per call from the proxy's own catalog rather than
#: cached, because two clients can reach one proxy from different builds and
#: this path already crosses the wire.
BUILTIN_SKILL_TOOLS = ("get_roblox_skill", "skill")


async def _builtin_skill_tool(client: MCPClient) -> str:
    """Which spelling of the built-in skill tool this proxy advertises.

    A client that cannot enumerate - a test double, a transport answering
    nothing - gets the newest name: the call then fails with the proxy's own
    error, which names the tool, rather than with a guess made here. Neither
    spelling advertised is the same case, and it is not a defect this function
    can fix.
    """
    lister = getattr(client, "list_tools", None)
    if lister is None:
        return BUILTIN_SKILL_TOOLS[0]
    try:
        advertised = {tool.name for tool in await lister()}
    except Exception:  # a catalog we cannot read must not mask the call itself
        return BUILTIN_SKILL_TOOLS[0]
    for candidate in BUILTIN_SKILL_TOOLS:
        if candidate in advertised:
            return candidate
    return BUILTIN_SKILL_TOOLS[0]


async def _relay_builtin_skill(
    client: MCPClient, name: str, studio_id: Optional[str]
) -> str:
    """Fetch an rbx- skill through Studio's built-in skill tool.

    Local skills are this package's transport traps; engine knowledge lives
    behind the relayed tool, so a name outside the rsx- set is passed through
    rather than answered. The provenance is said outright in the returned text - naming
    the tool that answered, new spelling or old - because a built-in answer
    read as ours would inherit trust it was never measured for. Studio
    resolution follows the same exactly-one rule as every other
    Studio-touching tool: zero or several attached Studios raise the same way
    they do elsewhere, and an explicit studio_id pins one.
    """
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    tool = await _builtin_skill_tool(client)
    result = await studio.call(tool, {"skill_name": name})
    return (
        "_Fetched live from Studio's built-in `%s` tool (the rbx-* "
        "family) - not from this package._\n\n---\n\n" % tool + result.text() + "\n"
    )


async def _call_capture(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.capture import capture_png

    raw_save_path = arguments.get("save_path")
    if raw_save_path is not None and not isinstance(raw_save_path, str):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"save_path must be a string, got {describe(raw_save_path)}.",
        )
    save_path: Optional[str] = raw_save_path
    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    resolved = await studio.resolve_studio_id()
    studio.set_studio_id(resolved)
    result = await capture_png(studio, save_path=save_path)
    # Echo the target so a caller never re-derives which Studio answered.
    result["studio_id"] = resolved
    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_studio_identity(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.registry import read_in_band_identity

    studio_id: Optional[str] = arguments.get("studio_id")
    if studio_id is not None and (not isinstance(studio_id, str) or not studio_id.strip()):
        raise ToolError("INVALID_ARGUMENT", f"studio_id must be a non-empty string, got {describe(studio_id)}.")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    if not studio_id:
        # Resolve once and pin it. `resolve_studio_id` never caches, so without
        # this the object carries no id and the echo says null - measured
        # 2026-11-24 with exactly one Studio attached, a good identity beside
        # `"studio_id": null`. Pin *before* the read so the id names the Studio
        # the read actually answered for; a second resolution afterwards could
        # name a different one if the first had closed.
        studio.set_studio_id(await studio.resolve_studio_id())
    identity, datamodel = await read_in_band_identity(studio, with_datamodel=True)
    result: Dict[str, Any] = {
        "identity": identity,
        "studio_id": studio_id or studio.studio_id,
        "datamodel": datamodel,
        "note": (
            "GetDebugId identifies the DataModel root, not the process. Prefer "
            "Edit when you need a session-stable discriminator; a play session "
            "reports a different value for the same Studio. It does not survive "
            "a Studio restart: measured 0_186696 before, 0_186502 after, same "
            "place and machine."
        ),
    }
    if datamodel != "Edit" and identity is not None:
        result["warning"] = (
            "Identity was read from %s because Edit was unavailable. This value "
            "identifies the running session but is not the same debug_id Edit "
            "reports; do not compare it across an Edit/play boundary."
            % datamodel
        )
    if identity is None:
        result["warning"] = (
            "No tagged identity line in any reachable datamodel. The proxy may "
            "have truncated output, or the code may not have run."
        )
    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_list_studios(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from .extended.registry import list_instances, resolve

    raw_refresh = arguments.get("refresh", True)
    if not isinstance(raw_refresh, bool):
        raise ToolError("INVALID_ARGUMENT", f"refresh must be a boolean, got {describe(raw_refresh)}.")
    refresh = raw_refresh
    selector = arguments.get("resolve")
    if selector is not None and not isinstance(selector, dict):
        raise ToolError("INVALID_ARGUMENT", f"resolve must be an object, got {describe(selector)}.")
    if isinstance(selector, dict):
        unknown = sorted(set(selector) - {"debug_id", "name", "place_id"})
        if unknown:
            raise ToolError(
                "INVALID_ARGUMENT",
                f"resolve has unknown key(s): {', '.join(unknown)}. Accepted: debug_id, name, place_id.",
                unknown=unknown,
            )
        result: Any = resolve(
            debug_id=selector.get("debug_id"),
            name=selector.get("name"),
            place_id=selector.get("place_id"),
        )
    elif refresh:
        # The server's own client, wrapped - not a fresh `connect()`. Measured
        # live 2026-10-08: a `RobloxStudio.connect()` adds a `StudioMCP.exe`
        # proxy that survives the client closing, and 8 were alive for one
        # attached Studio. So one `extended_list_studios` call cost one more of
        # those, for a connection that was already open and already paid for.
        #
        # `list_instances` takes the wrapper as its first parameter and only
        # closes a client it opened itself, so nothing about the result changes:
        # same rows, one proxy.
        studio = _RobloxStudio(client=client)
        result = await list_instances(studio, refresh=True)
    else:
        from .extended.registry import load_all, registry_path

        data = load_all()
        result = {
            "version": data.get("version"),
            "registry_path": registry_path(),
            "count": len(data.get("instances", {})),
            "instances": list(data.get("instances", {}).values()),
            "note": "refresh=false, so values are as last recorded",
        }
    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _call_script_grep(
    client: MCPClient, arguments: Dict[str, Any]
) -> Dict[str, Any]:
    query = _require_str(arguments, "query")
    root_path = arguments.get("root_path")
    raw_context = arguments.get("context_lines", 3)
    if isinstance(raw_context, bool) or not isinstance(raw_context, int):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"context_lines must be an integer between 0 and 10, got {describe(raw_context)}.",
        )
    context_lines = raw_context
    raw_regex = arguments.get("regex", False)
    if not isinstance(raw_regex, bool):
        raise ToolError("INVALID_ARGUMENT", f"regex must be a boolean, got {describe(raw_regex)}.")
    regex = raw_regex
    instance_type = arguments.get("instance_type")
    if instance_type is not None and (not isinstance(instance_type, str) or not instance_type.strip()):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"instance_type must be a non-empty string, got {describe(instance_type)}.",
        )
    raw_max_results = arguments.get("max_results", 30)
    if isinstance(raw_max_results, bool) or not isinstance(raw_max_results, int):
        raise ToolError(
            "INVALID_ARGUMENT",
            f"max_results must be an integer between 1 and 50, got {describe(raw_max_results)}.",
        )
    max_results = raw_max_results
    studio_id: Optional[str] = arguments.get("studio_id")
    studio = _RobloxStudio(client=client, studio_id=studio_id)
    hits = await _grep(
        studio,
        query,
        root_path=root_path,
        context_lines=context_lines,
        regex=regex,
        instance_type=instance_type,
        max_results=max_results,
    )
    return {
        "content": [{"type": "text", "text": json.dumps(hits, indent=2)}],
        "isError": False, "is_error": False,
    }


async def _guard_screen_capture(
    client: MCPClient,
    arguments: Dict[str, Any],
    notes: Optional[List[str]] = None,
) -> None:
    """Refuse `screen_capture` when the target is ambiguous. Request P0.1.

    Measured 2026-10-01, three Studios attached: the schema **requires**
    ``studio_id`` and refuses the call without it, so this guard is
    defence-in-depth rather than the primary defence. Over MCP, schema
    validation runs before dispatch and an omitted id never arrives here.

    It still earns its place on the paths that do no validation: a direct
    ``client.call_tool``, and this repo's own ``client.py`` validates no
    schema at all. Whether an older Studio build made the id optional is
    unmeasured.

    Historical reason the guard exists: a measured failure where probes ran
    against one place and every capture came back as an empty baseplate. That
    is no longer explained by the optional-id mechanism this guard was built
    for, so it is recorded as unexplained rather than as a live hazard.

    With exactly one Studio attached, pass through. With more, raise and name
    them. Never pick one. Non-fatal notes append to the per-request ``notes``
    list supplied by dispatch (None for direct callers).
    """
    if not isinstance(arguments, dict):
        return
    if arguments.get("studio_id"):
        return
    studio = _RobloxStudio(client=client, studio_id=None)
    try:
        studios = await studio.list_studios()
    except Exception as exc:  # noqa: BLE001 - do not block on our own failure
        # If the mesh cannot be read, refusing would block a call that may well
        # have been unambiguous. Pass through and say why, rather than turning
        # a transport hiccup into a refusal that reads as a policy decision.
        if notes is None:
            notes = []
        notes.append(
            "Could not read the Studio list to check the capture target (%s); "
            "passing through, so the capture may be of the wrong Studio." % exc
        )
        return
    if len(studios) <= 1:
        return
    candidates = [
        {"studio_id": str(s.get("id") or s.get("studio_id") or ""), "name": s.get("name")}
        for s in studios
    ]
    raise ToolError(
        "AMBIGUOUS_STUDIO",
        "screen_capture needs a studio_id, and with %d Studios attached an "
        "omitted one has no single right answer - pass studio_id, or use "
        "extended_capture which reports the Studio it captured."
        % len(studios),
        candidates=candidates,
    )


#: Guards on RELAYED tools: they run before pass-through and may refuse. This is
#: not a rewrite of the tool - the call is forwarded untouched when it passes -
#: but the proxy does hold the arguments, so the "we cannot add parameters to a
#: relayed tool" limit was never a reason to accept a wrong target.
#:
#: Typed as ``Callable[..., Awaitable[None]]`` and NOT ``Dict[str, Any]``, on
#: purpose. ``Any`` erases the coroutine type, so a missing ``await`` at the call
#: site type-checks cleanly - which is exactly how the first version shipped the
#: guard without awaiting it, leaving it dead code that the unit tests passed.
_RELAY_GUARDS: Dict[str, Callable[..., Awaitable[None]]] = {
    "screen_capture": _guard_screen_capture,
}


_EXTENDED_HANDLERS = {
    "extended_write_script": _call_extended_write,
    "extended_update_script": _call_extended_update,
    "extended_script_grep": _call_script_grep,
    "extended_script_search_and_read": _call_script_search_read,
    "extended_insert_asset_from_file": _call_insert_asset,
    "extended_watch_output": _call_watch_output,
    "extended_run_tests": _call_run_tests,
    "extended_playtest_report": _call_playtest_report,
    "extended_execute_luau_from_file": _call_execute_file,
    "extended_list_studios": _call_list_studios,
    "extended_studio_identity": _call_studio_identity,
    "extended_capture": _call_capture,
    "extended_manage_instance": _call_manage_instance,
    "extended_wait_for": _call_wait_for,
    "extended_skill": _call_skill,
    "extended_tree_snapshot": _call_tree_snapshot,
    "extended_breakpoints": _call_breakpoints,
    "extended_clear_breakpoints": _call_clear_breakpoints,
}


#: Tools that only observe. Everything else is left unmarked, which a client reads
#: as mutating, so adding a new tool is safe by default rather than a way to
#: accidentally grant parallel execution.
#:
#: Listed in one place rather than as a flag on each definition because the test
#: that checks it needs to compare this set against the handler set, and a
#: per-tool flag lets those two drift apart silently.
#:
#: Two deliberate omissions:
#:
#: * ``extended_wait_for`` runs a caller-supplied Luau probe, so it can execute
#:   anything the probe executes. It reads in practice and is not marked, because
#:   "in practice" is not a guarantee.
#: * ``extended_manage_instance`` launches and stops Studios. Its ``list`` action
#:   does not, but a single hint cannot describe both.
_READONLY_TOOLS = frozenset({
    "extended_script_grep",
    "extended_script_search_and_read",
    "extended_watch_output",
    "extended_list_studios",
    "extended_studio_identity",
    "extended_skill",
    "extended_tree_snapshot",
})
# `extended_capture` is deliberately absent: with a caller-supplied `save_path`
# it truncates a host file, so marking it read-only would let clients run it
# concurrently with mutating calls. See `capture.py`, which confines the path.

for _tool in _EXTENDED_TOOLS:
    _tool.read_only = _tool.name in _READONLY_TOOLS

_unknown = _READONLY_TOOLS - {t.name for t in _EXTENDED_TOOLS}
if _unknown:  # pragma: no cover - guards a rename that was only half done
    raise RuntimeError(
        "read-only set names tools that do not exist: %s" % ", ".join(sorted(_unknown))
    )


# --------------------------------------------------------------------------- #
# Argument validation
# --------------------------------------------------------------------------- #

#: name -> declared property names, built once from the same objects the
#: ``tools/list`` response is built from, so the two cannot drift.
_TOOL_PROPERTIES: Dict[str, frozenset] = {
    tool.name: frozenset((tool.input_schema.get("properties") or {}))
    for tool in _EXTENDED_TOOLS
}

#: Arguments that are not in any schema, accepted for one reason: a client may
#: send them and dropping them silently is the bug this whole check exists to
#: stop. None currently - listed so adding one is a deliberate act.
_IGNORED_ARGUMENTS: Dict[str, frozenset] = {}

#: Tool arguments that were deliberately removed, and must refuse loudly rather
#: than read as a typo. `allow_outside` made confinement model-settable (audit
#: A2, 2026-10-08): it is operator policy now
#: (`ROBLOX_STUDIO_MCP_FILE_ROOT` / `ROBLOX_STUDIO_MCP_ALLOW_OUTSIDE`), so a
#: call carrying it gets the migration path, not the generic unknown-argument
#: text and not a silent default. Checked before the unknown-argument refusal
#: below, which would otherwise claim it is a spelling error.
_REMOVED_ARGUMENTS: Dict[str, str] = {
    "extended_insert_asset_from_file": "allow_outside",
    "extended_execute_luau_from_file": "allow_outside",
}


def _reject_removed_arguments(name: str, arguments: Dict[str, Any]) -> None:
    """Refuse a call carrying an argument the tool deliberately stopped taking."""
    removed = _REMOVED_ARGUMENTS.get(name)
    if removed is None or not isinstance(arguments, dict):
        return
    if removed not in arguments:
        return
    raise ToolError(
        "INVALID_ARGUMENT",
        "%s no longer accepts %s: confinement is operator policy, not a tool "
        "argument. Pass a file_path inside the server's file root, or ask the "
        "operator to set ROBLOX_STUDIO_MCP_FILE_ROOT or "
        "ROBLOX_STUDIO_MCP_ALLOW_OUTSIDE=1." % (name, removed),
        tool=name,
        removed=[removed],
    )


def _reject_unknown_arguments(name: str, arguments: Dict[str, Any]) -> None:
    """Refuse a call carrying a parameter the tool does not declare.

    **This is the single highest-value check in the server**, and it is here
    because of what it prevents rather than what it reports.

    A silently-ignored parameter produces a *plausible wrong answer* rather than
    an error, and three separate incidents in this project were exactly that:

    * ``screen_capture`` accepted ``format: "png"`` and returned JPEG. Eight
      parameter names were tried before that was noticed, because none of them
      errored.
    * ``max_lines: 0`` became 200 through a falsy-``or`` default, so a caller
      asking for no lines got 200.

    In each case the tool reported success. An unknown parameter is almost always
    a typo, a wrong-version schema, or a parameter that exists on the *other*
    implementation - and all three deserve to be loud.

    The message names the closest declared parameter, because the common cause is
    a spelling variant (``replaceAll`` vs ``replace_all``) and a bare "unknown
    key" sends the caller hunting.
    """
    _reject_removed_arguments(name, arguments)
    declared = _TOOL_PROPERTIES.get(name)
    if declared is None:
        return
    allowed = declared | _IGNORED_ARGUMENTS.get(name, frozenset())
    if not isinstance(arguments, dict):
        return
    unknown = sorted(set(arguments) - allowed)
    if not unknown:
        return

    lines = []
    for key in unknown:
        suggestion = _closest(key, declared)
        lines.append(
            "%s (did you mean %s?)" % (key, suggestion) if suggestion else key
        )
    raise ToolError(
        "INVALID_ARGUMENT",
        "%s does not accept %s. Accepted: %s"
        % (name, ", ".join(lines), ", ".join(sorted(declared)) or "(none)"),
        tool=name,
        unknown=unknown,
        accepted=sorted(declared),
    )


def _closest(key: str, declared: frozenset) -> Optional[str]:
    """The declared parameter nearest to ``key``, if one is close enough to be
    worth suggesting.

    A deliberately loose bar, and the cutoff was **measured against the real
    vocabulary** rather than guessed. At 0.6 every suggestion was sensible but
    ``line_number`` got nothing (ratio 0.53), and an abbreviation is a common
    caller error. At 0.5 the only change is that one case, and no nonsense
    appears - ``filters``, ``q``, ``xyzzy`` and ``zzzzqqqxyzzy`` still get
    nothing against every tool.

    Below the threshold it returns nothing rather than a bad suggestion, because
    a wrong suggestion is worse than none.
    """
    import difflib

    matches = difflib.get_close_matches(key, sorted(declared), n=1, cutoff=0.5)
    return matches[0] if matches else None


# --------------------------------------------------------------------------- #
# JSON-RPC relay loop (matches the existing server.py style)
# --------------------------------------------------------------------------- #

#: Where a `tools/list` row came from. The list is a merge of two surfaces with
#: one request id and no other marker, so "which implementation answers this
#: call" was a thing a caller had to infer from the description. It cannot be
#: inferred: ours say `extended_`, but the *steer* text appended to a relayed row
#: names `extended_*` tools too, and a description is the one field this proxy
#: deliberately rewrites.
#:
#: Two values, not a boolean, because the answer to "is this ours?" has a third
#: state on a row this proxy does not produce at all.
ORIGIN_RELAYED = "relayed"
ORIGIN_EXTENDED = "extended"


def _disabled_tool_names(client: MCPClient) -> set:
    """The tools this client refuses to expose or call.

    Read through ``getattr`` for the same reason ``server.py:106`` does: a
    client double in a test may not be an :class:`MCPClient`, and a proxy that
    raises on its own configuration is worse than one that ignores it. An
    omitted set means "nothing is disabled", which is also the correct answer
    for every client constructed before this was wired up. A non-set (a Mock,
    a ``__getattr__`` double serving a function) is treated the same way:
    only a real set of names can disable anything.
    """
    names = getattr(client, "disabled_tools", None)
    if not isinstance(names, (set, frozenset)):
        return set()
    return set(names)


def _send(message: Dict[str, Any]) -> None:
    try:
        sys.stdout.buffer.write(
            (json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n").encode(
                "utf-8"
            )
        )
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        return


async def _handle_message(
    client: MCPClient, message: Dict[str, Any], *, send: Any = None
) -> None:
    if send is None:
        async def _send_async(msg: Dict[str, Any]) -> None:
            _send(msg)
        send_fn = _send_async
    else:
        send_fn = send
    if not isinstance(message, dict) or "method" not in message:
        return

    method = message.get("method")
    has_id = "id" in message
    if not isinstance(method, str):
        if has_id:
            await send_fn({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32600, "message": "Invalid Request: method must be a string"}})
        return
    params = message.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        if has_id:
            await send_fn({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32602, "message": "Invalid params: expected object"}})
        return

    if method == "initialize":
        if has_id:
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "result": {
                        "protocolVersion": client.protocol_version,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": client.server_info,
                    },
                }
            )
        return

    if method in ("notifications/initialized", "notifications/cancelled"):
        return

    if method == "ping":
        if has_id:
            await send_fn({"jsonrpc": "2.0", "id": message["id"], "result": {}})
        return

    if method == "tools/list":
        if not has_id:
            return
        try:
            base = await client.request("tools/list", params)
        except JSONRPCError as exc:
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": {"code": exc.code, "message": exc.message, "data": exc.data},
                }
            )
            return
        except Exception as exc:  # noqa: BLE001 - classified below
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": _error_payload(exc),
                }
            )
            return
        if not isinstance(base, dict):
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": {"code": -32603, "message": "Invalid upstream tools/list result: expected object"},
                }
            )
            return
        # Steer callers toward the extended tools: append a note to the relayed
        # tools that have a better equivalent, so the choice happens in the one
        # place it is made. `_STEERS` is mirrored in `contract/tools.json` and the
        # suite asserts the two agree, because a drift here is a model using the
        # worse tool forever and nothing anywhere reports it.
        base_tools = base.get("tools")
        if not isinstance(base_tools, list):
            base_tools = []
        annotated = []
        for t in base_tools:
            steer = (
                _STEERS.get(str(t.get("name"))) if isinstance(t, dict) else None
            )
            if steer:
                # Appended, never replaced: the relayed description is Studio's
                # and a caller may be relying on it. A caller who wants the raw
                # tool still gets it, with the alternative named.
                t = {
                    **t,
                    "description": f"{t.get('description') or ''} {steer}".strip(),
                }
            annotated.append(t)
        # Every row says where it came from. The merged list is Studio's relayed
        # rows plus this repo's `extended_*` rows, and nothing else on the wire
        # distinguishes them: a caller comparing descriptions cannot tell a
        # Roblox one from an `extended_*` one, which matters the moment they
        # differ — and the steers above make them differ on purpose.
        base_tools = [
            {**t, "origin": ORIGIN_RELAYED} if isinstance(t, dict) else t
            for t in annotated
        ]
        extended_dicts = [
            {**t.to_dict(), "origin": ORIGIN_EXTENDED} for t in _EXTENDED_TOOLS
        ]
        # Honor client-side disabled_tools even though we proxy raw. The base
        # server does this at server.py:104-112 and this proxy did neither half,
        # so a caller who disabled a tool still saw it in the list and could
        # still call it through here.
        disabled = _disabled_tool_names(client)
        if disabled:
            base_tools = [
                t for t in base_tools
                if not (isinstance(t, dict) and t.get("name") in disabled)
            ]
            extended_dicts = [
                t for t in extended_dicts
                if not (isinstance(t, dict) and t.get("name") in disabled)
            ]
        # Preserve unknown top-level fields from the upstream tools/list result.
        result_payload = {k: v for k, v in base.items() if k != "tools"}
        result_payload["tools"] = base_tools + extended_dicts
        next_cursor = base.get("nextCursor")
        if next_cursor is not None:
            result_payload["nextCursor"] = next_cursor
        await send_fn(
            {
                "jsonrpc": "2.0",
                "id": message["id"],
                "result": result_payload,
            }
        )
        return

    if method == "tools/call":
        if not has_id:
            return
        name = (params or {}).get("name")
        if not isinstance(name, str):
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": {"code": -32602, "message": "Invalid params: tool name must be a string"},
                }
            )
            return
        arguments = (params or {}).get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": {"code": -32602, "message": "Invalid params: arguments must be an object"},
                }
            )
            return

        # Before any dispatch, extended or relayed. A disabled tool must not run
        # its handler at all, and putting the check here keeps it ahead of the
        # extended-name priority below rather than racing it.
        disabled = _disabled_tool_names(client)
        if name in disabled:
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": {
                        "code": -32602,
                        "message": f"Tool {name!r} is disabled.",
                    },
                }
            )
            return

        if name in _EXTENDED_HANDLERS:
            # Reject unknown parameters *before* dispatch (request P0.2a).
            try:
                _reject_unknown_arguments(name, arguments)
            except ToolError as exc:
                await send_fn({
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": _error_payload(exc),
                })
                return
            try:
                result = await _EXTENDED_HANDLERS[name](client, arguments)
            except Exception as exc:  # noqa: BLE001 - classified below
                await send_fn({
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": _error_payload(exc),
                })
                return
            await send_fn(
                {"jsonrpc": "2.0", "id": message["id"], "result": result}
            )
            return

        # A guard on a RELAYED call, not a rewritten one. When `screen_capture`
        # arrives without a studio_id and several Studios are attached, there is
        # no single right answer to forward it to. This project has treated that
        # as unfixable because the tool belongs to Studio, which is only true of
        # the tool's *implementation*. The request arrives here first, so the
        # proxy can see that the caller disambiguated nothing.
        #
        # Measured 2026-10-01: the schema requires studio_id, so over MCP an
        # omitted id never reaches here - validation runs first. The guard is
        # defence-in-depth for callers that validate nothing.
        #
        # So it refuses rather than guessing, which is the same rule every other
        # ambiguous path in this project follows: name the candidates and refuse,
        # rather than pick. Passing the call through is the one option that
        # cannot be defended, because it produces a plausible wrong answer.
        guard = _RELAY_GUARDS.get(str(name))
        guard_notes: List[str] = []
        if guard is not None:
            try:
                # AWAITED. This line shipped without it, and that made the whole
                # P0.1 guard dead code: the coroutine was created and dropped, so
                # `except ToolError` below could never fire, guard notes never
                # populated, and `screen_capture` captured the wrong Studio
                # exactly as before - on the Python server, which is the one
                # actually configured. The unit tests passed because they called
                # `_guard_screen_capture` directly and never went through dispatch,
                # and pyright missed it because `_RELAY_GUARDS` is typed
                # `Dict[str, Any]`, which erases the coroutine type. A test that
                # skips the call path is a test that cannot see this class of bug.
                await guard(client, arguments, guard_notes)
            except ToolError as exc:
                await send_fn({
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": _error_payload(exc),
                })
                return

        # Pass through to the underlying Studio MCP.
        try:
            result = await client.request("tools/call", params)
        except JSONRPCError as exc:
            await send_fn({
                "jsonrpc": "2.0",
                "id": message["id"],
                "error": {"code": exc.code, "message": exc.message, "data": exc.data},
            })
            return
        except Exception as exc:  # noqa: BLE001 - classified below
            await send_fn({
                "jsonrpc": "2.0",
                "id": message["id"],
                "error": _error_payload(exc),
            })
            return
        # A guard that could not run its check passes the call through, but says so
        # rather than staying silent - "we verified" and "we could not check"
        # must not look the same to a caller.
        #
        # Annotated BEFORE the single send below, deliberately. This used to send
        # the result twice: once here, unconditionally, and again after attaching
        # `proxy_note`. Two responses to one request id is not readable by a
        # JSON-RPC peer, and the note was the casualty - a client that stops at
        # the first response gets the answer with no "we could not check" beside
        # it, which is the whole reason the note exists.
        if guard_notes:
            result = dict(result or {})
            result["proxy_note"] = list(guard_notes)
        await send_fn(
            {"jsonrpc": "2.0", "id": message["id"], "result": result}
        )
        return

    if has_id:
        await send_fn(
            {
                "jsonrpc": "2.0",
                "id": message["id"],
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {method}",
                },
            }
        )


async def _relay_loop(client: MCPClient) -> None:
    loop = asyncio.get_running_loop()
    stdin = sys.stdin.buffer
    pending: dict[Any, asyncio.Task[None]] = {}
    send_lock = asyncio.Lock()

    async def _send_locked(message: Dict[str, Any]) -> None:
        async with send_lock:
            _send(message)

    async def _run_message(message: Dict[str, Any]) -> None:
        try:
            await _handle_message(client, message, send=_send_locked)
        except asyncio.CancelledError:
            return
        except Exception as exc:  # noqa: BLE001
            if "id" in message:
                await _send_locked(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": _error_payload(exc),
                    }
                )

    while True:
        raw = await loop.run_in_executor(None, stdin.readline)
        if not raw:
            break
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(message, dict):
            continue
        method = message.get("method")
        if method == "notifications/cancelled":
            params = message.get("params")
            if isinstance(params, dict):
                req_id = params.get("requestId", params.get("id"))
                task = pending.get(req_id)
                if task is not None and not task.done():
                    task.cancel()
            continue
        done_ids = [rid for rid, t in pending.items() if t.done()]
        for rid in done_ids:
            pending.pop(rid, None)
        if "id" in message and method not in ("notifications/initialized", "notifications/cancelled"):
            task = asyncio.create_task(_run_message(message))
            pending[message["id"]] = task
        else:
            await _run_message(message)

    # stdin closed: wait for in-flight request handlers to finish so their
    # responses are emitted (matches pre-concurrency behavior where EOF was
    # only observed after the current handler returned).
    if pending:
        await asyncio.gather(*pending.values(), return_exceptions=True)


async def serve(
    client: Optional[MCPClient] = None,
    disabled_tools: Optional[Iterable[str]] = None,
) -> None:
    """Run the extended stdio proxy until stdin closes.

    ``disabled_tools`` is honoured the same way the base proxy honours it
    (``server.py``): the tools are hidden from ``tools/list`` and refused on
    ``tools/call``. It only applies when this function constructs the client —
    a caller who supplies one already decided, and the client carries its own
    set (``MCPClient(..., disabled_tools=...)``). Passing both is not an error;
    the supplied client's set is the one that is used.
    """
    owns_client = client is None
    if client is None:
        client = MCPClient(
            default_command(),
            default_args(),
            shell=default_shell(),
            disabled_tools=disabled_tools,
        )
        await client.connect()

    try:
        await _relay_loop(client)
    finally:
        if owns_client:
            await client.close()


def _disabled_from_env() -> Optional[List[str]]:
    """Tool names to hide, from the server's environment.

    The list and call filters already honour ``disabled_tools`` on the client;
    this is the only production path that feeds them, so a deployment disables
    tools by setting ``ROBLOX_STUDIO_MCP_DISABLED_TOOLS`` to comma- or
    space-separated names rather than by forking the server. Absent or blank
    means nothing disabled. An explicitly passed client keeps its own set.
    """
    raw = os.environ.get("ROBLOX_STUDIO_MCP_DISABLED_TOOLS", "")
    names = [name for name in re.split(r"[\s,]+", raw) if name]
    return names or None


def main() -> None:
    try:
        asyncio.run(serve(disabled_tools=_disabled_from_env()))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
