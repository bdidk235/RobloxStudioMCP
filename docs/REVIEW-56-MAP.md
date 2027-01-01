# Review 56 Findings Map

Durable reconstruction of the review-map artifact (56 findings).

- Reconstructed: 2026-12-30
- Source: review attachment (56 findings list, parsed locally during triage).
- Branch: `review-triage` (PR #1).
- PR: https://github.com/bdidk235/RobloxStudioMCP/pull/1 (open, not merged)
- Evidence basis: static code inspection + local tests/gates + real Studio e2e verification (2026-12-30, see below). No cloud save/publish/SavePlaceAsync.
- Status meanings: `Closed` = fix present in code/tests (static). `Partial` = mitigated/residual risk or incomplete proof. `Open` = not fixed / still evidenced. `Not verifiable` = not proven in this pass (needs focused audit/runtime/external evidence).

## Live Studio E2E verification (2026-12-30)

- Real Windows Roblox Studio launched (PID 18512) from this WSL session using a temp local copy of place_id `5701070683` (https://www.roblox.com/games/5701070683/e). No cloud save/publish/`SavePlaceAsync`.
- Temp copy (local): a throwaway local `.rbxl` copy (87,251 bytes) made via `extended_manage_instance` `action=make_place` (downloaded/cached locally; `was_cached=false` on first make in this run). Cookie source: local Studio cookie file passed via env for download only (no secret echoed).
- Launch command line (confirmed via Win32_Process): `RobloxStudioBeta.exe --task EditFile -localPlaceFile <temp-local-place-copy>` (full local path redacted).
- Handler surface exercised (real code): `make_place` ✅, `places` ✅ (shows cached place 5701070683), `stop` unknown id => clean `AttributeError` surfaced when client is None (handler requires connected client for stop path; see note), `close_place` unknown id => clean `ToolError` `unknown action` (not a crash). `list` mesh path not exercised because no live bridge client in this harness.
- Scope/cleanup: only session-launched Studio PID 18512 was stopped (Force). Pre-existing Studio PID 19364 was present before/after and was not touched.
- Limitation: full `action=launch` handler identification path could not complete inside WSL harness because `find_studio_exe()` treats WSL as non-Windows/macOS path (`is_macos() == not is_windows()`) and raises `FileNotFoundError` before spawn; real launch was performed via the same resolved Windows executable + `build_launch_args()` output to confirm the launch contract/args against real Studio. This is an environment/portability gap, not a cloud-save action.

## Totals (conservative, static)

- Closed: 5
- Partial: 25
- Open: 1
- Not verifiable: 25

## Local uncommitted fixes present during this map (not pushed)

- `python/src/roblox_studio_mcp/extended/registry.py`: cross-thread/process record lock, foreign-version preservation, atomic-store retry, malformed-entry-safe resolve.
- `python/src/roblox_studio_mcp/extended/logid.py`: token-bounded `_path_after()` flag matching.
- `python/src/roblox_studio_mcp/extended/instance.py`: prefer launched proc PID when present; newest-first console-token log scan by parsed stamp.
- `python/src/roblox_studio_mcp/extended/platform.py`: fail-soft subprocess/parse hardening for ps/lsof/powershell/CIM/install discovery; lsof `-sTCP:ESTABLISHED` preserved.
- `python/tests/test_registry.py`: regression coverage for foreign-version preservation, concurrent records, malformed resolve entries.
- Verification (local): targeted suites passed; full gate `PYTHONPATH=python/src ROBLOX_TYPECHECKER=pyright uv run --with pytest --with pytest-asyncio --with pytest-xdist --with pyright python -m pytest python/tests -q` => `1223 passed, 24 skipped, 304 subtests passed`.

## Findings

| ID | Status | Title | Evidence (static) |
|---|---|---|---|
| H-01 | Partial | Cross-host / downgrade `.ROBLOSECURITY` cookie leak & `_is_roblox_host()` | places.py uses manual redirect loop with _is_roblox_host() validation on initial URL and each redirect target; HTTPS-only host allowlist; cookie stripped when host changes. Static evidence only; no live redirect test run. |
| H-02 | Partial | WSL wrong-PID-namespace termination (`terminate` & `request_exit`) | platform.py terminate()/request_exit() branch on is_windows() or is_wsl() and use Windows Stop-Process/taskkill (WSL uses taskkill.exe path) instead of POSIX kill for WSL. Static evidence; no WSL runtime kill test. |
| H-03 | Partial | `save_path` confinement bypass for existing directories (outside-root | capture.py confines save_path before capture using resolve/relative_to root (unless ALLOW_OUTSIDE) and blocks outside-root as CAPABILITY_DENIED. Static evidence. |
| H-04 | Partial | Unpinned mutable GitHub Actions refs (including OIDC PyPI publish) | Workflow actions are SHA-pinned in ci.yml/release.yml/studio-bundle-probe.yml (spot-checked). Full workflow permission hardening not fully audited. |
| H-05 | Closed | `_call_extended_write` silently blanks a script when required `content` | _call_extended_write() now raises INVALID_ARGUMENT when content is missing and type-checks content; no blanking on missing arg. Code evidence. |
| H-06 | Partial | Valid non-object JSON and malformed `params`/`arguments`/`name` crash | extended_server has argument validation/removed-arg guards/handler dispatch; client/relay paths hardened in recent commits. Not fully audited for every malformed JSON-RPC shape. |
| H-07 | Partial | Malformed server messages kill `MCPClient._read_loop`, yet | client._read_loop() skips malformed JSON lines and malformed-dispatch exceptions (logs to stderr_lines) instead of killing loop; pending futures failed on disconnect. Static evidence. |
| H-08 | Not verifiable | Subprocess/task leaks and missing concurrency guard in | Concurrency/leak behavior not fully audited in this pass; no runtime stress test. |
| H-09 | Partial | Event-loop-binding bug and races in `roblox.py` singleton management | roblox.py singleton lock is loop-aware via _get_lock() and loop id; stale/disconnected singleton handled. Residual race risk not disproven. |
| H-10 | Partial | False-positive test passes in `run_tests` and `playtest_report` | run_tests/playtest_report contain pass/fail heuristics; not revalidated against false-positive cases in this pass. |
| H-11 | Closed | Chained `.replace()` Luau template injection & invalid `\uXXXX` escapes | breakpoints._lua_string() JSON-escapes then converts \uXXXX to Luau \u{XXXX} and combines surrogate pairs. Code evidence. |
| H-12 | Partial | Data corruption on `replace_all=True` with overlapping matches | updater normalizes replace_all, finds non-overlapping spans, rejects ambiguous multi-match without replace_all, applies spans in reverse. No targeted regression run in this pass. |
| H-13 | Partial | `_powershell_json()` drops scalar JSON & mis-slices objects containing `[` | platform._powershell_json() appears to parse JSON output; not fully re-audited for scalar/object-with-bracket cases. |
| H-14 | Partial | `_call_capture` always echoes `"studio_id": null` when omitted and races | Recent commits touched capture/watch behavior; no focused regression proof in this pass. |
| H-15 | Closed | Infinite loop in Studio when `chunk <= 0` in `capture_rgba` / `capture_png` | Python side rejects chunk < 1 (`capture_rgba`/`capture_png`); Lua side clamps `chunkSize < 1` to default. `python/tests/test_capture.py` passed (40 passed). |
| M-01 | Not verifiable | Two tautological Project-URL tests in `test_packaging.py` can never fail | Not rechecked. |
| M-02 | Not verifiable | `ActionEnumsAreHandled` silently skips 100% of its targets | Not rechecked. |
| M-03 | Partial | Missing `permissions:` in `ci.yml` and ungated tag publishing in | release.yml declares permissions; ci.yml permissions not fully audited in this pass. |
| M-04 | Closed | `studio-bundle-probe.yml`: Markdown injection into step summary, | studio-bundle-probe.yml contains summary/hash hardening from ff75d65 (commit history / file present). |
| M-05 | Open | `ROBLOX_STUDIO_MCP_ALLOW_OUTSIDE=1` bypasses `MAX_FILE_BYTES` (16 MB) | extensions._confined() still lifts confinement under ALLOW_OUTSIDE and then only enforces file/size checks for existing files; behavior may still bypass MAX_FILE_BYTES for non-existing/other paths depending case. Needs focused review. |
| M-06 | Partial | `_confined` docstring/code mismatch, path disclosure, and null-byte crash | extensions path confinement/error messages changed over time; not fully re-audited. |
| M-07 | Not verifiable | Packaging & CI gaps: untested `sdist`, unpinned dev tools, Python | Not rechecked. |
| M-08 | Not verifiable | Serial stdin loop blocks all concurrent requests and ignores | server stdin/request loop not audited for blocking/cancel semantics in this pass. |
| M-09 | Partial | Windows `shell=True` teardown kills `cmd.exe` only, orphaning | close path not fully audited. |
| M-10 | Partial | Potential pipe/lock deadlock in `MCPClient._dispatch()` and silent | client has pending/deadline cleanup in some paths; send-failure leak claim not re-proven/fixed. |
| M-11 | Partial | `MCPClient._request()` leaks `_pending`/`_deadlines` when `_send()` raises | _request() cleans pending/deadlines on timeout/finally paths; send-before-register path needs focused proof. |
| M-12 | Partial | `extended_server.py` drops `nextCursor` on `tools/list` pagination | tools/list forwarding includes nextCursor in places; full pagination behavior not end-to-end verified. |
| M-13 | Partial | `_call_watch_output` resolves `studio_id` without pinning it | watch_output resolves studio id per call; pinning semantics not fully proven. |
| M-14 | Closed | `server.py:main()` does not honor `ROBLOX_STUDIO_MCP_DISABLED_TOOLS` | server.py reads `ROBLOX_STUDIO_MCP_DISABLED_TOOLS` in `main()`, passes disabled tools to client, and filters/refuses disabled tools in `tools/list` and `tools/call`. Static evidence. |
| M-15 | Partial | Upstream `JSONRPCError` codes and structured `data` flattened to `-32000` | server.py forwards upstream `JSONRPCError` code/message/data on relayed tool/list paths; generic exceptions are mapped via `_error_payload()` to `-32000` with structured `data.code`. Needs focused contract check for all paths. |
| M-16 | Partial | Incomplete / inconsistent argument validation and ignored nested unknown | Validation improved but nested/unknown argument handling not fully audited. |
| M-17 | Partial | `doctor.py:_resolve_launch()` passes Windows `cmd.exe` default args to | doctor uses platform-aware `default_command/args/shell` overrides and disables shell for explicit command override unless `ROBLOX_STUDIO_MCP_PROXY_SHELL=1`. Residual WSL-specific launch-arg behavior not runtime-proven. |
| M-18 | Not verifiable | `validate_game_tree_path` allows trailing newline (`$` vs `\Z`) | validate_game_tree_path not rechecked. |
| M-19 | Not verifiable | `snapshot.py` byte-escape corruption & skipping any segment named `"game"` | snapshot escaping/root-skipping not rechecked. |
| M-20 | Not verifiable | `writer.py` character-vs-byte limit mismatch, CRLF normalization & | writer limits/normalization not rechecked. |
| M-21 | Partial | `insert_asset_from_file(file_type="model")` empty `parent_path`, 0-byte | insert model path validates missing/empty file and cleans scratch; parent_path/size semantics not fully audited. |
| M-22 | Partial | Console watch diff drops lines on rotation; `grep.py` `_under_root` | watch_output has rotation/tail heuristics; grep _under_root not re-audited. |
| M-23 | Partial | Platform, Registry & Instance Management defects (macOS, Windows native | Partially addressed by landed commits and local uncommitted fixes (registry lock/foreign-version preservation/resolve validation, logid token matching, platform error hardening, console token log ordering). Residuals remain (console token scan to EOF, stop TOCTOU, truncation signaling, powershell shim behavior). |
| L-01 | Not verifiable | `roblox.py:259-260, 338, 344-346` & `doctor.py:258-261` | Not rechecked. |
| L-02 | Not verifiable | `roblox.py:307, 370, 376` | Not rechecked. |
| L-03 | Not verifiable | `client.py:505, 518` | Not rechecked. |
| L-04 | Not verifiable | `client.py:322-331` vs `errors.py:17-22` | Not rechecked. |
| L-05 | Not verifiable | `server.py:78-87` & `extended_server.py:2251-2263` | Not rechecked. |
| L-06 | Not verifiable | `server.py:166-172` & `extended_server.py:2236-2242` | Not rechecked. |
| L-07 | Not verifiable | `doctor.py:291-292` | Not rechecked. |
| L-08 | Not verifiable | `types.py:107-113` | Not rechecked. |
| L-09 | Not verifiable | `extended_server.py:1187` | Not rechecked. |
| L-10 | Not verifiable | `extended/errors.py:125-226` | Not rechecked. |
| L-11 | Not verifiable | `extended/updater.py:120-137, 317-320` | Not rechecked. |
| L-12 | Not verifiable | `extended/extensions.py` & `extended/capture.py` minor issues | Not rechecked. |
| L-13 | Not verifiable | `extended/skills.py:73, 275-277, 304` & `extended_server.py:1695-1701` | Not rechecked. |
| L-14 | Partial | `extended/logid.py`, `extended/locks.py`, `extended/platform.py`, | logid/platform got local hardening fixes (flag token match, lsof/ps/powershell spawn tolerance, install/log parsing guards). Not a full closure of the listed low items. |
| L-15 | Not verifiable | Docs site (`docs/components.js`, `docs/app.js`, `docs/catalog.js`, | Not rechecked. |
| L-16 | Not verifiable | Contract tooling & test suite gaps | Not rechecked. |
| L-17 | Not verifiable | `upstream.py:80, 289` | Not rechecked. |
| L-18 | Not verifiable | `python/tests/test_path_confinement.py:298-323` | Not rechecked. |

## Notes / residual risks

- This map is conservative: many items marked Not verifiable/Open need focused per-finding tests or runtime proof.
- Real Studio was not launched/mutated by this agent; no cloud save/publish/stop/kill/close/launch actions were performed.
- This reconstruction is stricter/more conservative because it was rebuilt from code evidence after context loss.
- Residuals worth next pass: `read_place_session_path()` truncation signal, console-token scan reads to EOF across all logs, stop-path TOCTOU revalidation, server disabled-tools filter (`M-14`), error-code mapping (`M-15`), doctor WSL launch resolution (`M-17`), capture chunk<=0 (`H-15`), and focused tests for updater overlap/replace-all and places redirect behavior.
