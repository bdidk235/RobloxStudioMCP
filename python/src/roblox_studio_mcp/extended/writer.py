"""Write-like wrapper around `multi_edit` for game-tree scripts.

Mirrors Claude Code Write semantics for game-tree scripts.  The Studio MCP's
``multi_edit`` is great for targeted string replacements, but sometimes you
just want to replace a script's *entire* body — the ``open(path, "w")``
equivalent for game scripts.  This module provides
:func:`write_script`:

* Read first: the current source is always fetched via ``script_read``
  before writing (like Write requires Read before overwriting).
* Atomic: the whole body is replaced in a single ``multi_edit`` call.
* Idempotent: re-running with identical content is a safe no-op.
* Never create implicitly: a missing script is only created when
  ``create_if_missing`` is explicitly set (like Write never creates new
  files unless asked).  Otherwise the missing-script error propagates.
* Game-tree only: ``target_path`` must start with ``"game."`` (a DataModel
  dot-path).  File-system paths are not accepted — use plain
  :func:`pathlib.Path.write_text` for that.
* Chunked: for content over the 200K ``Script.Source`` limit, uses an
  append-slice pattern (like ``ScriptEditorService:UpdateSourceAsync``)
  to build the source up incrementally.
"""

from __future__ import annotations

import re
from typing import Literal, Optional

from .errors import INVALID_ARGUMENT, ToolError, describe
from ..roblox import RobloxStudio

#: The three things a write can do, and the complete set of them.
#:
#: A ``Literal`` rather than ``str`` because callers branch on this — the
#: integration test asserts membership, and ``extensions.insert_asset_from_file``
#: puts it straight in a ``status`` field. With ``str`` a fourth status could be
#: added without any check noticing, and every such caller would silently treat
#: it as a failure. The set is closed: `write_script` has five return statements
#: and they produce exactly these three values.
WriteStatus = Literal["wrote", "unchanged", "created"]


_GAME_TREE_PREFIX = "game."

# ONE shared game-tree path validator (A3, 2026-10-09). Every caller-named
# DataModel dot-path goes through this: ``target_path`` (writer, updater),
# ``parent_path`` (insert_asset_from_file) and ``root_path``
# (script_search_and_read, script_grep). A ``startswith("game.")`` check is
# not enough — the container half is spliced RAW into generated Luau
# (``local parent = {container}``), so a ``target_path`` containing a newline
# lands caller-controlled lines as executed code in the Editor (PoC-measured:
# ``game.Workspace\\nprint("PWNED")\\n--.Evil`` executed ``print("PWNED")``).
# The regex admits only dot-separated Luau identifiers, so anything with
# whitespace or a newline is refused outright, with the received value in
# the error. INVALID_ARGUMENT throughout, matching the existing vocabulary.
_GAME_TREE_PATH_RE = re.compile(r"\Agame(\.[A-Za-z_][A-Za-z0-9_]*)+\Z")


def validate_game_tree_path(path: str, *, field: str) -> str:
    """Refuse anything that is not a ``game``-rooted dot-path of identifiers.

    Args:
        path: The caller-supplied DataModel path. Not trusted.
        field: The argument name for the error (``target_path``,
            ``parent_path`` or ``root_path``).

    Returns:
        ``path`` unchanged, when it matches.

    Raises:
        ToolError: ``INVALID_ARGUMENT`` carrying the received value, when
            ``path`` is not a string or does not match.
    """
    if not isinstance(path, str) or not _GAME_TREE_PATH_RE.match(path):
        raise ToolError(
            INVALID_ARGUMENT,
            f"{field} must be a game-tree path like "
            f"'game.ServerScriptService.MyScript'; got {describe(path)}.",
        )
    return path

# Roblox engine hard limit on Script.Source (and any string property).
# Beyond this, direct assignment fails; use the append-slice pattern instead.
_STRING_PROPERTY_SIZE_LIMIT = 200_000

_VALID_SCRIPT_CLASSES = frozenset({"Script", "LocalScript", "ModuleScript"})

# ``script_read`` prefixes each line as ``<line-number>→<content>`` (e.g. ``12→print(1)``).
# Only strip that leading pattern so a literal ``→`` inside the source survives.
_LINE_PREFIX_RE = re.compile(r"^\s*\d+\s*→")

# Heuristic substrings indicating script_read failed because the script is missing
# (vs. a connection/permission failure that must not be masked as "missing").
#
# Every entry must be a phrase that only appears in a *lookup* failure. Bare
# "nil" and "unknown" used to be here and were measured misclassifying **5 of 7**
# unrelated Studio errors as "missing" - including "attempt to index nil", which
# is the single most common Luau error there is. Under `create_if_missing` that
# turns a bug in the caller's own script into a silently created blank one,
# reported "created", which is worse than the failure it replaced.
_MISSING_HINTS = (
    "not found",
    "not exist",
    "no such",
    "could not find",
    "couldn't find",
    "does not exist",
    "doesn't exist",
    "is missing",
)

_MAX_CHUNKED_RETRIES = 5


def _strip_line_prefixes(text: str) -> str:
    """Remove ``LINE_NUMBER→`` prefixes returned by ``script_read``.

    Split on ``"\\n"`` rather than ``splitlines()``: ``splitlines`` discards a
    trailing newline, and this result is written back to the script, so a body
    ending in a newline came back one byte shorter on every edit.
    """
    return "\n".join(_LINE_PREFIX_RE.sub("", line, count=1) for line in text.split("\n"))


def _validate_class_name(className: str) -> str:
    if className not in _VALID_SCRIPT_CLASSES:
        raise ToolError(
            INVALID_ARGUMENT,
            f"className must be one of {describe(sorted(_VALID_SCRIPT_CLASSES))}; "
            f"got {describe(className)}.",
        )
    return className


def _pick_bracket_level(*parts: str, start: int = 10) -> int:
    """Pick a ``[===[...]===]`` level whose closer appears in none of ``parts``.

    Long-bracket strings are raw — no escapes needed — so we just bump the
    ``=`` count until ``]===]`` can't collide with the payload.
    """
    level = start
    while True:
        closer = f"]{'=' * level}]"
        if any(closer in p for p in parts):
            level += 1
            continue
        return level


def _normalize_luau_newlines(value: str) -> str:
    """Normalize CRLF/CR to LF before embedding as Luau long-bracket text.

    Luau long strings normalize line endings to LF, which would silently mutate
    CRLF payloads. Normalize first so source round-trips predictably.
    """
    return value.replace("\r\n", "\n").replace("\r", "\n")


def _lua_long_bracket(value: str, level: int) -> str:
    """Wrap ``value`` as a raw Lua long-bracket string (no escapes needed).

    A leading newline is guarded: Lua skips the first character of a
    long-bracket string when it is a newline, so values starting with
    ``"\n"``/``"\r"`` get one extra newline that Lua consumes, preserving
    the payload exactly. This matters for chunked slices, which may start
    anywhere — including right after a newline.
    """
    value = _normalize_luau_newlines(value)
    eq = "=" * level
    guard = "\n" if value.startswith(("\n", "\r")) else ""
    return f"[{eq}[{guard}{value}]{eq}]"


def _is_missing_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(hint in msg for hint in _MISSING_HINTS)


def _split_target(target_path: str) -> tuple[str, str]:
    # Validated first: the container half is spliced raw into generated Luau,
    # so this must only ever yield identifier segments, never newlines.
    validate_game_tree_path(target_path, field="target_path")
    parts = target_path.split(".")
    if len(parts) < 2:  # Unreachable under the regex; kept as a backstop.
        raise ToolError(
            INVALID_ARGUMENT,
            f"target_path must be a DataModel dot-path like "
            f"'game.ServerScriptService.MyScript'; got {describe(target_path)}.",
        )
    return ".".join(parts[:-1]), parts[-1]


def _build_chunked_lua(
    container: str,
    name: str,
    className: str,
    slices: list[str],
    level: int,
) -> str:
    """Build the Lua script for chunked writing with given bracket level.

    Slices are embedded as raw long-bracket strings — no escapes needed.
    ``name`` uses the same raw form so quotes/backslashes can't break it.
    """
    slice_entries = [_lua_long_bracket(s, level) for s in slices]
    slices_table = "{" + ",".join(slice_entries) + "}"
    name_lit = _lua_long_bracket(name, level)
    return (
        f'local slices = {slices_table}\n'
        f'local ss = game:GetService("ScriptEditorService")\n'
        f'local target = {container}:FindFirstChild({name_lit})\n'
        f'if not target then\n'
        f'    target = Instance.new("{className}")\n'
        f'    target.Name = {name_lit}\n'
        f'    target.Parent = {container}\n'
        f'    target.Source = ""\n'
        f'end\n'
        f'for i = 1, #slices do\n'
        f'    local slice = slices[i]\n'
        # Capture the index: UpdateSourceAsync callbacks may run after the
        # loop finishes, when shared `i` would read as #slices + 1 for all
        # of them (appending instead of replacing on slice 1).
        f'    local idx = i\n'
        f'    ss:UpdateSourceAsync(target, function(old)\n'
        f'        if idx == 1 then\n'
        f'            return slice\n'
        f'        else\n'
        f'            return old .. slice\n'
        f'        end\n'
        f'    end)\n'
        f'end\n'
    )


def _utf8_chunks(content: str, limit: int = _STRING_PROPERTY_SIZE_LIMIT) -> list[str]:
    """Split by UTF-8 byte size without breaking codepoints.

    Roblox limits Script.Source by bytes/chars in engine terms; Python len()
    counts codepoints, so multibyte text can bypass the threshold/slices.
    """
    if limit < 1:
        limit = 1
    slices: list[str] = []
    buf: list[str] = []
    size = 0
    for ch in content:
        b = len(ch.encode("utf-8"))
        if buf and size + b > limit:
            slices.append("".join(buf))
            buf = [ch]
            size = b
        else:
            buf.append(ch)
            size += b
    if buf:
        slices.append("".join(buf))
    return slices or [""]


def _needs_chunked_write(content: str) -> bool:
    # Use UTF-8 byte length; codepoint length can undercount multibyte content.
    return len(content.encode("utf-8")) > _STRING_PROPERTY_SIZE_LIMIT


async def _chunked_write(
    studio: RobloxStudio,
    target_path: str,
    content: str,
    *,
    className: str = "Script",
) -> None:
    """Write content >200K via a single execute_luau with slice loop.

    Uses ``ScriptEditorService:UpdateSourceAsync`` inside Studio in a loop,
    passing each 200K slice individually.  Studio handles the accumulation
    internally and bypasses the 200K Source assignment limit.
    """
    slices = _utf8_chunks(content, _STRING_PROPERTY_SIZE_LIMIT)

    if not slices:
        return

    _validate_class_name(className)
    container, name = _split_target(target_path)

    # Pick a collision-free level upfront (raw long-brackets need no escapes);
    # keep the parse-retry as a safety net for exotic Studio parsing quirks.
    level = _pick_bracket_level(name, *slices)
    for attempt in range(_MAX_CHUNKED_RETRIES + 1):
        lua_script = _build_chunked_lua(
            container, name, className, slices, level
        )
        try:
            await studio.execute_luau(lua_script, datamodel_type="Edit")
            return
        except Exception as exc:
            if "parse" in str(exc).lower() and attempt < _MAX_CHUNKED_RETRIES:
                level += 1
                continue
            raise
    # Deliberately left a bare RuntimeError, and so deliberately left
    # classifying as UNKNOWN: this is our own encoder failing to escape the
    # caller's content, not a bad argument and not the engine refusing.
    # UNKNOWN is the honest code for "we do not know what went wrong", and
    # pinning it to INVALID_ARGUMENT would tell the caller to edit the request
    # when the request was fine.
    raise RuntimeError("Chunked write failed: Lua long-bracket collision persists.")


async def write_script(
    studio: RobloxStudio,
    target_path: str,
    content: str,
    *,
    className: Optional[str] = None,
    create_if_missing: bool = False,
    return_string: bool = False,
) -> WriteStatus:
    """Atomically replace a script's contents with Claude Code ``Write`` semantics.

    Reads the current source first; returns ``"unchanged"`` without writing
    when the content is already identical.  Creates the script only when
    ``create_if_missing`` is true.

    Returns a status message: ``"wrote"``, ``"unchanged"``, or ``"created"``.

    Parameters
    ----------
    studio
        An initialised :class:`RobloxStudio` instance.
    target_path
        A DataModel dot-path (must start with ``"game."``, e.g.
        ``"game.ServerScriptService.MyScript"``).
    content
        The new full text of the script.
    className
        When *create_if_missing* is true and the script doesn't exist, the
        Roblox class to use (e.g. ``"Script"``, ``"LocalScript"``,
        ``"ModuleScript"``).  Defaults to ``"Script"``.
    create_if_missing
        If true and the game-tree script doesn't exist, create it first.
    return_string
        If true, wrap ``content`` as ``return "<content>"`` and force
        ``className`` to ``"ModuleScript"`` so callers can ``require`` it.
    """
    content = _normalize_luau_newlines(content)

    if return_string:
        className = "ModuleScript"
        # Raw long-bracket return — no escapes needed.
        level = _pick_bracket_level(content)
        content = f"return {_lua_long_bracket(content, level)}"

    validate_game_tree_path(target_path, field="target_path")

    className = _validate_class_name(className or "Script")

    try:
        result = await studio.script_read(target_path)
        current_source = _strip_line_prefixes(result.text())
    except Exception as exc:
        if not create_if_missing:
            raise
        # Don't mask connection/permission failures as "missing".
        if not _is_missing_error(exc):
            raise
        container, name = _split_target(target_path)

        if _needs_chunked_write(content):
            # Chunked write creates the script if missing inside one Studio script.
            # Avoid a separate empty-create call: if chunking fails, a pre-created
            # empty script would be left behind and later retries would report "wrote".
            await _chunked_write(studio, target_path, content, className=className)
            return "created"

        # Small create: raw long-brackets for both Name and Source — no escapes needed.
        level = _pick_bracket_level(name, content)
        name_lit = _lua_long_bracket(name, level)
        source_lit = _lua_long_bracket(content, level)
        await studio.execute_luau(
            (
                f"local parent = {container}\n"
                f'local newScript = Instance.new("{className}")\n'
                f"newScript.Name = {name_lit}\n"
                f"newScript.Source = {source_lit}\n"
                f"newScript.Parent = parent\n"
            ),
            datamodel_type="Edit",
        )
        return "created"

    if current_source == content:
        return "unchanged"

    if len(content) > _STRING_PROPERTY_SIZE_LIMIT:
        await _chunked_write(studio, target_path, content, className=className)
        return "wrote"

    await studio.call(
        "multi_edit",
        {
            "file_path": target_path,
            "datamodel_type": "Edit",
            "edits": [{"old_string": current_source, "new_string": content}],
        },
    )
    return "wrote"
