"""Automate upstream Studio MCP surface checks/captures (Windows).

This wraps the manual "park settings, launch throwaway Studio, capture default,
restore settings, launch, capture overrides, stop, run tests" flow.

Safety:
- launches its own throwaway Studio place and only stops that launched instance
- never touches other Studio instances
- settings park/restore is explicit (--refresh) and always attempts restore
- read-only doctor mode makes no settings/process changes

Usage (Windows PowerShell, from repo root):
  python contract/refresh_upstream.py --check
  python contract/refresh_upstream.py --refresh --profile all
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as _dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "python" / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from contract import build_upstream  # noqa: E402
from roblox_studio_mcp.extended import instance as inst  # noqa: E402
from roblox_studio_mcp.roblox import RobloxStudio  # noqa: E402


def _windows_only() -> None:
    if os.name != "nt":
        raise SystemExit("refresh_upstream.py is Windows-only (launches Roblox Studio). Run it with Windows Python.")


def _settings_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise SystemExit("LOCALAPPDATA is not set; cannot locate ClientAppSettings.json")
    return Path(base) / "Roblox" / "ClientSettings" / "ClientAppSettings.json"


def _timestamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def _park_settings(settings: Path, state_dir: Path) -> Dict[str, Any]:
    state_path = state_dir / "settings_state.json"
    if not settings.exists():
        state = {"status": "absent", "orig": str(settings)}
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        return state
    ts = _timestamp()
    backup = settings.with_name(settings.name + ".bak-" + ts)
    parked = settings.with_name(settings.name + ".parked-" + ts)
    shutil.copy2(settings, backup)
    shutil.move(str(settings), str(parked))
    state = {
        "status": "parked",
        "orig": str(settings),
        "backup": str(backup),
        "parked": str(parked),
    }
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state


def _restore_settings(state: Dict[str, Any]) -> Dict[str, Any]:
    if state.get("status") == "absent":
        orig = Path(state["orig"])
        if orig.exists():
            return {"status": "orig-appeared", "orig": str(orig)}
        return {"status": "absent"}
    orig = Path(state["orig"])
    parked = Path(state["parked"])
    backup = Path(state["backup"])
    if orig.exists():
        return {"status": "already-present", "orig": str(orig), "parked": str(parked), "backup": str(backup)}
    if not parked.exists():
        if backup.exists():
            shutil.copy2(backup, orig)
            return {"status": "restored-from-backup", "orig": str(orig), "backup": str(backup)}
        return {"status": "missing-parked", "orig": str(orig), "parked": str(parked), "backup": str(backup)}
    shutil.copy2(parked, orig)
    return {"status": "restored", "orig": str(orig), "parked": str(parked), "backup": str(backup)}


def _run(cmd: Sequence[str], *, cwd: Optional[Path] = None, env: Optional[Dict[str, str]] = None) -> int:
    print("+", " ".join(cmd))
    proc = subprocess.run(list(cmd), cwd=str(cwd) if cwd else None, env=env)
    return proc.returncode


async def _capture_profile(profile: str) -> Dict[str, Any]:
    dump = await build_upstream.capture()
    dump["profile"] = profile
    dump_path, snapshot_path = build_upstream.profile_paths(profile)
    build_upstream.write_json(dump_path, dump)
    snapshot = build_upstream.snapshot_from(dump_path)
    build_upstream.write_json(snapshot_path, snapshot)
    return {
        "profile": profile,
        "dump_path": dump_path,
        "snapshot_path": snapshot_path,
        "tool_count": snapshot["tool_count"],
        "captured": snapshot["captured"],
        "overrides": dump.get("overrides"),
        "proxy_version": (dump.get("proxy_version") or (dump.get("server_info") or {}).get("version")),
    }


async def _stop_launched(client: RobloxStudio, studio_id: str) -> Dict[str, Any]:
    found = await inst.resolve_pid_for_studio(client, studio_id, allow_console_write=False)
    if not found.get("resolved"):
        return {"stopped": False, "studio_id": studio_id, "resolve": found}
    pid = found["pid"]
    rechecked = await inst.revalidate_pid_for_stop(pid, found)
    if not rechecked.get("ok"):
        return {"stopped": False, "studio_id": studio_id, "pid": pid, "recheck": rechecked}
    result = await asyncio.to_thread(inst.terminate_process, pid)
    return {"stopped": bool(result.get("stopped")), "studio_id": studio_id, "pid": pid, "result": result}


async def _refresh_profile(profile: str, *, timeout: float, state_dir: Path) -> Dict[str, Any]:
    settings = _settings_path()
    state: Dict[str, Any] = {"status": "not-needed"}
    place_path: Optional[str] = None
    launched: Optional[Dict[str, Any]] = None
    client: Optional[RobloxStudio] = None
    try:
        if profile == "default":
            state = _park_settings(settings, state_dir)
            print(f"[default] settings: {state['status']}")
        else:
            parked_state = state_dir / "settings_state.json"
            if parked_state.exists():
                prev = json.loads(parked_state.read_text(encoding="utf-8"))
                if prev.get("status") == "parked" and not settings.exists():
                    restored = _restore_settings(prev)
                    print(f"[overrides] settings restore: {restored['status']}")
            if not settings.exists():
                raise SystemExit(
                    "overrides profile requested but ClientAppSettings.json is absent. "
                    "Restore/create it first, or run --profile default/all."
                )

        place_path = await asyncio.to_thread(inst.make_throwaway_place)
        print(f"[{profile}] place: {place_path}")

        client = await RobloxStudio.connect(timeout=timeout)
        launched = await inst.launch_instance(place_path, studio_client=client)
        print(f"[{profile}] launch: launched={launched.get('launched')} studio_id={launched.get('studio_id')}")
        if not launched.get("launched") or not launched.get("studio_id"):
            return {"profile": profile, "ok": False, "stage": "launch", "launch": launched, "settings_state": state}

        await asyncio.sleep(2.0)
        captured = await _capture_profile(profile)
        print(f"[{profile}] captured: {captured['tool_count']} tools -> {os.path.relpath(captured['snapshot_path'], ROOT)}")
        return {"profile": profile, "ok": True, "launch": launched, "capture": captured, "settings_state": state}
    finally:
        if client is not None and launched and launched.get("studio_id"):
            try:
                stop = await _stop_launched(client, str(launched["studio_id"]))
                print(f"[{profile}] stop: {stop.get('stopped')} pid={stop.get('pid')}")
            except Exception as exc:  # noqa: BLE001
                print(f"[{profile}] stop error: {exc}")
        if client is not None:
            try:
                await client.close()
            except Exception:
                pass
        if place_path:
            try:
                removed = await asyncio.to_thread(inst.cleanup_throwaway_place, place_path)
                print(f"[{profile}] cleanup place: {removed}")
            except Exception as exc:  # noqa: BLE001
                print(f"[{profile}] cleanup place error: {exc}")
        if profile == "default":
            parked_state_path = state_dir / "settings_state.json"
            if parked_state_path.exists():
                prev = json.loads(parked_state_path.read_text(encoding="utf-8"))
                try:
                    restored = _restore_settings(prev)
                    print(f"[default] settings restore: {restored['status']}")
                except Exception as exc:  # noqa: BLE001
                    print(f"[default] settings restore error: {exc}")


async def _doctor(snapshot: Path, timeout: float) -> int:
    cmd = [sys.executable, "-m", "roblox_studio_mcp.doctor", "--snapshot", str(snapshot), "--timeout", str(timeout)]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return _run(cmd, cwd=ROOT, env=env)


def _run_tests() -> int:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    cmd = [
        sys.executable, "-m", "pytest",
        "python/tests/test_upstream_surface.py",
        "python/tests/test_upstream_flags.py",
        "python/tests/test_contract.py",
        "python/tests/test_docs_freshness.py",
        "-q",
    ]
    return _run(cmd, cwd=ROOT, env=env)


async def _run_refresh(args: argparse.Namespace) -> int:
    _windows_only()
    state_dir = Path(tempfile.mkdtemp(prefix="rsx-upstream-refresh-"))
    print(f"state dir: {state_dir}")
    profiles = ["default", "overrides"] if args.profile == "all" else [args.profile]

    results: List[Dict[str, Any]] = []
    try:
        for profile in profiles:
            results.append(await _refresh_profile(profile, timeout=args.timeout, state_dir=state_dir))
        ok = all(r.get("ok") for r in results)
        print("\n== refresh summary ==")
        for r in results:
            cap = (r.get("capture") or {})
            print(f"- {r.get('profile')}: ok={r.get('ok')} tools={cap.get('tool_count')} overrides={cap.get('overrides')} snapshot={cap.get('snapshot_path')}")

        # Flag defaults are rewritten by each Studio start (StudioAppSettings.json);
        # refresh them from the same updated build so the two snapshots stay paired.
        flags_rc = 0
        if ok:
            env = os.environ.copy()
            env["PYTHONPATH"] = str(SRC) + (
                os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
            )
            print("\n== upstream flags ==")
            flags_rc = _run(
                [sys.executable, "contract/build_upstream_flags.py", "--live"],
                cwd=ROOT,
                env=env,
            )
            ok = ok and flags_rc == 0

        test_rc = _run_tests() if args.run_tests else 0

        default_rc = overrides_rc = 0
        if args.doctor_after:
            print("\n== doctor (default snapshot) ==")
            default_rc = await _doctor(HERE / "upstream_tools.json", args.timeout)
            over = HERE / "upstream_tools_overrides.json"
            if over.exists():
                print("\n== doctor (overrides snapshot) ==")
                overrides_rc = await _doctor(over, args.timeout)

        return 0 if (ok and test_rc == 0 and default_rc == 0 and overrides_rc == 0) else 1
    finally:
        state_path = state_dir / "settings_state.json"
        if state_path.exists():
            try:
                prev = json.loads(state_path.read_text(encoding="utf-8"))
                settings = _settings_path()
                if prev.get("status") == "parked" and not settings.exists():
                    restored = _restore_settings(prev)
                    print(f"[final] settings restore: {restored['status']}")
            except Exception as exc:  # noqa: BLE001
                print(f"[final] settings restore error: {exc}")


async def _run_check(args: argparse.Namespace) -> int:
    rc_default = await _doctor(HERE / "upstream_tools.json", args.timeout)
    rc_over = 0
    over = HERE / "upstream_tools_overrides.json"
    if over.exists():
        rc_over = await _doctor(over, args.timeout)
    else:
        print("overrides snapshot not found (skipping):", over)
    return 0 if (rc_default == 0 and rc_over == 0) else 1


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="read-only doctor check (no settings/process changes)")
    mode.add_argument("--refresh", action="store_true", help="capture snapshots by launching throwaway Studios (parks/restores settings for default profile)")
    parser.add_argument("--profile", choices=["default", "overrides", "all"], default="all")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--no-tests", action="store_true", help="skip contract tests after refresh")
    parser.add_argument("--no-doctor-after", action="store_true", help="skip doctor after refresh")
    args = parser.parse_args(argv)
    args.run_tests = not args.no_tests
    args.doctor_after = not args.no_doctor_after
    if args.check:
        return asyncio.run(_run_check(args))
    return asyncio.run(_run_refresh(args))


if __name__ == "__main__":
    raise SystemExit(main())
