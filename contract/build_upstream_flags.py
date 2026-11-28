"""The upstream build-flag surface, generated from Studio's recorded settings.

Why a snapshot of flags at all
------------------------------
`contract/upstream_tools.json` pins what the Studio MCP proxy *relays*. It
cannot say why a tool is missing: the catalog is flag-driven, so a tool can be
absent because the build defines its flag and defaults it **off**, without the
relayed surface ever disagreeing with anything this repo sees. Defining a flag
and defaulting it off are different facts, and only the second one hides a
tool.

So this file records the second fact: for the flags that name a tool surface,
what the build defines them as. `default: false` = defined and hidden;
`default: true` = defined and present unless something else hides it.

Source: ``StudioAppSettings.json``, and deliberately not ``ClientAppSettings.json``
------------------------------------------------------------------------------
Studio rewrites ``%LOCALAPPDATA%\\Roblox\\ClientSettings\\StudioAppSettings.json``
on each start; it holds the flag values Studio records as this build's defaults.
``ClientAppSettings.json`` is the local override file - this machine's choices -
and mixing it in would make the snapshot a description of one box rather than of
what Studio records. Measured 2026-11-16: the two disagree, in the direction of
the recorded default (``FFlagAssistantCapturePluginGuiTool`` is ``False`` in the
settings file and ``true`` in the local override), which is what makes the
settings file usable as an upstream record.

The trap that shapes this builder
---------------------------------
Every value in that file is a **string** - ``"True"``, ``"false"``, ``"180"`` -
so a filter written as ``value is False`` reports zero default-off flags and
looks like a clean result. The type has to come from the flag-name prefix
(``FFlag``/``DFFlag`` bool, ``FInt`` int, ``FString``/``FLog`` str) and the
value has to be parsed, not compared. A value that does not parse is recorded
as ``type: "unparsed"`` with the raw text, rather than dropped or guessed.

Scope, and what it cannot see
-----------------------------
Flags whose name mentions ``assistant`` or ``mcp`` (case-insensitive), which is
the namespace the Assistant plugin's flags live in. Name matching over-captures
badly - most of these flags gate UI, not tools - and it is used here because it
is the cheap side to be wrong on: over-capturing costs bytes, while a
hand-curated list misses the flag that hides the next tool.

Three things it cannot see, measured rather than assumed:

* **The flag does not name a tool.** This file proves a flag is *recorded* and
  what it *defaults to*; it does not say which tool that flag gates. That
  mapping is only observable by flipping a flag and diffing ``tools/list``.
* **The settings file is not every flag the client reads.** It is what Studio
  records, not a symbol table: ``FFlagAssistantMultiPlayerAgents`` is read by
  the Assistant plugin's own flag table and appears in no entry here, and none
  of the tool-list settings named elsewhere (``AssistantModeToolsAllowlist``,
  ``SubagentOnlyTools``, ``MultiPlayerTestTools``,
  ``AssistantDisabledToolsKey``) appear at all, while a sibling of exactly that
  shape (``FStringAssistantJobRunTools``) does. So absence here means "Studio
  did not record it", never "it is not a flag".
* **Beta features are per account, and are neither flags nor this file.** The
  dialog enables a feature for the Roblox account; the same build shows different
  sets (2026-11-24: this account has *Animation Generation in Assistant* and
  *Playtest Agent* on, while an account that has never opened a place has the
  first on and the second off).
  What *is* recorded here are the feature's rollout flags
  (``FFlagAnimationGenerationInAssistantBetaFeature2``,
  ``FIntAnimationGenerationInAssistantBetaFeatureRolloutPercent``), never the
  choice. Read the relay cell before reaching for a beta as an explanation: the
  two tools this dialog names are offered by a recorded flag
  (``generate_animation``) and withheld outright (``look`` is ``never``).

Neither does it name the build: the settings file carries no version key, so
``source_modified`` is the only handle on which file version was read.

Names are recorded exactly as written, suffixes included. A flag the build
defines as ``FFlagAssistantAvatarAutoSetupTool5`` is a different name from
``FFlagAssistantAvatarAutoSetupTool``, and a later build may add, drop or
renumber the suffix. Lookups are exact; near-misses are not merged.

Refresh
-------
After a Studio update, or when a flag appears to have moved::

    python contract/build_upstream_flags.py --live

or, offline from the checked-in capture (what the test does)::

    python contract/build_upstream_flags.py --from contract/upstream_flags_dump.json

To ask what this snapshot says about one flag::

    python contract/build_upstream_flags.py --search AssistantCapture
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SNAPSHOT_PATH = os.path.join(HERE, "upstream_flags.json")
DUMP = os.path.join(HERE, "upstream_flags_dump.json")

#: Distinct from ``proxied_upstream``: these values are not relayed by the
#: MCP proxy, they are the Studio client's own build defaults.
TRUST = "upstream_defaults"

#: Two sources in one sentence on purpose - the file that is read, and the one
#: that must never be, because the second is this machine's overrides.
SOURCE = (
    "StudioAppSettings.json (build flag defaults, rewritten by Studio on each "
    "start); ClientAppSettings.json is the local override file and is not read"
)

#: Reported verbatim in the snapshot so the scope of the file is auditable
#: against the count it was drawn from.
SCOPE = "flags whose name mentions assistant or mcp (case-insensitive)"

SCOPE_PATTERN = re.compile(r"assistant|mcp", re.IGNORECASE)

#: Sorted longest first, so a prefix that is a prefix of another can never be
#: shadowed by the shorter one - the way ``FFlag`` would shadow a ``SFFlag``-style
#: name if the table were written in the order someone happened to think of.
PREFIX_TYPES: Tuple[Tuple[str, str], ...] = tuple(
    sorted(
        (
            ("DFString", "str"),
            ("FString", "str"),
            ("DFDouble", "float"),
            ("FDouble", "float"),
            ("DFFlag", "bool"),
            ("SFFlag", "bool"),
            ("FFlag", "bool"),
            ("DFInt", "int"),
            ("FInt", "int"),
            ("DFLog", "str"),
            ("FLog", "str"),
        ),
        key=lambda pair: -len(pair[0]),
    )
)

_COMMENT = (
    "The upstream build-flag surface: what Studio records as this build's flag "
    "defaults, for flags whose name mentions assistant or mcp. Trust label: "
    "upstream_defaults - Roblox Studio's, not this repo's, and not relayed "
    "through the proxy. Source is StudioAppSettings.json, never the local "
    "override file ClientAppSettings.json. Values are typed from the flag-name "
    "prefix; the settings file stores them all as strings. Two limits: a flag "
    "here does not name the tool it gates (only observable by flipping it and "
    "diffing tools/list), and the settings file is what Studio records rather "
    "than every flag the client reads, so absence is not proof a flag does not "
    "exist. Generated file; do not hand-edit. Refresh with "
    "`python contract/build_upstream_flags.py --live`."
)


def _today() -> str:
    return datetime.date.today().isoformat()


def _modified(path: str) -> str:
    """When the read file was last written, in UTC - the only provenance the
    settings file offers, since it carries no build identifier."""
    stamp = datetime.datetime.fromtimestamp(
        os.path.getmtime(path), datetime.timezone.utc
    )
    return stamp.isoformat(timespec="seconds")


def default_settings_path() -> Optional[str]:
    """``%LOCALAPPDATA%\\Roblox\\ClientSettings\\StudioAppSettings.json``, or
    ``None`` when ``LOCALAPPDATA`` is not set (a non-Windows shell)."""
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        return None
    return os.path.join(base, "Roblox", "ClientSettings", "StudioAppSettings.json")


def flag_type(name: str) -> Optional[str]:
    """The type a flag's prefix declares, or ``None`` for an unprefixed name.

    Unprefixed names exist in the settings file (``EnableAssistantScreenCapture2``),
    so "no prefix" is a real answer, not a malformed name.
    """
    for prefix, kind in PREFIX_TYPES:
        if name.startswith(prefix):
            return kind
    return None


def _parse_bool(text: str) -> Optional[bool]:
    # A bool flag can carry a rollout suffix: "true;189707" appears in this
    # build. The segment before the semicolon is the value.
    head = text.split(";", 1)[0].strip().lower()
    if head == "true":
        return True
    if head == "false":
        return False
    return None


def normalise(name: str, raw: Any) -> Dict[str, Any]:
    """One flag as the snapshot records it: ``{"type", "default"}``.

    ``raw`` is a string in every capture so far, but a real bool or number is
    accepted rather than stringified and re-parsed - the file is Studio's and
    its representation is not ours to assume.
    """
    if isinstance(raw, bool):
        return {"type": "bool", "default": raw}
    if isinstance(raw, int):
        return {"type": "int", "default": raw}
    if isinstance(raw, float):
        return {"type": "float", "default": raw}
    if not isinstance(raw, str):
        return {"type": "unparsed", "default": raw}

    text = raw.strip()
    kind = flag_type(name)
    if kind is None:
        # No prefix to tell the type, so the value decides. Recorded as the
        # value's own type: the alternative is calling every unprefixed name a
        # string, which would hide a default-off bool.
        parsed = _parse_bool(text)
        if parsed is not None:
            return {"type": "bool", "default": parsed}
        try:
            return {"type": "int", "default": int(text)}
        except ValueError:
            return {"type": "str", "default": text}

    if kind == "bool":
        parsed = _parse_bool(text)
        if parsed is None:
            return {"type": "unparsed", "default": text}
        return {"type": "bool", "default": parsed}
    if kind == "int":
        try:
            return {"type": "int", "default": int(text)}
        except ValueError:
            return {"type": "unparsed", "default": text}
    if kind == "float":
        try:
            return {"type": "float", "default": float(text)}
        except ValueError:
            return {"type": "unparsed", "default": text}
    return {"type": "str", "default": text}


def capture(settings_path: str) -> Dict[str, Any]:
    """Read the settings file and keep the in-scope flags, values as written."""
    with open(settings_path, encoding="utf-8") as handle:
        settings = json.load(handle)
    if not isinstance(settings, dict):
        raise SystemExit(
            "%s is not a flat settings object - refusing to guess at its shape"
            % settings_path
        )
    values = {
        name: settings[name] for name in sorted(settings) if SCOPE_PATTERN.search(name)
    }
    return {
        "captured": _today(),
        "source": "StudioAppSettings.json",
        "source_path": "%LOCALAPPDATA%\\Roblox\\ClientSettings\\StudioAppSettings.json",
        "source_modified": _modified(settings_path),
        "source_total": len(settings),
        "scope": SCOPE,
        "values": values,
    }


def build_flag_snapshot(dump: Mapping[str, Any]) -> Dict[str, Any]:
    """The normalised snapshot, a pure function of the capture."""
    values = dump.get("values") or {}
    flags = {name: normalise(name, raw) for name, raw in sorted(values.items())}
    return {
        "_comment": _COMMENT,
        "trust": TRUST,
        "captured": dump.get("captured"),
        "source": SOURCE,
        "source_modified": dump.get("source_modified"),
        "source_total": dump.get("source_total"),
        "scope": dump.get("scope") or SCOPE,
        "flag_count": len(flags),
        "flags": flags,
    }


def write_json(path: str, payload: Mapping[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=False)
        handle.write("\n")


def search(pattern: str, snapshot_path: str = SNAPSHOT_PATH) -> int:
    """Print the snapshot's entries matching ``pattern``, and the count."""
    with open(snapshot_path, encoding="utf-8") as handle:
        snapshot = json.load(handle)
    matcher = re.compile(pattern, re.IGNORECASE)
    hits = [
        (name, entry)
        for name, entry in snapshot["flags"].items()
        if matcher.search(name)
    ]
    for name, entry in hits:
        print("%-52s %-6s %s" % (name, entry["type"], entry["default"]))
    print("%d of %d flags match %r" % (len(hits), snapshot["flag_count"], pattern))
    return 0 if hits else 1


def main(argv: Optional[List[str]] = None) -> int:  # noqa: ANN401 - argparse passthrough
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    target = parser.add_mutually_exclusive_group()
    target.add_argument(
        "--live",
        action="store_true",
        help="read Studio's recorded build defaults and capture a fresh dump",
    )
    target.add_argument(
        "--from",
        dest="from_path",
        default=None,
        metavar="DUMP",
        help="rebuild the snapshot from an existing capture "
        "(default: the checked-in contract/upstream_flags_dump.json)",
    )
    target.add_argument(
        "--search",
        default=None,
        metavar="PATTERN",
        help="print matching flags from the committed snapshot and exit",
    )
    parser.add_argument(
        "--settings",
        default=None,
        metavar="PATH",
        help="StudioAppSettings.json to read with --live (default: "
        "%%LOCALAPPDATA%%\\Roblox\\ClientSettings\\StudioAppSettings.json)",
    )
    parser.add_argument(
        "--dump",
        default=DUMP,
        help="where a live capture is written (default: contract/upstream_flags_dump.json)",
    )
    args = parser.parse_args(argv)

    if args.search:
        return search(args.search)

    if args.live:
        settings_path = args.settings or default_settings_path()
        if not settings_path:
            print(
                "LOCALAPPDATA is not set, so there is no default settings path: "
                "pass --settings PATH (a Windows shell has it set)",
                file=sys.stderr,
            )
            return 2
        if not os.path.exists(settings_path):
            print("no settings file at %s" % settings_path, file=sys.stderr)
            return 2
        dump = capture(settings_path)
        write_json(args.dump, dump)
        print(
            "captured %d of %d flags -> %s"
            % (len(dump["values"]), dump["source_total"], os.path.relpath(args.dump, ROOT))
        )
    else:
        dump_path = args.from_path or DUMP
        if not os.path.exists(dump_path):
            print(
                "no capture at %s: run `python contract/build_upstream_flags.py "
                "--live` on a Windows shell, or pass --from PATH" % dump_path,
                file=sys.stderr,
            )
            return 2
        with open(dump_path, encoding="utf-8") as handle:
            dump = json.load(handle)
        print("rebuilt from %s" % os.path.relpath(dump_path, ROOT))

    snapshot = build_flag_snapshot(dump)
    write_json(SNAPSHOT_PATH, snapshot)
    off = sum(
        1
        for entry in snapshot["flags"].values()
        if entry["type"] == "bool" and entry["default"] is False
    )
    print(
        "wrote %s: %d flags, %d default off (trust: %s)"
        % (
            os.path.relpath(SNAPSHOT_PATH, ROOT),
            snapshot["flag_count"],
            off,
            snapshot["trust"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
