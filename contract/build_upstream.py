"""The upstream tool surface, generated from a live ``tools/list`` capture.

Why a generated file rather than a hand-written list
----------------------------------------------------
`docs/catalog.js` hand-carries the upstream tools for the docs site, and on
2026-10-08 it matched a live ``tools/list`` exactly - unasserted, by luck. The
same "believed, not enforced" failure `contract/build_contract.py` was written
for, on the half of the tool surface nobody owns: a Studio update that renames
or drops a relayed tool reaches users as a runtime failure, never as a red
build.

So the upstream surface lives here, generated from a capture, and the suite
pins it (`python/tests/test_upstream_surface.py`). Two files, written together
by a live run:

* ``contract/upstream_live_dump.json`` - the raw capture, so regeneration is a
  pure function of checked-in inputs. This is what
  ``test_contract.py::RegenerationReproducesTheCommittedContract`` needed and
  lacked: without the raw dump, the snapshot's own inputs are unpinned and the
  generator can disagree with the file it ships.
* ``contract/upstream_tools.json`` - the normalised snapshot the doctor and
  the tests compare against.

Refresh
-------
After a Studio update, or any time the doctor reports drift::

    python contract/build_upstream.py --live

This launches the Studio MCP proxy (read-only: ``tools/list`` and the
handshake, nothing else), captures the list, and writes both files. The diff
in the commit is the contract report, exactly as for ``tools.json``.

Two surfaces, two pairs of files
--------------------------------
A local ``ClientAppSettings.json`` can enable tools the default build hides -
measured 2026-11-24: 49 raw from the proxy with it, 41 from a default-flag
Studio (39 earlier the same day, before `list_plugin_actions` and `open_plugin`
appeared - see the second 2026-11-24 section in `docs/EVIDENCE.md`). So ``--profile default`` writes ``upstream_tools.json`` (the pin the
doctor grades) and ``--profile overrides`` writes
``upstream_tools_overrides.json`` (this machine's surface, never graded as
Studio's, and its ``_comment`` says so). The overrides pair is gitignored: it
describes one box's flags and does not belong in the project's contract. The
profile is inferred from the override file and a contradiction is refused
before the proxy is touched, because a mislabelled capture is a silent one.
This is a **Windows-side** command - it launches the proxy through
``cmd.exe``::

    python contract/build_upstream.py --live --profile default
    python contract/build_upstream.py --live --profile overrides

Offline, either snapshot can be rebuilt from its dump (what the test does)::

    python contract/build_upstream.py --from contract/upstream_live_dump.json

The two surfaces are graded separately on purpose: this one is owned by Roblox
Studio, so a live list may differ legitimately (additive tools, reworded
descriptions, a flaky uplink). The grading policy is
``roblox_studio_mcp.upstream.compare_snapshot`` - one implementation, shared
with the doctor and the tests.

**A Studio has to be attached, and the tool cannot check that for you.**
Measured 2026-11-24: a freshly spawned proxy with no Studio connected answers
`tools/list` with its **whole 49-tool catalog** - the same list as
`%LOCALAPPDATA%\\Roblox\\StudioMCP\\tools-cache.json` - while a default-flag
Studio relays 41. So `--live` from a shell where Studio is not open writes the
unfiltered catalog and labels it `profile: default`, which is wrong and looks
exactly like a correct capture. Launch a Studio first, with the override file
parked for the default profile.

Quick operator flow (Windows PowerShell, read-only check first)::

    cd /d <repo>
    set PYTHONPATH=<repo>\\python\\src
    python -m roblox_studio_mcp.doctor --timeout 30
    # or: powershell -ExecutionPolicy Bypass -File contract\\check_upstream.ps1

If the live box has ClientAppSettings overrides, default-profile capture is a two-step
swap (backup+park settings, restart test Studio, capture default, restore, restart,
capture overrides). The script/report only; it never moves settings.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
#: Two surfaces, captured separately and never written to the same file. A
#: local override file can enable tools the default build hides - measured
#: 2026-11-24: 49 raw from the proxy with it, 41 without - so one
#: "live" snapshot would silently be one or the other. `default` is the pin the
#: doctor grades;
#: `overrides` records this machine's surface and is never graded as Studio's.
PROFILES: Dict[str, Dict[str, str]] = {
    "default": {
        "dump": "upstream_live_dump.json",
        "snapshot": "upstream_tools.json",
    },
    "overrides": {
        "dump": "upstream_live_dump_overrides.json",
        "snapshot": "upstream_tools_overrides.json",
    },
}

SNAPSHOT_PATH = os.path.join(HERE, PROFILES["default"]["snapshot"])
DUMP = os.path.join(HERE, PROFILES["default"]["dump"])

sys.path.insert(0, os.path.join(ROOT, "python", "src"))

from roblox_studio_mcp.upstream import build_snapshot  # noqa: E402


def _today() -> str:
    import datetime

    return datetime.date.today().isoformat()


def profile_paths(profile: str) -> Tuple[str, str]:
    """The ``(dump, snapshot)`` pair a profile writes, absolute."""
    entry = PROFILES[profile]
    return os.path.join(HERE, entry["dump"]), os.path.join(HERE, entry["snapshot"])


def resolve_profile(requested: Optional[str], state: str) -> str:
    """Which surface a run is capturing, refusing a contradiction.

    ``state`` is :func:`overrides_state` - ``present``, ``absent`` or
    ``unknown``. The failure this guards is silent in both directions: tagging
    a default capture as the overrides one, or the reverse, on a file the suite
    and the doctor then treat as authoritative.
    """
    inferred = {"absent": "default", "present": "overrides"}.get(state)
    if requested and inferred and requested != inferred:
        raise SystemExit(
            "profile %r contradicts this machine: ClientAppSettings.json is "
            "%s, so the surface here is %r. Move the file aside, or pass the "
            "profile that matches." % (requested, state, inferred)
        )
    if requested:
        return requested
    if inferred:
        return inferred
    raise SystemExit(
        "cannot tell which surface to capture: LOCALAPPDATA is unset, so the "
        "override file state is unknown. Pass --profile default or --profile "
        "overrides."
    )


def overrides_state() -> str:
    """Whether this machine's local flag overrides were active at capture time.

    ``ClientAppSettings.json`` is the override file, and an override can enable
    a tool the default build hides - so a catalog captured with it present is
    this box's surface, not what Studio ships. Recorded rather than assumed:
    "present", "absent", or "unknown" when LOCALAPPDATA is not set.
    """
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        return "unknown"
    path = os.path.join(base, "Roblox", "ClientSettings", "ClientAppSettings.json")
    return "present" if os.path.exists(path) else "absent"


def proxy_version() -> Optional[str]:
    """The proxy binary's own version line, e.g. ``StudioMCP 1.0.0 (1bee6fb)``.

    The MCP handshake reports ``{"name": "RobloxStudio", "version": "1.0.0"}``
    and no build id, so a snapshot pinned from it cannot say which proxy
    answered. ``mcp.bat -V`` can, and costs one short-lived process that never
    touches a Studio. Best effort: a shell that cannot run it records ``None``
    rather than failing the capture.
    """
    import subprocess

    from roblox_studio_mcp.roblox import default_args, default_command

    command = " ".join([default_command()] + default_args()) + " -V"
    try:
        out = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
    except Exception:
        return None
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    return lines[-1] if lines else None


async def capture() -> Dict[str, Any]:
    """Connect through the Studio MCP proxy and capture ``tools/list``.

    Read-only by construction: the handshake and one ``tools/list``. No tool
    call touches the DataModel, so this cannot reach a place file or a team
    create. ``singleton=False`` so the connection is this process's own and is
    closed again (the process-wide singleton would outlive the run).
    """
    from roblox_studio_mcp.client import MCPClient
    from roblox_studio_mcp.roblox import default_args, default_command, default_shell

    client = MCPClient(default_command(), default_args(), shell=default_shell())
    try:
        await client.connect()
        result = await client.request("tools/list", {})
        return {
            "captured": _today(),
            "source": (
                "live tools/list through the StudioMCP proxy "
                "(%s)" % " ".join([default_command()] + default_args())
            ),
            "overrides": overrides_state(),
            "proxy_version": proxy_version(),
            "server_info": dict(client.server_info),
            "tools": list(result.get("tools") or []),
        }
    finally:
        await client.close()


def write_json(path: str, payload: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=False)
        handle.write("\n")


def snapshot_from(dump_path: str) -> Dict[str, Any]:
    with open(dump_path, encoding="utf-8") as handle:
        return build_snapshot(json.load(handle))


def main(argv: Optional[List[str]] = None) -> int:  # noqa: ANN401 - argparse passthrough
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    target = parser.add_mutually_exclusive_group()
    target.add_argument(
        "--live",
        action="store_true",
        help="connect through the Studio MCP proxy and capture a fresh dump",
    )
    target.add_argument(
        "--from",
        dest="from_path",
        default=None,
        metavar="DUMP",
        help="rebuild the snapshot from an existing dump file "
        "(default: the checked-in contract/upstream_live_dump.json)",
    )
    parser.add_argument(
        "--profile",
        choices=sorted(PROFILES),
        default=None,
        help="which surface this run is: default (no ClientAppSettings.json) "
        "or overrides (this machine's flags on). Inferred from the override "
        "file when omitted; a profile that contradicts the machine is refused.",
    )
    parser.add_argument(
        "--dump",
        default=None,
        help="where a live capture is written "
        "(default: the profile's own dump path)",
    )
    args = parser.parse_args(argv)

    if args.live:
        # Resolved before capturing, so a contradictory run fails without
        # spending a Studio round trip or writing a mislabelled file.
        profile = resolve_profile(args.profile, overrides_state())
        dump_path, snapshot_path = profile_paths(profile)
        dump_path = args.dump or dump_path
        dump = asyncio.run(capture())
        # The profile is what the run *intended*; `overrides` is what the machine
        # could verify. A shell without LOCALAPPDATA records `unknown` even when
        # the file was demonstrably absent, so the intent has to be written down
        # or the artifact cannot tell the two apart.
        dump["profile"] = profile
        write_json(dump_path, dump)
        print(
            "captured %d tools (%s surface, overrides %s) -> %s"
            % (
                len(dump.get("tools") or []),
                profile,
                dump.get("overrides"),
                os.path.relpath(dump_path, ROOT),
            )
        )
        snapshot = build_snapshot(dump)
    else:
        profile = args.profile or "default"
        dump_path, snapshot_path = profile_paths(profile)
        dump_path = args.from_path or dump_path
        if not os.path.exists(dump_path):
            print(
                "no dump at %s: run `python contract/build_upstream.py --live` "
                "with a Studio attached, or pass --from PATH" % dump_path,
                file=sys.stderr,
            )
            return 2
        with open(dump_path, encoding="utf-8") as handle:
            snapshot = build_snapshot(json.load(handle))
        print("rebuilt from %s" % os.path.relpath(dump_path, ROOT))

    write_json(snapshot_path, snapshot)
    print(
        "wrote %s: %d tools (trust: %s)"
        % (os.path.relpath(snapshot_path, ROOT), snapshot["tool_count"], snapshot["trust"])
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
