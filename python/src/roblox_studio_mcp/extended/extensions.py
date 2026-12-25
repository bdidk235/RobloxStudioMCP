"""Extended Roblox Studio MCP — additional useful extensions.

Each extension provides a convenience wrapper over one or more raw Studio MCP
tools.  They are registered in extended_server.py as `extended_*` tools.

Usage (direct Python):

    from roblox_studio_mcp.extended import RobloxStudio
    from roblox_studio_mcp.extended.extensions import script_search_and_read

    async with await RobloxStudio.connect() as studio:
        results = await script_search_and_read(studio, "game.ServerScriptService", query="*Script*")
"""

from __future__ import annotations

import asyncio
import os
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

from .writer import _strip_line_prefixes, _pick_bracket_level, _lua_long_bracket, validate_game_tree_path
from .errors import (
    CAPABILITY_DENIED,
    INVALID_ARGUMENT,
    SIZE_LIMIT,
    ToolError,
    describe,
)
from ..roblox import RobloxStudio
from ..types import CallToolResult


_SCRIPT_CLASSES = frozenset({"Script", "LocalScript", "ModuleScript"})

#: Default per-source truncation for script_search_and_read (0 = full source).
DEFAULT_MAX_CHARS_PER_SOURCE = 2000


# --------------------------------------------------------------------------- #
# Path confinement, shared by every tool that reads a caller-named file.
#
# These tools run at the caller's full user privilege and take a path straight
# from the model. Without a root, any user-readable file is readable -- so the
# root is a configured constant, not a per-call argument: the model cannot set
# it, only the operator, via `ROBLOX_STUDIO_MCP_FILE_ROOT` (default: the
# working directory at call time). A second operator switch,
# `ROBLOX_STUDIO_MCP_ALLOW_OUTSIDE=1`, lifts confinement entirely for a host
# whose operator wants that. Both are read from the environment on every call,
# so a test that chdirs into a scratch dir exercises the default honestly.
#
# `resolve()` rather than `os.path.abspath` is the load-bearing choice: resolve
# follows symlinks to their real target, abspath only collapses `..`. A symlink
# inside the root pointing at ~/.ssh/id_rsa passes an abspath check untouched.
# That is the whole bug this replaces.
# --------------------------------------------------------------------------- #

#: Environment override for the confinement root. Unset (or empty) means the
#: working directory at call time, which is today's behaviour.
FILE_ROOT_ENV_VAR = "ROBLOX_STUDIO_MCP_FILE_ROOT"

#: Operator switch that lifts confinement. Deliberately env-only: the tool
#: schemas no longer carry an `allow_outside` argument, so the model cannot
#: set it and a call carrying one is refused before dispatch (see
#: `_reject_removed_arguments` in `extended_server.py`).
ALLOW_OUTSIDE_ENV_VAR = "ROBLOX_STUDIO_MCP_ALLOW_OUTSIDE"


def file_root() -> Path:
    """The directory every caller-named file must resolve inside.

    Read from the environment on every call rather than once at import, for
    two reasons: the process may legitimately change directory (and the
    default must follow), and an operator change must take effect without a
    restart of anything but the server process that already re-reads per call.

    **The root can be a UNC path.** Measured 2026-10-20: a server spawned
    with a WSL working directory inherits ``\\\\wsl.localhost\\<distro>\\<path>``
    as its cwd, so the root is that UNC path rather than a drive-letter one.
    A file written on the WSL side is then reachable by the UNC form, by the
    WSL-style path and by a relative path alike, and the confinement check
    still refuses anything outside the root. The root follows the cwd, so the
    same relative path names different files under different roots.
    """
    override = os.environ.get(FILE_ROOT_ENV_VAR, "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path.cwd().resolve()


def confinement_allows_outside() -> bool:
    """Whether the operator lifted confinement for this host.

    Truthy values are ``1``/``true``/``yes``/``on`` (case-insensitive).
    Anything else -- including unset -- confines.
    """
    return os.environ.get(ALLOW_OUTSIDE_ENV_VAR, "").strip().lower() in (
        "1", "true", "yes", "on",
    )

#: Read a file named by the caller. Default root is the working directory.
#:
#: Sized from :data:`MEASURED_MAX_FILE_BYTES` below, with ~15% headroom --
#: generous enough not to break a real call, tight enough that a runaway read
#: fails instead of emptying memory.
MAX_FILE_BYTES = 16 * 1024 * 1024

#: The largest legitimate file measured on the machine that chose the cap above.
#:
#: Deliberately a separate constant rather than a literal inside the test that
#: checks the cap clears it. With the number in the test, anyone tightening
#: :data:`MAX_FILE_BYTES` could lower the literal in the same commit and satisfy
#: the check -- the test could not fail, because the fact it asserted was
#: editable from the same place as the thing it constrained. Here the two live
#: side by side and one edit cannot move both.
#:
#: Measured 2026-10-04 over 18,508 ``.luau``/``.lua``/``.rbxm``/``.rbxmx`` files
#: under this repo and its parent: the largest is 13,917,476 bytes
#: (``DataModelPatch.rbxm``, shipped with Studio), and the largest a caller would
#: realistically send is a 12,220,210-byte ``.luau``. Both are real inputs, so
#: the cap must clear them.
MEASURED_MAX_FILE_BYTES = 13_917_476


def _confined(file_path: str) -> Path:
    """Resolve ``file_path`` and refuse anything outside the file root.

    The root is :func:`file_root` -- the operator's ``ROBLOX_STUDIO_MCP_FILE_ROOT``,
    defaulting to the working directory -- and the only opt-out is the operator's
    ``ROBLOX_STUDIO_MCP_ALLOW_OUTSIDE``. There is deliberately no per-call flag:
    the path arrives from the model, so a model-settable boolean is the
    disclosure primitive this replaces (outside file + ``file_type="script"`` +
    read-back, two calls).

    Args:
        file_path: The caller-supplied path. Not trusted.

    Returns:
        The resolved absolute path, guaranteed inside the root unless the
        operator lifted confinement. Missing paths inside the root are returned
        so callers can report a normal missing-file error.

    Raises:
        ToolError: ``CAPABILITY_DENIED`` when the resolved path is outside the
            root or is a non-file inside the root. Missing in-root paths are not
            treated as confinement failures.
        ToolError: ``INVALID_ARGUMENT`` when the path cannot be resolved.
    """
    root = file_root()
    try:
        resolved = Path(file_path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        # RuntimeError: a symlink loop resolves forever otherwise.
        # ValueError: embedded NUL bytes / invalid path bytes on some platforms.
        raise ToolError(
            INVALID_ARGUMENT,
            f"file_path could not be resolved: {describe(file_path)}. "
            f"Check for a symlink loop, embedded NUL, or an unreadable parent directory.",
        ) from exc

    if confinement_allows_outside():
        # Confinement is lifted by operator policy, but size/is-file guards still apply.
        if resolved.exists() and not resolved.is_file():
            raise ToolError(
                CAPABILITY_DENIED,
                f"file_path is not a file: {describe(str(resolved))}. These tools read files; directories and special files are refused.",
                path=str(resolved),
            )
        if resolved.exists() and resolved.is_file():
            size = resolved.stat().st_size
            if size > MAX_FILE_BYTES:
                raise ToolError(
                    SIZE_LIMIT,
                    f"file is {size:,} bytes, over the {MAX_FILE_BYTES:,}-byte limit for this tool. Split it, or narrow the path to part of it.",
                    size=size,
                    limit=MAX_FILE_BYTES,
                )
        return resolved

    if not resolved.is_relative_to(root):
        raise ToolError(
            CAPABILITY_DENIED,
            f"file_path is outside the file root. {describe(file_path)} "
            f"resolves to {describe(str(resolved))}, which is outside "
            f"{describe(str(root))}. Pass a path inside the root; only the "
            f"server operator can widen it ({FILE_ROOT_ENV_VAR}) or lift "
            f"confinement ({ALLOW_OUTSIDE_ENV_VAR}=1).",
            path=str(resolved),
            root=str(root),
        )

    if resolved.exists() and not resolved.is_file():
        # Only once the path is known to exist, so a *missing* file still falls
        # through to the caller's existence check as INVALID_ARGUMENT. Confinement
        # answers "where may this point", not "is there anything there".
        raise ToolError(
            CAPABILITY_DENIED,
            f"file_path is inside the working directory but is not a file: "
            f"{describe(str(resolved))}. These tools read files; directories and "
            f"special files are refused.",
            path=str(resolved),
        )

    if not resolved.exists():
        return resolved

    size = resolved.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ToolError(
            SIZE_LIMIT,
            f"file is {size:,} bytes, over the {MAX_FILE_BYTES:,}-byte limit for "
            f"this tool. Split it, or narrow the path to part of it.",
            size=size,
            limit=MAX_FILE_BYTES,
        )

    return resolved


async def _read_one_script(
    studio: RobloxStudio,
    dot_path: str,
    name: Any,
    max_chars: Optional[int],
) -> Optional[Dict[str, Any]]:
    try:
        src_result = await studio.script_read(target_file=dot_path)
    except Exception:
        return None  # Skip unreadable scripts; caller truncates to max_results.
    full = _strip_line_prefixes(src_result.text())
    line_count = 0 if full == "" else len(full.split("\n"))
    source = full
    truncated = False
    if max_chars is not None and max_chars > 0 and len(full) > max_chars:
        source = full[:max_chars]
        truncated = True
    return {
        "path": dot_path,
        "source": source,
        "name": name,
        "line_count": line_count,
        "truncated": truncated,
    }


def _tree_failure(payload: str, root_path: str) -> ToolError:
    """The error a non-JSON tree reply already is.

    Measured 2026-12-03: `search_game_tree(path="game.DoesNotExist")` answers with
    the *text*

        Error: Could not find instance at path 'game.DoesNotExist'

    `json.loads` raised, this module returned `[]`, and a typo became
    indistinguishable from a subtree that holds no scripts - the same
    silent-empty shape this tool was already fixed for once, from the other
    direction. An existing path always lists its own root node (measured:
    `game.ServerStorage` returned six rows including ServerStorage itself), so an
    empty tree is evidence rather than ambiguity.
    """
    lines = (payload or "").strip().splitlines()
    detail = lines[0].strip() if lines else "empty reply"
    if detail.lower().startswith("error:"):
        return ToolError(
            INVALID_ARGUMENT,
            "root_path names nothing in this DataModel: %s. An existing subtree "
            "always lists its own root, so this is a bad path rather than a "
            "subtree with no scripts." % detail[len("error:"):].strip(),
        )
    return ToolError(
        INVALID_ARGUMENT,
        "search_game_tree returned a reply that is not JSON for %s: %s"
        % (root_path, detail[:200]),
    )


async def script_search_and_read(
    studio: RobloxStudio,
    root_path: str,
    query: Optional[str] = None,
    max_results: int = 10,
    max_chars_per_source: Optional[int] = DEFAULT_MAX_CHARS_PER_SOURCE,
) -> List[Dict[str, Any]]:
    """Search for scripts under root_path, then batch-read each source.

    Returns a list of dicts: [{"path": ..., "source": ..., "name": ...,
    "line_count": ..., "truncated": ...}]. Sources are truncated to
    ``max_chars_per_source`` (default 2000) to keep payloads small;
    ``line_count`` always reflects the full source. Pass 0 or None for full
    sources. Unreadable scripts are skipped. A tree reply that is not JSON raises
    INVALID_ARGUMENT carrying Studio's own message, because Studio reports a
    path that does not exist that way and returning [] made a typo look
    exactly like an empty subtree (measured 2026-12-03).

    **Omitting ``query`` means no name filter, and that is the fix.** This used
    to pass ``keywords="Script"`` when ``query`` was None, so the *optional*
    parameter defaulted to a filter: an agent auditing ``ServerScriptService``
    for its scripts got back only the ones whose names happened to contain
    "Script", with no indication anything was excluded. Every legitimate script
    not matching that substring vanished from an audit with zero signal - found
    by hostile fuzzing, which asked for "everything under this path" and got a
    partial answer that looked complete.

    An empty ``keywords`` is what the underlying tool takes for "no filter",
    which is what the schema already promised by making the parameter optional.

    Shape faults fail here, before any Studio call: a ``root_path`` that is
    not a game-tree path raises ``INVALID_ARGUMENT`` rather than returning
    whatever the tree search happens to do with it, and a non-integer or
    out-of-range max_results raises too. An empty list therefore means the
    query was well-formed and the subtree really holds no scripts.

    A path that does not exist is an error, not an empty list. The previous
    text here called that a known blind spot and blamed an unverified error
    shape; the shape is now measured (2026-12-03): Studio answers a bad path
    with the prose line "Error: Could not find instance at path ...", which used
    to fail json.loads and become an empty list. _tree_failure turns it into
    INVALID_ARGUMENT carrying that line, so a typo no longer reads as an empty
    audit.
    """
    import json as _json

    from .grep import _bounded_int

    validate_game_tree_path(root_path, field="root_path")
    max_results = _bounded_int("max_results", max_results, 1, 100)

    # Use search_game_tree to find scripts (requires datamodel_type for Edit mode).
    tree_result = await studio.search_game_tree(
        path=root_path,
        datamodel_type="Edit",
        keywords=query or "",
    )
    try:
        tree_data = _json.loads(tree_result.text())
    except (ValueError, TypeError):
        # Studio reports a bad path as prose, not as an error result, so this is
        # where "you typed it wrong" was being flattened into "there is nothing
        # here" - see _tree_failure.
        raise _tree_failure(tree_result.text(), root_path) from None
    # Some servers wrap the list in a dict (e.g. {"instances": [...]}).
    if isinstance(tree_data, dict):
        for key in ("instances", "data", "result", "children"):
            value = tree_data.get(key)
            if isinstance(value, list):
                tree_data = value
                break
    if not isinstance(tree_data, list):
        return []

    candidates: List[tuple[str, Any]] = []
    for item in tree_data:
        if not isinstance(item, dict):
            continue
        if item.get("className") not in _SCRIPT_CLASSES:
            continue
        full_path = item.get("fullPath")
        if full_path:
            candidates.append((full_path, item.get("name")))
        if len(candidates) >= max_results:
            break

    # Batch-read concurrently (bounded) instead of one round-trip at a time.
    sem = asyncio.Semaphore(5)

    async def _bounded(path: str, name: Any) -> Optional[Dict[str, Any]]:
        async with sem:
            return await _read_one_script(studio, path, name, max_chars_per_source)

    gathered = await asyncio.gather(*(_bounded(p, n) for p, n in candidates))
    return [r for r in gathered if r is not None]


async def insert_asset_from_file(
    studio: RobloxStudio,
    file_path: str,
    file_type: str = "script",
    asset_name: Optional[str] = None,
    parent_path: str = "game.Workspace",
    className: str = "Script",
) -> Dict[str, Any]:
    """Insert a local file into the game tree.

    ``file_path`` is confined to the operator's file root (see :func:`file_root`).
    A path outside it -- by ``..`` or through a symlink pointing out -- is refused
    with ``CAPABILITY_DENIED``. Files over ``MAX_FILE_BYTES`` are refused with
    ``SIZE_LIMIT``.

    There is no per-call opt-out: the path arrives from the model, and the old
    ``allow_outside`` tool argument was the disclosure primitive this replaces.
    Only the operator can widen the root, via the environment.

    Args:
        file_type: One of "script" (luau/lua), "model" (rbxm/rbxmx), or
            "image" (png/jpg/jpeg).  Order of priority: script, model, image.
        asset_name: Name to give the inserted instance (defaults to file basename).
        parent_path: Container path in the DataModel (e.g. game.ReplicatedStorage).
        className: Roblox class for script files (Script, LocalScript, ModuleScript).

    Returns:
        Dict with "status" and relevant fields.
    """
    import os
    import re

    # Rebind rather than keep a second name: every later read in this function
    # uses `file_path`, and there is deliberately no `resolved` local left to
    # disagree with it. The value is the confined one, so `isfile`, `basename`,
    # `open` and the `store_image` call all see the same absolute path with no
    # second expansion anywhere.
    resolved_path = str(_confined(file_path))
    file_path = resolved_path

    if not os.path.isfile(file_path):
        # INVALID_ARGUMENT, deliberately not NOT_FOUND and deliberately not a
        # FileNotFoundError. This used to classify as NOT_FOUND purely because
        # the message contained "not found", but NOT_FOUND in this vocabulary
        # means "the thing you named is not in the DataModel" - the recovery
        # there is to re-list the DataModel, which is useless when the miss is
        # on the host filesystem and the DataModel was never consulted. The
        # recovery here is to send a path that exists, which is an argument
        # fault like any other. Raising the code rather than hoping `classify`
        # guesses right also stops a reworded message from silently moving the
        # code.
        raise ToolError(
            INVALID_ARGUMENT,
            f"file_path must name an existing local file, got {describe(file_path)}. "

            f"Read the path back before sending it.",
        )
    if file_type == "model" or parent_path:
        # Model import always interpolates parent_path into Luau; empty/invalid is a caller error.
        validate_game_tree_path(parent_path, field="parent_path")

    file_type = file_type.lower()
    target_name = asset_name or os.path.splitext(os.path.basename(file_path))[0]
    if not target_name:
        raise ToolError(
            INVALID_ARGUMENT,
            f"Could not derive asset_name from file_path {describe(file_path)}. "
            f"Pass asset_name explicitly.",
        )

    if file_type == "image":
        # Step 1: Upload via store_image
        try:
            store_result = await studio.call("store_image", {"filePath": file_path})
            store_text = store_result.text()
        except Exception as e:
            return {
                "status": "store_image_failed",
                "file_path": file_path,
                "note": f"store_image call failed: {str(e)[:200]}",
            }

        match = re.search(r"IMAGEID_([A-Za-z0-9_-]+)", store_text)
        if not match:
            return {
                "status": "upload_parsing_failed",
                "file_path": file_path,
                "note": f"Could not parse image ID from store_image response: {store_text[:200]}",
            }

        image_id = match.group(1)
        insert_kwargs: Dict[str, Any] = {
            "assetId": image_id,
            "assetType": "Image",
        }
        if asset_name:
            insert_kwargs["assetName"] = asset_name
        if parent_path:
            insert_kwargs["parentPath"] = parent_path

        try:
            insert_result = await studio.call("insert_asset", insert_kwargs)
            return {
                "status": "inserted",
                "file_path": file_path,
                "image_id": image_id,
                "asset_name": asset_name,
                "parent_path": parent_path,
                "result": insert_result.text(),
            }
        except Exception as e:
            return {
                "status": "insert_failed",
                "file_path": file_path,
                "image_id": image_id,
                "note": f"insert_asset failed: {str(e)[:300]}. "
                        "May require asset in inventory or Studio MCP permissions.",
            }

    if file_type == "script":
        with open(resolved_path, "r", encoding="utf-8", newline=None) as f:
            # Universal newlines: CRLF files produce identical Sources
            # regardless of which client imports them.
            content = f.read().replace("\r\n", "\n").replace("\r", "\n")

        # Determine the target path in the game tree
        target_path = f"{parent_path.rstrip('.')}.{target_name}" if parent_path else target_name

        from .writer import write_script
        status = await write_script(
            studio,
            target_path,
            content,
            className=className,
            create_if_missing=True,
        )
        return {
            "status": status,
            "file_path": file_path,
            "target_path": target_path,
            "asset_name": target_name,
            "parent_path": parent_path,
            "className": className,
        }

    if file_type == "model":
        # Import WITHOUT LoadLocalAsset (needs RobloxScript/plugin security
        # the Assistant's execute_luau lacks).  Instead: base64 the bytes,
        # `write` slice 0 into a SINGLE scratch ModuleScript, append the rest
        # via ScriptEditorService:UpdateSourceAsync, then in-Studio read
        # .Source -> EncodingService:Base64Decode -> buffer ->
        # SerializationService:DeserializeInstancesAsync -> parent_path.
        # Proven against live Studio (651KB binary .rbxm + 6.7MB XML .rbxmx).
        import base64

        from .writer import write_script

        # Scratch lives in PluginGuiService: studio-only, never replicates or
        # publishes with the place (unlike ServerStorage).
        _MODEL_SLICE_CHARS = 180 * 1024
        _SCRATCH_NAME = "RBXImportPayload"
        _SCRATCH_PATH = f"game.PluginGuiService.{_SCRATCH_NAME}"
        try:
            with open(resolved_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
        except OSError as e:
            return {
                "status": "insert_failed",
                "file_path": file_path,
                "note": f"model load failed: could not read file: {str(e)[:200]}",
            }
        if not b64:
            return {
                "status": "insert_failed",
                "file_path": file_path,
                "note": "model load failed: file is empty.",
            }
        slices = [b64[i:i + _MODEL_SLICE_CHARS] for i in range(0, len(b64), _MODEL_SLICE_CHARS)]

        try:
            await studio.execute_luau(
                f"local old = game.PluginGuiService:FindFirstChild({_SCRATCH_NAME!r})\n"
                "if old then old:Destroy() end\n"
                "return \"scratch clean\"\n",
                datamodel_type="Edit",
            )
            await write_script(
                studio, _SCRATCH_PATH, slices[0],
                className="ModuleScript", create_if_missing=True,
            )
            for i in range(1, len(slices)):
                lit = _lua_long_bracket(slices[i], _pick_bracket_level(slices[i]))
                await studio.execute_luau(
                    f"local target = {_SCRATCH_PATH}\n"
                    f"local slice = {lit}\n"
                    "game:GetService(\"ScriptEditorService\"):UpdateSourceAsync"
                    "(target, function(old) return old .. slice end)\n"
                    "return \"appended \" .. #slice\n",
                    datamodel_type="Edit",
                )
            name_lit = _lua_long_bracket(target_name, _pick_bracket_level(target_name))
            assemble = (
                f"local target = {_SCRATCH_PATH}\n"
                "local data = target.Source\n"
                "local raw = game:GetService(\"EncodingService\"):Base64Decode(buffer.fromstring(data))\n"
                "local instances = game:GetService(\"SerializationService\"):DeserializeInstancesAsync(raw)\n"
                "assert(#instances > 0, \"deserialized zero instances\")\n"
                f"if #instances == 1 then instances[1].Name = {name_lit} end\n"
                f"local parent = {parent_path}\n"
                "local names = {}\n"
                "for _, inst in ipairs(instances) do\n"
                "  inst.Parent = parent\n"
                "  table.insert(names, inst.ClassName .. \":\" .. inst.Name)\n"
                "end\n"
                "target:Destroy()\n"
                "return \"imported \" .. #instances .. \" root(s): \" .. table.concat(names, \", \")\n"
            )
            result = await studio.execute_luau(assemble, datamodel_type="Edit")
            return {
                "status": "inserted",
                "file_path": file_path,
                "asset_name": target_name,
                "parent_path": parent_path,
                "result": result.text(),
            }
        except Exception as e:
            return {
                "status": "insert_failed",
                "file_path": file_path,
                "note": f"model load failed: {str(e)[:300]}. "
                        "May require file path accessible to Studio.",
            }

    return {
        "status": "unsupported_file_type",
        "file_path": file_path,
        "note": f"file_type '{file_type}' is not supported. Supported: script, model, image",
    }


class WatchResult(TypedDict):
    """What :meth:`_ConsoleWatch.poll` actually returns.

    This exists because of a shipped bug. ``extended_watch_output`` read
    ``result["text"]`` while this dict is keyed ``new_lines`` / ``total_lines`` /
    ``last_line``; ``.get("text", "")`` supplied the default, the tool returned
    ``{"returned": 0}`` on **every** call, and it reported ``isError: false``.

    The honest limit, measured: with the return type as bare
    ``Dict[str, Any]`` no type checker can see it, and with a ``TypedDict``
    **neither mypy nor pyright flags the ``.get()`` form** - a defaulted
    ``.get`` on a missing key is legal by design in both. What a TypedDict *does*
    catch is the subscript form, and what it does for this codebase is make the
    three real keys visible in one place. See
    ``python/scripts/typecheck_acid_test.py`` for the measurement, and
    ``TODO.md`` for the conclusion that the annotation is the fix and the checker
    is a backstop.
    """

    new_lines: List[str]
    total_lines: int
    last_line: Optional[str]


class _ConsoleWatch:
    """Stateful watch that remembers console output between polls.

    Assumes logs are append-only. Handles duplicate lines by matching on the
    last occurrence, and log truncation/rotation by falling back to the full
    current buffer.
    """

    _FIRST_CALL_TAIL = 20
    _MAX_NEW_LINES = 200

    def __init__(self):
        self._last_lines: List[str] = []

    def _diff(self, current: List[str]) -> List[str]:
        previous = self._last_lines
        if not previous:
            return current[-self._FIRST_CALL_TAIL:]
        # Fast path: previous buffer is an exact prefix of current (append-only).
        if len(current) >= len(previous) and current[: len(previous)] == previous:
            return current[len(previous):]
        # Rotation/truncation path: find overlap between previous suffix and
        # current prefix. This keeps newly appended lines after a rotated buffer.
        max_overlap = min(len(previous), len(current))
        for k in range(max_overlap, 0, -1):
            if previous[-k:] == current[:k]:
                return current[k:]
        # Heuristic: console kept tail but dropped an unknown head.
        if len(current) < len(previous) and previous[-len(current):] == current:
            return []
        # If no overlap, the buffer was replaced/truncated beyond recognition.
        return list(current)

    async def poll(self, studio: RobloxStudio) -> WatchResult:
        result = await studio.call("get_console_output", {})
        lines = result.text().splitlines()

        new_lines = self._diff(lines)[-self._MAX_NEW_LINES:]
        self._last_lines = lines
        return {
            "new_lines": new_lines,
            "total_lines": len(lines),
            "last_line": lines[-1] if lines else None,
        }


# Persistent watch states keyed by studio target, so the MCP server tool
# (which gets a fresh call each time) still returns only *new* lines.
_WATCH_STATES: Dict[str, _ConsoleWatch] = {}
_MAX_WATCH_STATES = 128


def get_watch_state(key: str = "default") -> _ConsoleWatch:
    """Return (creating if needed) the persistent watch state for ``key``."""
    watch = _WATCH_STATES.get(key)
    if watch is None:
        watch = _ConsoleWatch()
        _WATCH_STATES[key] = watch
        # Bound growth across many studio ids/restarts (L-12 residual).
        while len(_WATCH_STATES) > _MAX_WATCH_STATES:
            oldest = next(iter(_WATCH_STATES))
            if oldest == key:
                break
            del _WATCH_STATES[oldest]
    return watch


async def watch_output(
    studio: RobloxStudio,
    watch_state: Optional[_ConsoleWatch] = None,
) -> WatchResult:
    """Poll console output and return only new lines since last call.

    When ``watch_state`` is omitted a process-wide default is reused so
    consecutive calls only return fresh lines. Pass an explicit
    :class:`_ConsoleWatch` for isolated/per-studio tracking.
    """
    if watch_state is None:
        key = getattr(studio, "studio_id", None) or "default"
        watch_state = get_watch_state(str(key))
    return await watch_state.poll(studio)


_ERROR_HINTS = ("error", "failed", "fail", "stack trace", "exception")
_ZERO_ERROR_COUNT_RE = re.compile(r"\b0\s+(?:errors?|fail(?:ed|ures?)?)\b", re.IGNORECASE)
_NONZERO_ERROR_COUNT_RE = re.compile(r"\b([1-9]\d*)\s+(?:errors?|fail(?:ed|ures?)?)\b", re.IGNORECASE)
_ZERO_WARNING_COUNT_RE = re.compile(r"\b0\s+warnings?\b", re.IGNORECASE)
_NONZERO_WARNING_COUNT_RE = re.compile(r"\b([1-9]\d*)\s+warnings?\b", re.IGNORECASE)


def _is_error_line(line: str) -> bool:
    lowered = line.lower()
    # Ignore benign "0 errors" / "0 failed" summaries, but not "0 errors, 10 failed".
    if _ZERO_ERROR_COUNT_RE.search(lowered) and not _NONZERO_ERROR_COUNT_RE.search(lowered):
        return False
    return any(hint in lowered for hint in _ERROR_HINTS)


async def run_tests(
    studio: RobloxStudio,
    test_paths: Optional[List[str]] = None,
    wait_seconds: float = 2.0,
    max_lines: int = 30,
) -> Dict[str, Any]:
    """Run play testing and collect output as a test summary.

    Args:
        test_paths: Optional script paths to verify exist before playing.
        wait_seconds: How long to let play-mode output accumulate.
        max_lines: Max console lines returned in the summary.

    Returns {passed: bool, console_lines: [...], errors: [...]}
    """
    # The loop below runs until output stabilises *or the budget runs out*,
    # so an unbounded budget is an unbounded loop: `1e9` only terminates if
    # the console happens to go quiet, and NaN never satisfies `>=` at all.
    # Cap it at the client's own timeout horizon; anything above is a fault.
    if (
        isinstance(wait_seconds, bool)
        or not isinstance(wait_seconds, (int, float))
        or not math.isfinite(float(wait_seconds))
        or not 0 <= float(wait_seconds) <= 120
    ):
        raise ToolError(
            INVALID_ARGUMENT,
            f"wait_seconds must be a number between 0 and 120, got "
            f"{describe(wait_seconds)}.",
        )
    try:
        max_lines = int(max_lines)
    except (TypeError, ValueError):
        raise ToolError(INVALID_ARGUMENT, f"max_lines must be an integer, got {describe(max_lines)}.")
    if max_lines < 0 or max_lines > 5000:
        raise ToolError(INVALID_ARGUMENT, f"max_lines must be an integer between 0 and 5000, got {describe(max_lines)}.")
    missing: List[str] = []
    if test_paths:
        for path in test_paths:
            try:
                await studio.script_read(path)
            except Exception as exc:
                missing.append(f"{path}: {exc}")
    # Missing scripts are a blocked precondition; don't enter play mode.
    if missing:
        return {
            "passed": False,
            "console_lines": [],
            "errors": [f"Missing test script: {m}" for m in missing],
        }

    await studio.start_play()
    try:
        # Poll until output stabilises or the budget runs out, instead of a
        # single fixed sleep (flaky on slow places). Never treat an empty
        # first snapshot as settled.
        console_text = ""
        interval = 0.5
        elapsed = 0.0
        last_snapshot = None
        stable_for = 0.0
        while True:
            sleep_for = min(interval, max(0.0, float(wait_seconds) - elapsed))
            if sleep_for > 0:
                await asyncio.sleep(sleep_for)
                elapsed += sleep_for
            console_result = await studio.call("get_console_output", {})
            console_text = console_result.text()
            if last_snapshot is None:
                last_snapshot = console_text
                stable_for = 0.0
            elif console_text == last_snapshot:
                if console_text.strip():
                    stable_for += sleep_for
                    if stable_for >= interval:
                        break
            else:
                last_snapshot = console_text
                stable_for = 0.0
            if elapsed >= float(wait_seconds):
                break
        lines = console_text.splitlines() if console_text else []
        errors = [line for line in lines if _is_error_line(line)]
        passed = not errors
        return {
            "passed": passed,
            "console_lines": lines[-max_lines:] if max_lines > 0 else [],
            "errors": errors,
        }
    finally:
        await studio.stop_play()

#: Verdict vocabulary for the playtest report. Kept as a tuple so the set is
#: visible and a typo in a branch below is a test failure.
PLAYTEST_VERDICTS = ("pass", "flaky", "fail", "blocked", "timeout")
PLAYTEST_SCHEMA = "roblox-studio-mcp/playtest-report/v1"

#: The dev-hook protocol prints one line per check. Parsed when present, so a
#: place that speaks the protocol gets real totals and one that does not still
#: gets an honest single verdict.
_CHECK_LINE_RE = re.compile(r"^(PASS|FAIL|SKIP)\s+(\S+)\s*(.*)$")

_WARNING_HINTS = ("warning", "warn:")
_PATH_TOKEN_RE = re.compile(r"\bg(?:ame)?\.[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)+")


def _is_warning_line(line: str) -> bool:
    lowered = line.lower()
    # Ignore "0 warnings" summaries, but not "0 errors, 2 warnings".
    if _ZERO_WARNING_COUNT_RE.search(lowered) and not _NONZERO_WARNING_COUNT_RE.search(lowered):
        # A line can still be a real warning (not a count summary); only suppress
        # when it reads like a summary count and has no nonzero warning count.
        if re.search(r"\b\d+\s+warnings?\b", lowered):
            return False
    return any(hint in lowered for hint in _WARNING_HINTS)


def _protocol_totals(lines: List[str]) -> Dict[str, int]:
    totals = {"pass": 0, "fail": 0, "skip": 0}
    for line in lines:
        match = _CHECK_LINE_RE.match(line)
        if match:
            totals[match.group(1).lower()] += 1
    return totals


def _protocol_failures(lines: List[str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for line in lines:
        match = _CHECK_LINE_RE.match(line)
        if match and match.group(1) == "FAIL":
            rows.append({"name": match.group(2), "detail": match.group(3).strip()})
    return rows


def _console_failures(error_lines: List[str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for i, line in enumerate(error_lines, start=1):
        if line.startswith("Missing test script:"):
            continue
        rows.append({"name": "console.error.%d" % i, "detail": line.strip()})
    return rows


async def _place_identity(studio: RobloxStudio):
    """Place id, DataModel debug id and place name, or blanks.

    One round trip, in Edit mode before the play session starts. A failure here
    is not worth blocking a run over: the report says less, it does not lie.
    """
    try:
        result = await studio.execute_luau(
            "return tostring(game.PlaceId) .. '|' .. game:GetDebugId() .. '|' .. game.Name",
            datamodel_type="Edit",
        )
        parts = result.text().strip().split("|", 2)
        place_id = int(parts[0]) if parts and parts[0].isdigit() else 0
        debug_id = parts[1] if len(parts) > 1 else ""
        name = parts[2] if len(parts) > 2 else ""
        return place_id, debug_id, name
    except Exception:
        return 0, "", ""


def _attempt_verdict(summary: Dict[str, Any], *, timed_out: bool, blocked: bool) -> str:
    if timed_out:
        return "timeout"
    if blocked:
        return "blocked"
    lines = list(summary.get("console_lines") or [])
    run_failed = not summary.get("passed") or any(line.startswith("FAIL ") for line in lines)
    return "fail" if run_failed else "pass"


def _overall_verdict(attempts: List[Dict[str, Any]]) -> str:
    if not attempts:
        return "blocked"
    verdicts = [a["verdict"] for a in attempts]
    last = verdicts[-1]
    if "blocked" in verdicts:
        return "blocked"
    if last == "timeout":
        return "timeout"
    if last == "fail":
        return "flaky" if "pass" in verdicts[:-1] else "fail"
    if last == "pass":
        return "flaky" if any(v in ("fail", "timeout") for v in verdicts[:-1]) else "pass"
    return last


def _verdict_reason(verdict: str, attempts: List[Dict[str, Any]]) -> str:
    if not attempts:
        return "no_attempts"
    last = attempts[-1]
    if verdict == "blocked":
        errs = last.get("errors") or []
        if any(e.startswith("Missing test script:") for e in errs):
            return "missing_scripts"
        if any("Play mode is not available" in e or "start" in e.lower() for e in errs):
            return "play_start_failed"
        return "transport_error"
    if verdict == "timeout":
        if any(a["verdict"] == "fail" for a in attempts[:-1]):
            return "budget_exceeded_after_failure"
        if any(a["verdict"] == "pass" for a in attempts[:-1]):
            return "budget_exceeded_after_pass"
        return "budget_exceeded"
    if verdict == "flaky":
        if any(a["verdict"] == "timeout" for a in attempts[:-1]):
            return "timeout_then_pass"
        return "fail_then_pass"
    if verdict == "fail":
        if last.get("protocol_failures"):
            return "protocol_failures"
        return "console_errors"
    return "clean"


async def playtest_report(
    studio: RobloxStudio,
    *,
    test_paths: Optional[List[str]] = None,
    targets: Optional[str] = None,
    attempts: int = 1,
    wait_seconds: float = 2.0,
    timeout_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Run the place and return a machine-readable playtest verdict report.

    A wrapper, not a replacement: the run itself is run_tests, so there is one
    play-test implementation and the two tools cannot disagree about what
    "passed" means.

    The report includes per-attempt outcomes, config, verdict_reason, signals, and
    limitations. It drops low-signal/redundant v1 fields (newFailures, hardcoded
    command, fixed gates as primary signal) while keeping actionable data.
    """
    if (
        isinstance(attempts, bool)
        or not isinstance(attempts, int)
        or not 1 <= attempts <= 5
    ):
        raise ToolError(
            INVALID_ARGUMENT,
            "attempts must be an integer between 1 and 5, got %s." % describe(attempts),
        )

    if timeout_seconds is not None and (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not 0 < timeout_seconds <= 600
    ):
        raise ToolError(
            INVALID_ARGUMENT,
            "timeout_seconds must be a number above 0 and at most 600, or null, "
            "got %s." % describe(timeout_seconds),
        )

    started_at = datetime.now(timezone.utc)
    place_id, debug_id, place_name = await _place_identity(studio)

    attempt_rows: List[Dict[str, Any]] = []
    for i in range(attempts):
        attempt_started = datetime.now(timezone.utc)
        timed_out = False
        blocked = False
        summary: Dict[str, Any]
        try:
            task = asyncio.ensure_future(
                run_tests(
                    studio,
                    test_paths=list(test_paths) if test_paths else None,
                    wait_seconds=wait_seconds,
                    max_lines=500,
                )
            )
            if timeout_seconds is not None:
                _done, pending = await asyncio.wait({task}, timeout=timeout_seconds)
                if pending:
                    task.cancel()
                    try:
                        await task
                    except BaseException:
                        pass
                    timed_out = True
                    summary = {
                        "passed": False,
                        "console_lines": [],
                        "errors": ["play run exceeded %gs" % timeout_seconds],
                    }
                else:
                    summary = await task
            else:
                summary = await task
        except Exception as exc:
            blocked = True
            summary = {
                "passed": False,
                "console_lines": [],
                "errors": ["%s: %s" % (type(exc).__name__, exc)],
            }

        lines = list(summary.get("console_lines") or [])
        error_lines = list(summary.get("errors") or [])
        warning_lines = [line for line in lines if _is_warning_line(line)]
        protocol_totals = _protocol_totals(lines)
        protocol_failures = _protocol_failures(lines)
        missing = [e for e in error_lines if e.startswith("Missing test script:")]
        if missing:
            blocked = True

        verdict_attempt = _attempt_verdict(summary, timed_out=timed_out, blocked=blocked)
        attempt_finished = datetime.now(timezone.utc)
        attempt_rows.append(
            {
                "index": i + 1,
                "verdict": verdict_attempt,
                "duration_sec": round((attempt_finished - attempt_started).total_seconds(), 3),
                "errors": error_lines,
                "warnings": warning_lines,
                "console_lines": lines,
                "protocol_totals": protocol_totals,
                "protocol_failures": protocol_failures,
            }
        )
        # blocked is terminal (can't start / missing scripts / transport). timeout
        # and fail are attempt outcomes; later attempts can still prove flaky.
        if blocked:
            break

    verdict = _overall_verdict(attempt_rows)
    verdict_reason = _verdict_reason(verdict, attempt_rows)

    all_errors: List[str] = []
    all_warnings: List[str] = []
    all_protocol_failures: List[Dict[str, Any]] = []
    protocol_totals = {"pass": 0, "fail": 0, "skip": 0}
    exercised = set(test_paths or [])
    for a in attempt_rows:
        for e in a["errors"]:
            if e not in all_errors:
                all_errors.append(e)
            exercised.update(_PATH_TOKEN_RE.findall(e))
        for w in a["warnings"]:
            if w not in all_warnings:
                all_warnings.append(w)
        for line in a["console_lines"]:
            exercised.update(_PATH_TOKEN_RE.findall(line))
        for pf in a["protocol_failures"]:
            if pf not in all_protocol_failures:
                all_protocol_failures.append(pf)
        for k in protocol_totals:
            protocol_totals[k] += a["protocol_totals"].get(k, 0)

    console_failures = _console_failures(all_errors)
    failures = all_protocol_failures + [
        f for f in console_failures
        if not any(p.get("detail") == f.get("detail") for p in all_protocol_failures)
    ]

    limitations: List[str] = []
    if timeout_seconds is None:
        limitations.append("No timeout_seconds budget set; hangs rely on run_tests settling behavior.")
    if attempts == 1:
        limitations.append("Single attempt: flaky verdict is impossible by construction.")
    if not any(protocol_totals.values()):
        limitations.append("No dev-hook protocol lines detected; pass/fail is inferred from console heuristics.")
    if verdict == "timeout":
        limitations.append("Timeout cancels the report future; Studio may still be settling out of play.")

    finished_at = datetime.now(timezone.utc)
    return {
        "schema": PLAYTEST_SCHEMA,
        "verdict": verdict,
        "verdict_reason": verdict_reason,
        "summary": {
            "attempts_requested": attempts,
            "attempts_run": len(attempt_rows),
            "passed_attempts": sum(1 for a in attempt_rows if a["verdict"] == "pass"),
            "failed_attempts": sum(1 for a in attempt_rows if a["verdict"] == "fail"),
            "timed_out_attempts": sum(1 for a in attempt_rows if a["verdict"] == "timeout"),
            "blocked_attempts": sum(1 for a in attempt_rows if a["verdict"] == "blocked"),
            "duration_sec": round((finished_at - started_at).total_seconds(), 3),
        },
        "config": {
            "wait_seconds": wait_seconds,
            "timeout_seconds": timeout_seconds,
            "test_paths": list(test_paths or []),
            "targets": targets or "",
        },
        "place": {"place_id": place_id, "name": place_name, "debug_id": debug_id},
        "timestamps": {
            "started_at": started_at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "finished_at": finished_at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        },
        "attempts": attempt_rows,
        "signals": {
            "console_errors": all_errors,
            "console_warnings": all_warnings,
            "protocol_totals": protocol_totals,
            "protocol_failures": all_protocol_failures,
            "console_failures": console_failures,
            "exercised_paths": sorted(exercised),
        },
        "failures": failures,
        "limitations": limitations,
    }


async def execute_luau_from_file(
    studio: RobloxStudio,
    file_path: str,
    datamodel_type: str = "Edit",
    encoding: str = "utf-8",
) -> CallToolResult:
    """Execute Luau source read from a local file.

    Same as :meth:`RobloxStudio.execute_luau`, but the code comes from a
    ``.luau``/``.lua`` file on disk instead of an inline string — useful for
    long scripts kept under version control or generated by other tools.

    ``file_path`` is confined to the operator's file root (see :func:`file_root`).
    A path outside it -- by ``..`` or through a symlink pointing out -- is refused
    with ``CAPABILITY_DENIED``. Files over ``MAX_FILE_BYTES`` are refused with
    ``SIZE_LIMIT``. There is no per-call opt-out (see
    :func:`insert_asset_from_file` for why the old ``allow_outside`` argument
    is gone).

    Args:
        studio: A connected :class:`RobloxStudio` (use the singleton).
        file_path: Local file to read, inside the file root. ``~`` is
            expanded first, then the result must land back inside the root --
            expanding ``~`` alone is not an escape hatch.
        datamodel_type: DataModel to run in (``"Edit"``, ``"Client"``,
            ``"Server"``).
        encoding: File encoding (default UTF-8).

    Raises:
        ToolError: ``CAPABILITY_DENIED`` if ``file_path`` resolves outside the
            working directory or is not a regular file; ``SIZE_LIMIT`` if it is
            over ``MAX_FILE_BYTES``; ``INVALID_ARGUMENT`` if it does not exist
            inside the root, or names an empty file. The latter are the caller's
            argument rather than a DataModel miss, so neither is ``NOT_FOUND``.

    Returns:
        The execution result from Studio.
    """
    import os

    # Confine first, then check existence -- so a path outside the root is
    # refused as outside rather than probed for existence.
    resolved = str(_confined(file_path))
    if not os.path.isfile(resolved):
        # INVALID_ARGUMENT rather than NOT_FOUND: see the same decision in
        # `insert_asset_from_file`. The DataModel was never consulted here.
        raise ToolError(
            INVALID_ARGUMENT,
            f"file_path must name an existing local file, got {describe(resolved)}.",

        )
    with open(resolved, "r", encoding=encoding, newline=None) as f:
        # Universal newlines, so one written file reads back identically.
        code = f.read().replace("\r\n", "\n").replace("\r", "\n")
    if not code.strip():
        raise ToolError(
            INVALID_ARGUMENT,
            f"file_path names an empty file: {describe(resolved)}. "

            f"Write the Luau to it before executing.",
        )
    return _annotate_array_escape(
          await studio.execute_luau(code, datamodel_type=datamodel_type)
      )


#: What Studio's serialiser does to an array, measured live. See
#: :func:`_array_escape_paths`.
ARRAY_ESCAPE_NOTE = (
      "Array-shaped values do not survive this transport. Studio stringifies "
      "integer keys, so a Luau array {10,20,30} arrives as an object with keys "
      "\"1\",\"2\",\"3\" rather than [10,20,30], and Vector2.new(3,4) arrives as "
      "the single string \"3, 4\". Reported at: %s. This is a NOTE and nothing "
      "was rewritten: a table with genuine string keys \"1\",\"2\" produces the "
      "identical bytes, so repairing it would corrupt real data. Serialise at the "
      "source - HttpService:JSONEncode - and read the string, which survives "
      "intact."
  )


def _array_escape_paths(value: Any, path: str = "") -> List[str]:
      """Where a Luau array most likely arrived as a string-keyed object.

      Measured live against a real Studio, 2026-09-30:

      ==========================  =========================================
      Luau returned                arrived as
      ==========================  =========================================
      ``{10,20,30}``               ``{"1":10,"2":20,"3":30}``
      ``{rows={{n=1,v=10},...}}``  ``{"rows":{"1":{...},"2":{...}}}``
      ``{p=Vector2.new(3,4)}``     ``{"p":"3, 4"}``
      ``JSONEncode({10,20,30})``   ``{"json":"[10,20,30]"}``  - intact
      ==========================  =========================================

      The signature is a dict whose keys are exactly ``"1".."n"`` with ``n >= 2``
      and nothing else. **This cannot be repaired, only reported** - and that is
      the point of returning a note rather than fixing it:

      * ``{[1]=x,[2]=y}`` is a genuine Luau **array** and should have been a list
      * ``{["1"]=x,["2"]=y}`` is a genuine **string-keyed map** and is already
        correct as ``{"1":x,"2":y}``

      Both serialise to the same bytes. Any heuristic that "fixes" the first
      silently corrupts the second, and any hard failure fires on the second. So
      the only honest move is to say the shape is present and let the caller
      decide at the source, where the distinction still exists.

      The originating measurement is a 165-row driver that returned ``{}`` with no
      error because of exactly this - invisible without a control, and one step from a
      false finding about the engine. The trap belongs to the relayed transport rather
      than to any one tool, so the record is the ``rsx-transport`` skill
      (*`return` loses array-ness, and it cannot be put back*), not a file of its own.
      """
      found: List[str] = []
      if isinstance(value, dict):
          # `str(k)` before the digit test, not after. A dict built in-process
          # can have real `int` keys - `{1: x, 2: y}` - and `k.isdigit()` on an
          # int is an AttributeError that escaped this function and would have
          # failed the whole tool call. Over JSON the keys are always strings, so
          # only an in-process caller reaches it; that is still a caller.
          keys = [str(k) for k in value]
          if len(keys) >= 2 and all(k.isdigit() for k in keys):
              numbers = sorted(int(k) for k in keys)
              if numbers == list(range(1, len(numbers) + 1)):
                  found.append(path or "(root)")
          for key, item in value.items():
              found.extend(_array_escape_paths(item, "%s.%s" % (path, key) if path else str(key)))
      elif isinstance(value, list):
          for index, item in enumerate(value):
              found.extend(_array_escape_paths(item, "%s[%d]" % (path, index)))
      return found


def _annotate_array_escape(result: CallToolResult) -> CallToolResult:
      """Append the array-escape note when the result shows the shape. Never edits it.

      Additive on purpose. The payload the caller reads is untouched, because the
      two candidate shapes are indistinguishable and any rewrite is a coin flip.

      The whole body is guarded, not just the parse. A diagnostic that can fail
      the call it is annotating is worse than no diagnostic, and an earlier draft
      guarded only ``json()`` - which is exactly how the integer-key crash below
      got as far as escaping.
      """
      try:
          parsed = result.json()
          if not isinstance(parsed, (dict, list)):
              return result
          paths = _array_escape_paths(parsed)
      except Exception:  # noqa: BLE001 - see above
          return result
      if not paths:
          return result
      shown = ", ".join(paths[:5])
      if len(paths) > 5:
          shown += " (+%d more)" % (len(paths) - 5)
      result.content.append(
          {"type": "text", "text": ARRAY_ESCAPE_NOTE % shown}
      )
      return result
