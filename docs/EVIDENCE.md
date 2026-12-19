# Evidence log — closed research, moved out of `TODO.md`

Everything here is **complete**: findings recorded, nothing open. It was removed
from `TODO.md` on 2026-10-03 because that file had grown to 2790 lines
while holding only 61 open items, and a reader crossing it to find out whether
there was work to do was the problem rather than the record.

**Nothing here was deleted or rewritten.** It is the text as it stood, and git
holds it at every commit. `TODO.md` now carries the open work and the withdrawals;
this file is where a *why* is looked up once the question is already known.

**Paths named below are as they stood when written, and some have since moved.**
`parity/` is now `contract/`, and `test_parity.py` is now
`python/tests/test_contract.py`. The *why* is what this file is for and it does not
expire; a path does. Where a line below reads like a description of how the repo is
enforced *now*, it is a description of how it was enforced on the day it was written
- lines 772, 778, 780 and 1047-1052 name files that no longer exist. For current
state read the live file: `contract/tools.json` for the generated contract,
`TODO.md` for open work, `python/tests/` for the gates.

No section or line count: a file cannot state its own length and stay true -
adding this note changed it. `test_docs_freshness.py` keeps the number from
coming back.

## macOS: researched and implemented, still never executed

> **Superseded 2026-10-01 on the "never run" part, not the rest.** There is still
> no Mac here, but live-Studio CI *did* run on `macos-latest` on 2026-09-14 and
> failed — twice over, for reasons unrelated to this code. So macOS has been
> exercised as far as *"Studio installed, first-run init completed"*, and never
> as far as MCP attach. See *"why the live-Studio CI jobs never worked"* below for
> what actually stopped it and what a retry must do first. Everything below about
> the macOS branch of `platform.py` is still theory checked against sources.

The macOS branch of `platform.py` was written from theory. It has now been
re-checked against what people have actually done, and two things changed. **It
still has never run** — there is no Mac here — so this is about correctness
against sources, not against a machine.

**The launcher and the mesh proxy are different files.** On macOS they sit in
the same directory and both sound like "the Studio binary":

| | path |
|---|---|
| launcher, takes `--task` | `/Applications/RobloxStudio.app/Contents/MacOS/RobloxStudio` |
| mesh proxy, what we launch | `/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP` |

`roblox.py` held the proxy and `platform.py` the launcher, so this was already
right — but nothing recorded *why* they differ, which is how one gets replaced by
the other during a tidy-up.

**`roblox-studio:` is not offered on macOS, and that is a change.** The research
found no evidence the scheme is registered on a Mac: no readable
`CFBundleURLTypes`, no forum post opening one, and Roblox's docs documenting only
the two *binary* routes for opening a place. `open_uri` now raises
`CAPABILITY_DENIED` on macOS instead of running `open`, which writes to stderr,
exits non-zero, and — because that call site discarded both — reported a launch
that did nothing as a launch that did nothing. Not a claim the scheme is
*absent*; a claim that an unevidenced route should not be offered.

Three decisions recorded rather than changed, because they are right:

* **`ps -axo`, not `pgrep -fl`.** Prior art (`Chrrxs/robloxstudio-mcp`) chose
  `pgrep` deliberately — the command line arrives as a clean field — but gave up
  per-process start time and substituted a boot id. We *need* start time, which
  is what `parse_ps_row` exists to parse. A considered difference, not oversight.
* **Non-zero exits ignored** on both `ps` and `lsof`. `pgrep` exits **1 when it
  matches nothing**, the normal state of a machine with no Studio; treating that
  as an error would report "could not enumerate processes" for a machine that
  simply has none.
* **`127.0.0.1` stays literal.** On macOS `localhost` can resolve to `::1` while
  the mesh listens on IPv4 only. Refactoring it for tidiness would introduce a bug
  on the one platform that cannot be tested here.

Still unverified, and labelled so: whether a **second** macOS Studio instance can
be created at all (if single-instance is app-level, `--task EditPlace` may reuse
the running window — a silent success that breaks identity); the **log filename
token width** on macOS (the weakest claim here, from a Windows-era example);
whether **`.lock` files** have a macOS location at all, in which case that logic
should be gated off rather than translated; and **no `MainWindowTitle`** exists on
macOS, so a title cannot be a fallback for telling two Studios apart — never in
the chain here, but the capability gap is real. Note
`~/Documents/Roblox/Plugins` **is** TCC-protected and does need Full Disk Access;
the two Roblox directories this module uses are not.

## Identity: the console write is last, and counted

`studio_id -> pid` was already correctly ordered — the process's own log, then
the `-parentPid` edge for a play-test member with no mesh name, then the console
token, gated on `allow_console_write`. **No tool parameter was added**; the flag
stays internal, per decision.

The `pid -> studio_id` direction (`_identify_launched`) **was not**: on a failed
name match it printed a join token into *every* attached Studio in turn, one mesh
round trip each, in a user-visible log.

**And the fix I wrote does less than I claimed.** I reordered candidates by
evidence and wrote that this "costs one print instead of an average of half of
them". The test written to pin that claim **disproved it**: the cheap branch
returns whenever exactly one row matches, so the fallback only runs when the
count is zero or two or more — and in both cases the sort key is constant. The
ordering is inert. It is kept because it is correct and free, and the code now
says so.

What the change delivers: **every path reports `console_writes`**, so "asked one
Studio" and "sprayed four and got nothing" are distinguishable from outside.
That is honest accounting, not a reduction.

Reducing the count for real needs a signal the function does not have —
excluding mesh rows that another process's log already claims — which means
reading every live process's log. New cost traded against user-visible writes,
and **worth measuring on a Mac rather than guessing at here.**

## Which skill answers a question — read this before writing a probe

There are **two** skill systems here, reached by **different tools**, and
conflating them is the recurring waste in this project.

**Neither involves a plugin.** `extended_*` is not a Studio plugin and nothing is
installed into a place: it is this repo's client in front of the MCP Studio
already ships. The `rbx-*` skills come from that same **built-in assistant**, so
they cannot be configured or extended from our side — we only relay them.

| question | go to | tool |
|---|---|---|
| How do I get a value out of Studio over this connection? | `rsx-*` (7 skills) | `extended_skill` |
| Does this engine API exist, and what is it called? | `rbx-docs-search` | relayed `skill` |
| I want to **pause** and inspect | `rbx-debug` | relayed `skill` |
| What is actually in the tree? | `rbx-scene-analysis` | relayed `skill` |
| Why did this test fail? | `rbx-unit-test` | relayed `skill` |
| Frame timing | `rbx-perf-profiling` | relayed `skill` |
| UI across device sizes | `rbx-device-simulator-lua` | relayed `skill` |

**The most expensive wrong turn in this repo** was reaching for
`extended_breakpoints` when the goal was to stop and look at state. It is
logpoints only: a halting breakpoint halts the scheduler that would have
returned the result, measured as a 120 s timeout with the breakpoint working
perfectly. For pausing it is `rbx-debug`, full stop.

The routing is now written down where it will be read:
`src/roblox_studio_mcp/skills/README.md`, a routing table in `AGENTS.md`, and a
"see also" in each skill with a real boundary (`rsx-breakpoints`, `rsx-capture`,
`rsx-discovery`, `rsx-playtest`).

## Built and proven

- [x] **`extended_capture`** - Python `extended/capture.py`, Node
      `extended/capture.ts`. Lossless RGBA -> PNG, host-side, no dependency.
      Live on 1233x754: raw 3,718,728 B (`== w*h*4`), 42 chunked appends, every
      CRC valid, inflated IDAT `== h*(w*4+1)`, 0 mismatches on round trip,
      scratch module destroyed. Node emits 635,388 B and Python 642,576 B
      (different deflate levels, both valid) and **spot pixels are identical**:
      sky `(136,194,219)`, ground `(93,102,124)`. Re-verified after a Studio
      version bump, same pixels, so the path is stable across engine updates.
- [x] **`extended_breakpoints`** - Python + Node. Non-halting logpoints via
      `ScriptDebuggerService`. Live: **60 contiguous hits, i=1..60**, live local
      interpolated, from the first iteration of an 80-iteration loop.
- [x] **`extended_script_grep`** - Python + Node. Orphaned in Node until this
      session: `node/src/extended/grep.ts` was written and never registered.
- [x] **`extended_studio_identity` / `extended_list_studios`** - Python + Node.
- [x] **Tool description budget** - prose cut 4,921 -> 2,361 chars (-52%),
      extended total 12,062 -> 9,502. Enforced by tests in both languages
      (per-description <= 450, total <= 2700).
- [x] **`extended_skill`** - Python. Serves the `rsx-*` skills from
      `python/src/roblox_studio_mcp/skills/`, packaged into the wheel as package
      data. Seven skills, `rsx-*` prefixed so they cannot be confused with
      Roblox's `rbx-*`: `rsx-transport`, `rsx-console`, `rsx-targeting`,
      `rsx-breakpoints`, `rsx-playtest`, `rsx-capture`, `rsx-discovery`.
      Index 1,984 chars against 75,377 of bodies, so ~2.6% is always-on and the
      rest is on demand. Verified over real stdio on a wheel installed into a
      clean venv: 7 skills loaded, both arms (`index` and `skill_name`) answered
      with `isError: false`. **The earlier entry here said "Serves `skills/*.md`
      from the repo root" and was wrong in the way that mattered** - see below,
      *The skills were not in the wheel at all*.

## Settled by measurement

- [x] **`ReadPixelsBuffer` has no 1024^2 cap.** 2048x1024 = 8,388,608 B (2 M px)
      reads back exactly. Chrrxs' `MAX_TILE_SIZE=1024` tiling is unnecessary
      here. Do not port `readPixelsTiled`.
- [x] **Returns DO work** on both `execute_luau` and
      `extended_execute_luau_from_file`; the old AGENTS.md note that inline
      `execute_luau` drops a return value is wrong for the current build.
- [x] **But the return channel truncates at exactly 100,015 chars.** So returns
      carry the small header only; pixels go via the scratch module.
- [x] **`buffer.tostring` is NOT base64.** The capture path base64-encodes, then
      `buffer.tostring` moves the ASCII into a string. **`EncodingService:
      Base64Encode` does accept a buffer** - the older note in this file said it
      rejected one, which was wrong and cost a 70x-slower hand-rolled loop.
- [x] **Scratch-module ceiling is 6,291,456 B**
      (`ScriptEditorService:UpdateSourceAsync`); 8 MB fails `bad allocation`.
- [x] `script_read` prefixes lines with `     1->`; harmless for a single-line
      payload but corrupts base64 if left in.
- [x] `UpdateSourceAsync` is **not** a `ModuleScript` member.
- [x] **Scratch module names must be dot-free** - `script_read` uses
      dot-notation paths, so a dot truncates the lookup.
- [x] **Console must never carry pixel data.** A ~5 MB `print` permanently
      wedged `get_console_output` / `extended_watch_output` for a Studio.
- [x] **Device emulator works end to end.** 45 devices; `SetDeviceAsync`,
      `SetOrientationAsync`, `SetResolutionAsync` all ok; `StopSimulationAsync`
      restored to `default`. `dpi=132` for an iPad 10th gen is the correct real
      spec. `SetOrientationAsync` is rejected on non-mobile devices with
      "orientation can only be set on mobile (phone or tablet) devices".

## Studio identity: what is actually possible

A Studio instance **cannot** be tracked across a restart, because a restart
creates a genuinely new instance and no durable in-band identifier exists.
Probed and ruled out: `game.PlaceId` and `game.GameId` are both `0` for an
unpublished place; `game.JobId` is empty outside a session; and there is no
process-id API reachable from Luau (no `os.getpid`, no `ProcessService`, no
`game.ProcessId`, no `DiagnosticsService`, `settings()` does not exist).

Two tiers, and conflating them is the mistake:

- **Session tier** (dies with the process): `studio_id` addresses,
  `GetDebugId` separates same-place instances. Neither is durable.
- **Place tier** (durable, coarse): place file path or `game.Name`. Cannot tell
  two windows of one place apart - two Studios on one place give identical
  window titles, identical `game.Name`, identical `PlaceId=0`.

Getting PIDs is host-side and clean, because the mesh is a WebSocket on
`127.0.0.1:13469`:

```powershell
Get-NetTCPConnection -RemotePort 13469 | Where-Object State -eq 'Established'
```

Filter to `RobloxStudioBeta`; `StudioMCP.exe` proxies also hold connections and
the listener is itself a holder.

**A log states its own PID, so the join needs no console write.** Found by
reading a real log (`..._T091205Z_Studio_75655_last.log`, 1,628 lines, 47
channels) rather than by probing. Python `extended/logid.py`.

| what | where | measured |
|---|---|---|
| PID | `[FLog::UIThreadNotifier] Constructing UIThreadNotifier for process '16240'` | **64/66 logs**, not the 47/47 an earlier partial count reported. The 2 without: `RobloxStudioInstaller_0EA05.log` (an installer log, not a Studio) and `0.741.19.7411056_20260930T110342Z_Studio_163B7*.log` (1,335 bytes, 12 lines - a Studio that died ~0.36 s in, before the notifier line is written). Among the 64: all PIDs distinct, none reused across logs. The denominator needed qualifying, not correcting: a Studio that dies before line ~12 has no PID to report, so a nonzero miss rate is expected rather than a defect. |
| command line | untimestamped header line, verbatim | 3 spellings for the place, all needed |
| role | `-task` in that header | `EditPlace` 17, `StartClient` 10, `StartServer` 7, `EditFile` 6 |
| Session GUID | `[FLog::Output] Session GUID is ...` | 45/45 distinct, per-process |
| Machine GUID | `[FLog::Output] Machine GUID is ...` | **2 distinct in 45 logs - not a stable host identity** |

The command line spells the place three ways, and parsing only the first is what
left 8 of 45 logs with no place at all - the entire play-test population:

- `--localPlaceFile <path>` - Edit
- `-localProjectFile <path>` - `StartServer` / `StartClient`
- `roblox-studio:1+task:EditPlace+placeId:N+universeId:M` - URI route

`-parentPid` gives the process tree for free: measured `StartServer` 19028 with
4 `StartClient`s all parented to it, and the server itself parented to the Edit
Studio that started the test (22656). So a server and its clients, which all
report `name: null`, are distinguishable from logs alone.

**What it cannot do**: identify a `studio_id`. The mesh name and the command line
only meet for the file route. The URI route's mesh name is
`Template_<placeId>_AutoRecovery_<N>.rbxl` and `N` is a per-launch counter the log
never records, so two URI launches of one place stay indistinguishable. That case,
plus `name: null`, still needs the token join.

The token join is now a last resort, and exact: it used to match the log's start
stamp to `CreationDate` within 5s, which misfires exactly when two launches are
seconds apart. It reads the PID from the log. Log stamps are UTC, `CreationDate`
is local, so parse the `Z` as UTC or the comparison is hours out - measured 3h on
this machine (UTC+3).

### Cost at realistic scale

The shape that matters is **many logs, 2-3 Studios** - a long-lived machine
accumulates logs without bound. Nobody has 400 Studios open; everybody eventually
has 400 logs.

- Only a **64 KB prefix** is read. All identity fields sit within 3,809 bytes in
  every log measured (0.21% of the largest, a 1.7 MB file). Cost tracks file
  count, not total bytes.
- Sorted by **filename stamp, not mtime**: no `stat` call, and the stamp is fixed
  while a log is being written, so the order cannot shift underfoot.
- The time-window filter is **not a clear win and was nearly cut for it.** At
  3,000 logs with the live Studios newest it is *slower* (0.098s vs 0.056s),
  because stamp ordering already finds them first. With an old Studio buried
  under 3,000 newer dead logs it is **13x faster** (0.097s vs 1.285s). Kept for
  the second case. It is a filter, never a decision: a narrowed pass finding
  nothing falls back to a full sweep.
- 3,000 logs / 3 Studios: **0.097s**. 47 real logs: 0.002s.
- An earlier scaling harness reported 18-26 ms per log. That was measuring its own
  400 x 1.8 MB write-back, not the resolver; a single read of that log is 0.53 ms.

### Still unmeasured

- **100 Studios.** This machine hit its 31.3 GB commit ceiling at 5 concurrent
  Studios and processes began dying, so 100 was never reachable. The *join*
  extrapolates cleanly (bounded by the sweep, not the Studio count); whether 100
  Studios can attach to one mesh is unknown, and the mesh payload shape at that
  scale is unknown.
- **Durable host identity.** `Machine GUID` looked like the missing federation
  tier and is not: 2 values across 45 logs. No per-machine id was found, so
  multi-machine remains without one.

- [x] **Add host-side PID discovery as a capability.** Done via the log's own PID
      line, so it needs no opt-in and no console write. `extended/manage_instance`
      and `logid.py`. The old name-match path is gone: matching a mesh name to a
      process is now a comparison against that process's own recorded command
      line, which is what makes it evidence rather than a guess.

## Type checking: mypy vs pyright, measured

Python had **no type checker at all** - 171 of 233 defs carried annotations that
nothing validated - while Node has had `tsc` as its build step throughout. That
asymmetry is not cosmetic: **the worst bug found in this project is precisely the
class a checker catches**, and it shipped because the only test on the tool
asserted its *description*.

Both checkers were installed and run against the whole package.

| | mypy 2.3.1 | pyright 1.1.414 |
|---|---|---|
| findings on `src/` | 9 (8 real, 1 false positive) | 7 (all real) |
| elapsed | 6.1 s | 4.1-6.3 s |
| after fixes | **1 error (a false positive)** | **0 errors** |

The two agreed on the seven real defects. mypy additionally reported the dict
comprehension in `extended/instance.py` (line 728 at the time), which is
**wrong**: the source filters `if when is not None` before it, so the rebound
dict genuinely is `dict[int, float]`. mypy narrows the loop variable in a dict
comprehension but not the resulting *container* type - a known limitation.
pyright got it right.

**pyright is the gate.** Same true-positive yield, better precision - and
precision is what decides whether a gate stays respected. mypy remains installed
and is still useful for `reveal_type` output when narrowing goes wrong.
*(Later change: `ty` is now the default backend, with pyright selectable via
`ROBLOX_TYPECHECKER=pyright`; see `python/TYPECHECKING.md`.)*

- [x] **`pyrightconfig.json`**, with only the rules that earn their place. Three
      are errors because each found a real defect on first run:
      `reportOptionalMemberAccess` (3 latent `None` dereferences),
      `reportArgumentType`, `reportOptionalIterable`. Style rules are off, because
      they would bury those three.
- [x] **The gate is enforced, not advisory** - `tests/test_typecheck.py`, which
      skips if pyright is absent so it never blocks a contributor who has not
      installed it.
- [x] **The gate has a negative control.** `test_the_gate_would_actually_fail`
      feeds pyright the deliberately-broken acid-test file and asserts a non-zero
      exit. A gate that cannot fail is decoration. This caught a bug in the gate
      itself: a *clean* run used to `skip`, so a working gate reported "skipped"
      and looked like it had not run.
- [x] **7 real defects fixed**, all in code that every runtime test already
      exercised, so none of them was visible behaviourally:
      - `client.py` - `_shell_cmd` and `_argv` were **never declared**, so mypy
        inferred each from its first assignment and rejected the other branch.
        Five of the nine mypy findings came from this one missing declaration.
        Declared as the mutually exclusive `Optional`s they are.
      - `client.py` - `proc.stdin.write()` with `stdin` typed `Optional`. Every
        spawn passes `PIPE`, so this was an unstated invariant; it is now stated,
        turning a latent `AttributeError` into a real message.
      - `client.py` - `' '.join(self._argv)` on a possibly-`None` value.
      - `extended_server.py` - `edits: Sequence = []` then `.append(...)`.
        **`Sequence` has no `append`.** The annotation was wrong, not the code -
        and it was invisible to every runtime path.
      - `instance.py:823` - `identity.get(...)` where `identity` is `Optional`.
        Unreachable in practice (if it were `None`, `pid` would be `None` and the
        guard above would have returned), but the correlation is not visible to a
        checker, so it is now explicit.
      - `server.py` - `getattr(...) or set()` needed an annotation.
- [x] **`WatchResult` is now a real `TypedDict`**, and `watch_output` /
      `_ConsoleWatch.poll` are annotated with it instead of `Dict[str, Any]`.
      **This - not the checker - is the actual fix for the shipped bug**, and the
      distinction is measured rather than assumed. See below.

### The honest limit, measured

`python/typecheck_acid_test.py` tests the exact bug shape against both checkers.

**Neither mypy nor pyright catches the bug as it was written.** With the return
type as bare `Dict[str, Any]`, and even with a correct `TypedDict`, a defaulted
`.get("text", "")` on a missing key is *legal in both* - `dict.get` accepts any
key and any default by design. Both checkers flagged the **subscript** form
(`result["text"]`) and both flagged the `None`-dereference class.

So the ordering is:

1. **The `TypedDict` is the fix.** It makes the three real keys visible in one
   place, and it catches the subscript form.
2. **The checker is the backstop** that keeps that annotation honest, and it does
   catch the `None`-dereference class, which no test in this suite would notice.
3. Neither alone would have caught the original line. Saying otherwise would be
   selling the tooling.

  ### ty is the default backend, pyright stays in CI (2026-10-10)

  Measured on the gate's scope: **ty 0.0.85 runs in 0.40 s, pyright in 12.96 s
  (32x)**, and ty caught the same live defect pyright caught (`Optional[str]`
  passed where `str` was required, at the exact line). `ROBLOX_TYPECHECKER`
  selects the backend, default `ty`; CI runs the full suite under pyright and
  additionally runs the gate under a pinned ty (`ty==0.0.85` in `[dev]`), so
  both backends are proven on every push and the pin insulates CI from 0.0.x
  diagnostic drift.

  The four ty diagnostics on first contact were resolved with no rule
  suppressed: one dead file deleted (a stray module shadowed at runtime by the
  package directory of the same name, imported by nothing, unshipped by
  `packages.find`), one `Dict[str, Any]` annotation, one platform ignore
  comment next to pyright's own on the same line, and `unused-ignore-comment`
  exempted for that one file only - the startfile ignore is unused exactly
  where the API exists (Windows, proven by CI), and a planted stale ignore
  elsewhere still fails. Two misses on the way are
  recorded because they are the gate's own failure class: the PATH probe found
  `ty` but the subprocess then raised `FileNotFoundError`, so the binary path
  is resolved once and reused; and the suite's pointer gate caught the deleted
  filename in the new docstring, which is that gate working as designed.

## Closed sets: what a foreign type system would and would not buy

**Question considered:** keep Node not as a second implementation, but as a
*stronger type checker* - express the project's closed sets as TypeScript
discriminated unions and let `tsc` prove the Python conforms. A union can say
"handle every case or fail to compile". Python cannot, and neither can pyright.

**Answer: the idea is sound, the vehicle is wrong.** Exhaustiveness over a closed
set is a real capability gap in pyright, and checking for it found a real defect
in about twenty minutes of Python. A TypeScript spec would have found the same
defect, and then needed maintaining forever.

The defect, on first run:

- [x] **`LAUNCH_FAILED` was unreachable.** It sat in the public vocabulary
      (`ALL_CODES`) with no pattern producing it and no handler raising it - it
      appeared only in `errors.py`, in the constant and the set. Every realistic
      launch failure classified as `UNKNOWN`:

      | message | was | now |
      |---|---|---|
      | `no complete RobloxStudioBeta.exe under ...` | `UNKNOWN` | `LAUNCH_FAILED` |
      | `Studio did not open a place within 75s` | `UNKNOWN` | `LAUNCH_FAILED` |
      | `MCP is not enabled in Studio` | `UNKNOWN` | `LAUNCH_FAILED` |

      This is **worse than a missing code.** A caller who writes
      `if (code === "LAUNCH_FAILED")` - which publishing the constant invites -
      silently never matches, and the branch looks handled. Fixed by adding the
      patterns; pinned by `test_closed_sets.py`.

      **No type checker on either side would have caught it.**
      `ToolError("LAUNCH_FAILED", ...)` type-checks in Python *and* TypeScript.
      Only "is this set fully connected?" finds it. That is precisely the one
      thing a foreign type system genuinely adds here.
- [x] **`PLACE_NOT_OPEN` stays in the vocabulary, and is no longer dead.**
      Ruling 2026-10-01 (user): **keep it**, rather than removing a published
      constant. It is the semantically correct name for the situation, and
      `STALE_STUDIO_ID` is the right *implementation* of it - a stale
      `studio_id` genuinely does present as "place is not open", and the
      recovery text (re-pin from a current id) is the correct recovery for
      both. So the code is not a competing claim on one message; it is the
      general case of a specific one.
      **The shadowing was never the bug - the missing alias was.** A caller who
      writes `if (code === "PLACE_NOT_OPEN")` gets a branch that never fires,
      which is the exact failure this file says a published-but-unproducible
      code causes. So the fix is to make the constant *mean* something, not to
      delete it:
      - `STALE_STUDIO_ID` keeps owning the wording (it must - that is what makes
        the recovery text correct), **and `PLACE_NOT_OPEN` becomes a declared
        alias** of it, so the branch is live and correct rather than dead.
      - `PLACE_NOT_OPEN` leaves `_KNOWN_UNREACHABLE`, because it is now
        producible. `test_every_known_unreachable_code_still_has_its_reason`
        would otherwise fail, which is the gate working.
      Removing it instead would have deleted a name a caller may already branch
      on and made their code fail differently. Aliasing costs a few characters
      in one file and keeps every existing branch correct.
- [x] **`tests/test_closed_sets.py`** - the permanent version, 9 tests: every code
      is producible, every pattern maps to a declared code, every advertised
      `action` is handled rather than merely accepted, the launch URI carries
      exactly four keys, and the role parser produces only declared roles.

**What this settles.** The dual-language *implementation* was the wrong way to buy
exhaustiveness. A closed-set test buys it for one file instead of a second
codebase, and it found the same bug. Keep the habit - re-derive a module in a
different shape and it finds things nothing else will - but do not keep paying
for a parallel implementation to get it.

## Bugs found and fixed

- [x] **`grep` served a line NUMBER as the excerpt, and skipped the read that
      would have supplied the text.** Found by the type-annotation pass, not by a
      test. The excerpt lookup read `hit.get("excerpt") or hit.get("line") or …`,
      but `line` is *also* the first-choice alias for the line **number** two
      lines above. So a server answering `{"line": 12}` put the int `12` into
      `excerpt` — and because `12` is truthy it **skipped the `script_read`** that
      would have fetched the real source. Every consumer treats `excerpt` as text.

      This is the `WatchResult` bug class **one layer up**: an alias that is
      correct in one namespace and wrong in another. Fixed on two independent
      levels — `line` is no longer an excerpt alias, and a non-`str` excerpt is
      coerced rather than passed through. Mutation-tested: restoring the original
      line makes the new test fail with `12 is not an instance of <class 'str'>`,
      so the test bites rather than decorates.

- [x] **`ResolveOk` / `ResolveNotFound` / `ResolveAmbiguous` replace one dict with
      holes.** A single shape would let `result["match"]` type-check on a
      `not_found` reply that has no such key — the same silent-wrong-answer class,
      and the reason `Dict[str, Any]` was a hole worth closing rather than a style
      preference.


All were found by the live work, not by the test suite, and all report something
other than what happened.

- [x] **`extended_watch_output` returned zero lines on every call, and reported
      success.** The handler read `result["text"]`; `watch_output` returns a dict
      keyed `new_lines` / `total_lines` / `last_line`. `dict.get` supplied the `""`
      default, the split produced nothing, and the tool answered
      `{"returned": 0, "matched": 0, "total_seen": 0}` with `isError: false`.
      Live: `total_seen: 0` against a real Studio.

      This is the tool AGENTS.md and the `rsx-breakpoints` skill tell an agent to
      use for reading breakpoint hits, so the failure mode is **"no breakpoint was
      hit"** - indistinguishable from the truth.

      It survived because the only test on the tool asserted its *description*.
      That is the lesson worth keeping: a description test proves the surface, and
      the surface was correct. `tests/test_watch_output.py` now pins the payload
      (13 tests), and the same test file exists on the Node side.

      Honest limit on the evidence: I could not get a **positive control**. Both
      attached Studios report a 0-char console this session, so "console empty" and
      "tool broken" are not separable by that observation alone. The defect is
      certain by inspection - there is no `text` key - and the fix plus the tests
      establish the behaviour, but the live confirmation is consistent-with rather
      than exclusive-of the alternative. Re-check after a restart with output
      flowing.

- [x] **`max_lines: 0` was silently replaced by the default 200.** The handler
      read `arguments.get("max_lines") or 200`, and `0` is falsy, so a caller
      asking for **no** lines got 200. A default in disguise, which is the same
      defect request P0.2a is about reached from the other direction - and the
      wrong direction to get wrong, since it is also a bulk-data hazard. Now an
      explicit `is None` test, with `INVALID_ARGUMENT` for a non-integer.

- [x] **Node's `extended_watch_output` had no `pattern` and no `max_lines`.** Its
      schema carried only `studio_id`, so the filter and the cap existed on one
      implementation alone. Because unknown parameters are **silently ignored**
      (P0.2a), sending `pattern` on the Node side did not fail - it returned the
      whole buffer, which reads exactly like "no hits". Ported, and the port is
      covered by `node/tests/errors.test.ts` and the mirrored Python tests.

- [x] **`place_from_command_line` had the same `(\S+)` bug as the log parser.**
      Found while porting it to Node, where the mirrored test caught the port
      immediately. Harmless for this machine's own paths - they live under
      `%TEMP%`, no spaces - and silently wrong for any place in a directory that
      has one. A truncated path still yields a basename, a *fragment*, so it never
      matched a mesh name rather than raising. Now routes through
      `logid._path_after`.

- [x] **A JS/Python `split` difference broke the macOS process parser.** Python's
      `split(None, 6)` **keeps the remainder** in the last field; JavaScript's
      `split(re, 7)` **truncates** it. The port therefore cut every command line at
      its first space and returned null for all of them - a macOS-only failure that
      read as "no Studio running". Caught by the mirrored test; fixed by splitting
      fully and rejoining the tail.

- [x] **`extended_manage_instance` marked `action` as required *and* gave it
      `default: "list"`.** The default can never apply, and it advertises the
      argument as optional - a default in disguise, which this project rejects.
      Caught by the new parity test. Node had the same shape on
      `extended_breakpoints`, plus **no `required` list at all**.

- [x] **Every `action=launch` reported failure on a launch that had succeeded.**
      `launch_instance` reused the name `resolved` for two things: the absolute
      place path, then the result of `_identify_launched`. The path was overwritten
      with a dict, so `os.path.basename(resolved)` raised `TypeError: expected str,
      bytes or os.PathLike object, not dict` **after** the Studio had started,
      attached and opened its place. Worst shape: real side effect, report says the
      opposite, and nothing in the error mentions an orphan. Renamed `identified`.
      Pinned by `test_launch_response.py`, which asserts the *response* - that is
      the only signal a caller gets.
- [x] **The token fallback could never run in the case it exists for.**
      `_resolve_by_console_token` called `execute_luau` with no `studio_id`, relying
      on inference - and inference refuses to choose when several Studios are
      connected. Ambiguity only arises *because* several are connected, so the last
      resort failed exactly when needed. Measured live against two Studios both
      named `Place1`: `could not print a join token: 2 Roblox Studio instances are
      connected`. It now names its target. Pinned by `test_token_fallback.py`.
- [x] **`logid` missed every `PlaceSessionId` line.** The 64 KB prefix stopped
      short: measured, the numeric-form lines sit at **64,520 to 74,960 bytes**, so
      all 13 were outside it. Prefix is now 256 KB - the measured knee: 0.100 ms per
      file at 64 KB vs 0.130 ms at 256 KB, 1.3x cost for 4x the bytes, because the
      cost is mostly the open rather than the read. Past that it stops being cheap
      (1 MB costs 0.626 ms).
- [x] **The token fallback's pool was restricted to *attached* processes** - wrong,
      since an unattached process is still a candidate and is typically the one just
      launched, and impossible once attachment stopped being fetched.

## The performance finding that matters most

- [x] **One PowerShell spawn costs 1.9 s, and a resolve was spending 9 s on it.**

      | | cost | share of a resolve |
      |---|---|---|
      | `attached_studio_pids()` | **9.5 s** | 99.8% |
      | `list_studio_processes()` | **9.0 s** | 99.9% |
      | the log sweep | **0.08 s** | 0.02% |

      The log work got twenty times faster this session and it is **0.02% of the
      call**. That is the whole lesson in one table.

      Fixed three ways: attachment is not fetched where nothing joins on it
      (`with_attachment=False`, 9.5 s -> 2.1 s); the process list is cached 2 s; and
      the launch loop bypasses that cache with `max_age=0.0` because it asks whether
      a pid that did not exist a moment ago exists now.
      **Resolve 13.4 s -> 2.7 s.** The remaining ~2.5 s is one unavoidable spawn;
      below that needs a persistent worker rather than spawn-per-call.
- [x] **The launch was never hitting its budget.** `LAUNCH_WAIT` is 75 s; the file
      route opens at **26.3 s**. Process and log naming it are available at **1.5 s**,
      then a 25 s gap, then the place and the mesh name arrive together. The 44 s
      observed was 26.3 s + 2 s sleep + a **13.4 s** resolve - the PowerShell cost
      again, plus the shadowing bug.

## The lock file, and a claim retracted

- [x] **A `.lock` file names the PID holding it.**
      `%LOCALAPPDATA%\Roblox\RobloxStudio\AutoSaves\<place>.lock` holds
      `pid | processName | machineName | sessionGuid |  |`, measured
      `12324 | RobloxStudioBeta | DESKTOP-IH0RL4D | 6cc6718a-... |  |`. So
      `studio_id -> mesh name -> <name>.lock -> pid` needs **no log read at all**.
      Two traps, both real: a lock **outlives its process** (one named pid 18896 long
      dead), and **not every document holds one**.
- [x] **RETRACTED: the lock join does not separate concurrent URI launches.**
      `locks.py` claimed exactly that. Live, with two URI launches of one place:
      both reported the mesh name **`Place1`**, **neither held a lock**, and the only
      locks present were stale. It resolved **0 of 3** named rows. It works only when
      Studio creates an autorecovery document - **1 log in 16**. The docstring claim
      still needs correcting.
- [x] **Two Studios on one place can both be named `Place1`.** Observed live, and it
      is what a URI launch usually produces, not a corner case. No path, no lock, so
      neither host-side join has anything to key on. The token print is all that is
      left, which is why fixing it mattered.
- [x] **The `AutoRecovery_N` counter IS in the log - twice over, I said otherwise
      twice.** On the *path-suffixed* `PlaceSessionId` line:
      `PlaceSessionId: 77C06B69-...-C:/.../AutoSaves\Template_95206881_AutoRecovery_3.rbxl`.
      It appears in 1 of 16 URI logs - the ones that made an autorecovery document.
      The matcher now narrows ambiguous URI candidates by it instead of declaring
      the case unresolvable.
- [x] **A per-place-open GUID exists** on that line, distinct in 13 of 13 logs that
      opened a place. The mesh never reports it, so it cannot close a join alone.
- [x] **The mesh row carries only `id` and `name`.** Checked directly - no hidden
      field, no timestamp, no discriminator beyond the name.

## A fourth launch route

- [x] **File > New produces a child that names its parent Studio:**
      `-task EditPlace -universeId 0 -placeId 95206881 -userid 1183256136
      -parentPid 9352 -parentSessionGuid 1B7B85EC-... -baseUrl ... -channel production`
      The place arrives as **separate flags**, not inline in a URI, so `place_id`
      parsed as `None` for a process that plainly had one. Both forms now parse, plus
      `-parentSessionGuid`. `-parentPid` is the cleanest identity edge found here: it
      names the launching process outright, so a child needs no name matching.

- [x] **`-parentPid` is now wired to `name: null`, and the honest limit is
      measured, not assumed.** `logid.playtest_children` /
      `logid.resolve_unnamed_studio` walk the edge; the parent is identified by the
      *existing* log-PID chain (`live_identities`), so nothing new identifies it.
      `instance.resolve_pid_for_studio` routes a row with no name there instead of
      into the name join, which cannot start.

      What the edge buys, and what it does not:

      | | |
      |---|---|
      | identifies a child's **place** and process tree from logs alone | **yes** - client -> server -> the Edit Studio that pressed Play |
      | narrows the console-token pool from every Studio to the play test's own processes | **yes** - 5 processes to 4 in the measured shape |
      | resolves a `studio_id` end to end | **only when one anchored child and one unnamed mesh row account for each other exactly** |

      The third row is the real finding, and it is a **negative** one. A play test
      is a `StartServer` plus its `StartClient`s: two processes, two `name: null`
      mesh rows, and **nothing in any log or on the mesh says which row is which**.
      The mesh row was already checked - it carries only `id` and `name`, no hidden
      field. So the ordinary play test stays unresolved, and it has to: the caller
      of this join is `terminate_process`, and a coin flip here is a wrong Studio
      killed. The refusal is loud - it reports both counts, the candidate pids and
      the tree the logs did establish - and it narrows the token fallback rather
      than pretending.

      The narrowing predicate is the **task**, not the flag. Plenty of Studio
      processes carry a `-parentPid`: the Roblox launcher points at whatever
      started Studio, and a File > New child points at its launcher and then *does*
      open a named place. Keying on the flag alone would put a named Studio into
      the candidate pool for an unnamed one.

      `-parentSessionGuid` is cross-checked against the parent's `Session GUID is`
      and reported as `True` / `False` / `None`. **The premise is unverified** - that
      the flag holds the parent *process's* session GUID is read off the flag's name
      and one command line, and was never observed to equal a real parent's. A
      disagreement is therefore surfaced as a warning and does **not** veto the pid
      edge; letting an unverified premise disable a working edge would be worse than
      reporting the conflict. `parent_session_guid` is uppercased at parse and
      `session_guid` is not, so the comparison is case-insensitive.

## Dropped from the build list

Roblox's own relayed set ships a **`skill`** tool with these already-written
recipes, so building tools for them duplicates shipped work. Check `skill`
before writing anything new here:

- `rbx-debug` (16,818 chars) - supersedes most of the breakpoint research above.
- `rbx-device-simulator-lua` (46,816 chars) - **device emulator: do not build.**
- `rbx-perf-profiling` - **micro profiler: do not build.**
- `rbx-scene-analysis` - **scene analysis: do not build.**
- `rbx-unit-test`, `rbx-docs-search`, `rbx-create-skill`.

This is the same architecture Chrrxs uses, and now ours too: a long skill read
on demand beats prose in a description paid on every call. The `rsx-*` skills
carry what Roblox's `rbx-*` skills cannot, which is this transport's traps. The
boundary is deliberate: **engine topics go to `rbx-*`, transport topics go to
`rsx-*`**, and the two are kept apart by prefix so neither is mistaken for the
other.

Skills to write next, all currently AGENTS.md-only and therefore invisible to a
tool-using agent: `rsx-write` (write vs update vs insert-asset, and the
`replaceAll` alias), and folding the Studio-launch recipe (baseplate copy plus
`--task EditFile --localPlaceFile`) into `rsx-targeting`, since a Studio with no
place open does not attach to the mesh at all.

## Rejected

- [x] **Fonts: premise disproved.** `FontFamily` is not creatable, absent from
      `ReflectionService`, has no `Enum` entry, and zero instances exist in any
      DataModel - it is a Content type, so `file_type: "font"` cannot yield a
      font instance. Reachable alternative is name-based lookup: 143 `.ttf` and
      `families/*.json` on disk, `Enum.Font` has 53 selectable faces.
- [x] **Creator Store load: authorization.** Chrrxs authenticate to the site
      with cookies; we deliberately do not hold credentials.
- [x] **`get_runtime_logs`: redundant** with `extended_watch_output`.

## Built 2026-09-30, per user rulings

Four rulings, applied in order. No live Studio calls in any of it - the temp
Studio may still be wedged from the fuzz probes, any Studio the agent did not
launch is off limits under the standing rule above, and nothing here needed a
Studio to prove.

**Ruling 1 - no cap raise; descriptions answer what/when/why, the rest goes
in a skill.** No fixed order, per-tool context. The audit asked the question
of all 16 and the answer is that the earlier -52% cut already did the job:
every sentence but two maps to a measured incident. The two cuts ("by
location", 14; "Cached host-side only", 23 - the latter moved a cache line
into `rsx-targeting.md`) funded the one genuine gap the audit found:
`extended_run_tests` (59 chars, no pointer) now routes to `rsx-playtest`
("Green-check only. See rsx-playtest.", 95). Net -2 across the surface:
**2,692 both sides, 8 spare, all 16 pairs byte-identical** (verified
programmatically). Policy going forward: new surface is funded by trimming
under what/when/why, never by raising the cap; the delete tool (~150) still
does not fit. A return-shape pointer for `execute_luau_from_file` was
considered and refused: the trap belongs to the relayed transport, not the
tool, and `rsx-transport` + the runtime note already cover every channel
except the empty-result case.

**Ruling 2 - `wait_for` fixed; play-mode capability not pursued.** The wedge
mitigation (bounded poll await, abort after 3 consecutive hangs with the
restart named) stands on its own - no mode logic changed, no
`datamodel_type` surface changed, play-mode waiting neither fixed nor
removed. The residual live question (is the temp Studio still wedged) needs
the restart + one `nil.foo == 1` probe, which is a Studio operation and is
not done here.

**Ruling 3 - the small batch, judged per item and built where good.** Lock
GUID parsing: built (paired edit). Registry expiry: built (30-day prune on
the write path, both sides). `_RECOVERY`: the DATAMODAL rewrite only - other
codes have no certain text and stay unseeded. `PLACE_NOT_OPEN`: kept with
its reason (compat risk, no gain).

**Ruling 4 - this section.** Gates at close: Python 639 passed + pyright 0;
Node 641 passed + build + typecheck clean; contract regenerated at 2,692.
Left open, not approved: `search_and_read` filter/validation, capture
`INTERNAL_ERROR`, console-claim scoping, the reverse closed-set test, the
raw-identity pin, P1/P0.1/consumer-count dispositions.

## Budget raised to 3,200, and `manage_instance` taught its returns (2026-10-01)

> **Corrected 2026-11-23.** The cap was raised again, to **4,200**, by decision -
> `contract/build_contract.py` holds the number and the three facts it was raised
> for. Every figure below is accurate as recorded at 3,200 and is left as written;
> read them as history of that cap, not as the current budget.

**Ruling (user): raise the cap, do meaningful reductions first, then expand
what is missing.** This reverses the earlier "never raise the cap, trim
instead" - because the cap had started dictating tool *behaviour*.

**Why it was wrong at 2,700:** with 8 characters spare, the only way to say
what `launch` returns was to delete something else. The budget was forcing a
choice between two descriptions when neither was wrong. Concretely: an agent
that does not know `launch` hands back a `studio_id` makes a **second tool
call** to find one. The cap was not costing prose, it was costing round trips.

**The reductions (right to do first):** three descriptions had genuinely
redundant clauses - `extended_studio_identity` said "does NOT survive a
restart, **so treat it as session-scoped**" where the first clause *is* the
second, and `extended_breakpoints` omitted that it toggles.

**What was added,** because it is what an agent needs *before acting* and
cannot get from a skill:
- `extended_manage_instance` - every action's **useful return**, named:
  `list -> mesh[].studio_id`, `launch -> the studio_id it opened`,
  `places -> paths + place_id`, `make_place -> a throwaway path`,
  `stop -> TERMINATES a process`.
- `extended_breakpoints` now says **"Toggles"** - it toggles on registry state,
  so calling it twice leaves you with *no* breakpoint and reports success both
  times. The description is the only always-on place that can prevent that.

**And a code fix the description exposed:** `action=list` returned PIDs and
**no `studio_id`**, making it useless as a first call - the agent had to follow
it with `extended_list_studios` and correlate rows itself. Both sides now return
the mesh rows alongside the process rows. **Not joined, deliberately:** two
Studios on one place both report `"Place1"`, so a name join is a guess, and this
tool has a documented history of reporting a confidently wrong Studio. Handing
back both sides lets the caller use the pair when it is unambiguous and *see*
that it is not when it is not - the project's standing rule against fabricating
a match.

Both `stop`-without-`studio_id` errors now say where the id comes from ("Call
action='list'"), and `parity/errors.json` was updated to match - the contract
pins exact wording, so the paired edit had to update it or the parity test would
fail correctly.

**Cap source moved.** The caps lived as a hardcoded `2700` in two test files
and in `build_contract.py`. The tests now read the generated
`parity/tools.json`, because a second copy of the number is a second number to
drift - the same lesson as the tool counts. An intermediate attempt imported
`parity/build_contract.js` from TypeScript; `tsc` rejected it (does not resolve
from `node/`), so it reads the JSON instead.

**Result:** 2,897 of 3,200, all 16 pairs byte-identical, 642 Python + 644 Node
tests green, pyright 0, typecheck 0.

## Review pass 2026-09-30 (two findings, both fixed with tests)

A reviewer pass over the session's changes found one bug and one stale
docstring, both fixed as paired edits:

- **Python registry prune crashed on truthy non-dict entries**
  (`AttributeError` from `(old_entry or {}).get`, uncaught) while Node
  deleted them - a crash plus a divergence, on a path that runs with every
  refreshing list against a file `_load` explicitly leaves unvalidated.
  Fixed with an `isinstance` guard (drop, never crash), pinned both sides
  ("dropped not crashed on" / "drops non-object").
- **Stale loadstring docstrings** in both waiting test headers, asserting the
  removed design on a safety-relevant mechanism. Rewritten to describe the
  raw-splice + bounded-poll reality. (And the pass caught its own near-miss:
  an edit deleted a `def` line instead of adding a test; restored
  immediately, verified by re-reading before running.)

## Retired 2026-10-01: the live-Studio CI tooling, and how to bring it back

The investigation is over and its tooling is removed, so the repo no longer
carries a cookie-dependent workflow with no way to make it pass. Deleted:

| removed | last commit holding it |
|---|---|
| `.github/workflows/macos-mcp-attach.yml` | `453f646` |
| `.github/workflows/studio-smoke.yml` | `d0883c8` |
| `.github/workflows/validate-cookie.yml` | `453f646` |
| `ci/fixture-baseplate.rbxl` | `f25bba6` |

Restoring any of them is one command, byte-exact:

```
git show 453f646:.github/workflows/macos-mcp-attach.yml
git show 453f646:.github/workflows/validate-cookie.yml
git show d0883c8:.github/workflows/studio-smoke.yml
git show f25bba6:ci/fixture-baseplate.rbxl
```

**The `ROBLOSECURITY` environment was deleted**, which took its secret with it.
It is a live credential with no consumer otherwise, and the cookie it held was
already known to be short-lived. Recreating it needs a fresh cookie, and the
validator that checked one is the second command above.

Kept deliberately:

- **`ci.yml`** - unit tests only, green on Windows and Linux. It never needed a
  Studio. macOS is out of the matrix; see *The gate runs where the runners are*.
- **`studio-bundle-probe.yml`** - the read-only bundle probe. No secret, about 20
  seconds, and it is the tool that would re-check the two structural findings
  (hardened runtime, no `disable-library-validation`) if Roblox ever re-signs a
  bundle. Findings 12 and 13 are worthless without something that reproduces
  them.
- **`TODO.md`** - every measurement, including the retractions.

Nothing in `README.md` or `AGENTS.md` referenced any of the deleted files, so no
doc needed rewriting. `REVIEW-2026-10-01.md` names `ci/fixture-baseplate.rbxl`
once, in a list of what that review did **not** audit - a statement about a dated
pass over the repo, so it is left as written rather than edited to match today's
tree.

### The one thing that would revive any of this

A **self-hosted macOS runner with a real user session.** Not a better cookie, not
a better workflow. All three walls are properties of a hosted runner rather than
of this code: no interactive desktop on the Windows image, a sealed
hardened-runtime bundle with no obtainable app behind it on macOS, and an OAuth2
sign-in needing a browser authorisation a datacentre IP cannot complete. One
machine with a desktop and a signed-in account removes all three at once, and the
first command in the table above then runs unchanged.

## Saving a place: local vs cloud, researched 2026-10-02

The rule now lives in `AGENTS.md` standing rule 6. This is the evidence behind
it, kept separate because the two were very easy to conflate - I did.

**Provenance.** Everything marked `DOCUMENTED` was read from a page I fetched.
Everything marked `MEASURED` I ran. The one item marked otherwise was confirmed
only by a search snippet. **No Roblox API was executed.**

### Two operations, not one

| | destination | gated on | content-validated |
|---|---|---|---|
| **Local** (`.rbxl` on disk) | the filesystem | nothing - or a human | no |
| **Cloud** (`SavePlaceAsync`) | Roblox's cloud | identity + `AssetCreateUpdate` | no |

Neither is content-validated. The deep UGC validation is a *third*, unrelated
thing (below) and it applies to neither.

### Local: no API exists. Ruling: ask the user.

`DOCUMENTED` - the devforum thread is titled *"Add support for a place save API to
save local files in place."* A feature request is the evidence: the API does not
exist. The author's stated workaround is sending keystrokes to emulate Cmd+S /
Ctrl+S, described in the thread as *"flaky so isn't 100% reliable."*

`DOCUMENTED` - the built-in Studio MCP **does** have `user_keyboard_input`, which
is that same keystroke hack as a first-party tool. It does not help. The docs
(`create.roblox.com/docs/studio/mcp`) file it under **"Player input
simulation"**, beside `character_navigation` and `user_mouse_input`. This repo's
own transport notes independently record interaction tools as client-datamodel
only. Two sources agree: it drives the *game*, not the editor chrome, so it
cannot press Ctrl+S in the editor.

So the only reliable local save is the user pressing save. That is a ruling, not
a preference, and it follows from the absence of an API rather than from any
judgement about risk.

### Cloud: `AssetService:SavePlaceAsync` is real and works

`DOCUMENTED` - `create.roblox.com/docs/reference/engine/classes/AssetService`:

```luau
AssetService:SavePlaceAsync(requestParameters: Dictionary?): ()
```

Yields, returns nothing, **Capabilities: `AssetCreateUpdate`**. The page's prose
gives the usage - and this is the one line I could not find anywhere else:

```luau
AssetService:SavePlaceAsync({PlaceId = 1, SaveWithoutPublish = true})
```

`PlaceId` is **optional**; omit it and it saves the currently open place, which
may be a published one. That is the sharp edge, and it is why the rule says ask
first even though the call is one line.

**The place id is not a free variable**, and `TODO.md` records this repo's own
measured rule for it: a *template* place is its `Template_<id>_AutoRecovery_<n>`
id paired with **universe id 0** (`URI_UNIVERSE_ID`), because the real universe
id failed 3 times in 16 with `Error fetching latest place version`. An *unsaved
local* place has **no id at all** - Studio reports `PlaceId: 0`, and the copies
this project makes are named `Baseplate-<n>.rbxl`, for which
`template_place_id()` returns `None` rather than a fabricated id. Never invent
one.

`MEASURED` - from the leaked 2016 engine source
(`SANS3R66/roblox-2016-source-code`, `App/v8datamodel/AssetService.cpp`), which
gives three facts the public docs do not:

```cpp
static Reflection::BoundYieldFuncDesc<AssetService, void()> func_savePlace
    (&AssetService::savePlaceAsync, "SavePlaceAsync", Security::None);
```

- **`Security::None`** - callable from an ordinary script, no elevated security.
  Contrast `AllowInsertFreeAssets`, the one property on the service carrying
  *Roblox Script Security*.
- **It is web-API bound.** The constructor's URL fields - `placeAccessUrl`,
  `assetVersionsUrl`, `assetRevertUrl` - confirm cloud, not local disk. Now
  corroborated three independent ways: docs, engine source, and the absence of
  any local-save API.
- **It is rate-limited**, and this is the bit I did not know before looking:
  `savePlaceThrottle(&DFInt::S...`, alongside
  `createPlaceThrottle(&DFInt::CreatePlacePerMinute, &DFInt::CreatePlacePerPlayerPerMinute)`.
  Per-minute *and* per-player. So it is unsuitable for a tight save loop.

*Caveat: 2016 source. The architecture has clearly been stable, but the specific
`DFInt` constants are not current.*

`DOCUMENTED` - `CreatePlaceAsync(placeName, templatePlaceID, description)`
returns a new place id, same capability, and `templatePlaceID` is **required**, so
a brand-new account has a chicken-and-egg problem.
`CreatePlaceInPlayerInventoryAsync` is deprecated.

### What "UGC validation" actually refers to - and why it is not in this path

`DOCUMENTED` - `create.roblox.com/docs/marketplace/validation-system` is an
**avatar asset** gate: bodies, cosmetics, clothing, accessories, dynamic heads,
makeup, animations. It runs on Marketplace upload via Studio, or via
`AvatarCreationService`. Eight categories: Schema, Mesh geometry,
Texture/materials, Rigging/skinning, Inner/outer cages, Attachments, Dynamic
head, Security/moderation.

Four mechanisms worth having:

- **It is rasterization-based.** "Mesh is completely invisible" and "not opaque
  enough from a given view" come from rendering **six orthographic views** and
  counting opaque pixels. A geometrically valid mesh can fail on silhouette.
- **Custom attributes are banned** on published avatar assets - *"runtime
  key-value pairs that could carry hidden data or scripts."*
- **Skinning is restricted to the official R15 rig**; unauthorised joints are
  rejected because they *"could lead to unpredictable deformations or exploit
  avatar rendering."*
- **HRD/DRD bone animation is gated behind trusted-creator status**, separately.

And the line that settles the conflation: *"Assets that you don't intend to use
for the Marketplace, such as those for in-game use only, do not need to pass the
validation process."*

So `SavePlaceAsync` is in the **same capability class as `CreateAssetAsync`** -
both `Security::None`, both web-API, both gated on creator identity. Neither is
content-validated. The place path asks *"may this identity write to this place"*,
not *"is this place well-formed"*.

Capability taxonomy across `AssetService`, which is the useful part of the surface:

| capability | members |
|---|---|
| `AssetCreateUpdate` | `CreateAssetAsync`, `CreateAssetVersionAsync`, `CreatePlaceAsync`, `SavePlaceAsync`, `PromptCreatePlatformContentAsync` |
| `LoadUnownedAsset` | `LoadAssetAsync` |
| `DynamicGeneration` | `CreateEditableImage/Mesh`, `CreateDataModelContentAsync` |
| `Basic` | `CreateDecalAsync`, `CreateMeshPartAsync`, `CreateSurfaceAppearanceAsync` |
| `AssetManagement` | `PromptImportAnimationClipFromVideoAsync` |

### No MCP exposes any of it

`MEASURED` - searched for `SavePlaceAsync`, `save_place` and `save_*` across the
official repo and four community servers. **Zero hits everywhere**, and a control
query (`execute_luau`, known to exist) returned four hits, so the negatives are
real rather than a silent search failure.

| implementation | place-save? |
|---|---|
| `Roblox/studio-rust-mcp-server` (official) | No - 6 plugin tools: `GetConsoleOutput`, `GetStudioMode`, `InsertModel`, `RunCode`, `RunScriptInPlayMode`, `StartStopPlay` |
| Built-in Studio MCP | No - 34 documented tools, none save a place |
| `drgost1/robloxstudio-mcp` (claims 51 tools) | No |
| `boshyxd/robloxstudio-mcp` (490 stars) | No |
| `Chrrxs/robloxstudio-mcp` | No |
| `hope1026/weppy-roblox-mcp` | No |

> **Corrected 2026-11-23.** The survey above is accurate for its date and is
> left as written. Its row for the built-in Studio MCP no longer holds: that
> server now relays `save_place` - save without publish, optional version
> note, Team Create and local files - announced on the DevForum on 2026-11-20
> (`Studio MCP Server Updates: Video Capture, save_place, and submit_feedback`)
> and present in this box's live catalog on 2026-11-23. Two claims survive: the
> cloud `SavePlaceAsync` path is still exposed by no MCP, and publishing is
> still a manual step.

A global `SavePlaceAsync` code search also showed **unofficial C# bindings** that
already wrap it (`RobloxCS.Types`, `LUSharp`, `roblox-modloader`). Other
ecosystems have surfaced this call; it never reached an MCP.

### Rejected: "saveinstance" scripts

The only mechanism found for writing a **local** `.rbxl` from a live session is a
serializer hook driven by executor-based tooling, which works by ignoring
Roblox's ownership and auth model. **Not a route**, and deliberately not named
here - a reader who needs the exclusion does not need the repository, and naming
it makes this file a pointer to it. Its one diagnostic value is that the local
mechanism is a hook rather than an API, which is why there is no sanctioned
version of it.

### Confirmed only by a search snippet - verify before relying on it

`AssetService:CreateAssetAsync` - *"can only be used in locally loaded plugins
and uploads assets without prompting."* From a search snippet; the fetched page
rendered the signature and a code sample but no prose description, so the
constraint is probably on the page and I did not read it. The confirmed parts
are the signature, the `AssetCreateUpdate` capability, and the
`requestParameters` shape (`CreatorId`, `CreatorType`, `Name`, `Description`;
returns `Enum.CreateAssetResult` plus the new id or an upload error).

### If this is ever needed in CI

Cloud save needs an authenticated Studio with a capability-enabled place, which
is the same OAuth2 wall as the retired live-Studio work - so it is not
CI-reachable. `rbx-dom`, `lune`'s `@lune/roblox` and Rojo write a `.rbxl` with no
Studio and no auth, and remain the only route to disk. Their trap: they operate
on the file, so if Studio holds unsaved changes, the file is stale.

## The tool list is budgeted: three drifts, one gate

`AGENTS.md` states the rule and quotes **no figure**. This section is where the
numbers live, and it is where the history lives. The gate that keeps them honest
is `python/tests/test_docs_freshness.py`.

### The asymmetry that made this possible

Every enforcement threshold in this repo is **derived from the generated
contract**. `test_parity.py` reads `total_description_cap` and
`per_tool_description_cap` out of `parity/tools.json` rather than hardcoding
them, so raising the cap cannot desynchronise the gate. That is deliberate, and
`test_docs_freshness.py` now pins it - a hardcoded cap in `test_parity.py` would
move the failure from the documentation into the gate, where it would be silent.

**The enforcement was never the thing that drifted. The prose beside it was.**
Every failure below is a hand-maintained number disagreeing with a generated one,
and not one of them turned a gate red.

### The three drifts

| # | where | what it said | what was true |
|---|---|---|---|
| 1 | `AGENTS.md` | a total cap of **2,700** | the cap had been raised; the line survived the raise |
| 2 | `TODO.md`, one bullet | **7 characters** of headroom | not the live figure |
| 3 | `TODO.md`, the *adjacent* bullet | **8 characters** of headroom, "both sides" | disagreed with #2 **and** with the contract |

Drifts 2 and 3 are the pair that matters. They are adjacent bullets in the same
section, so the file was not merely stale - it was **self-contradictory**, and a
reader had no way to tell which was current except to go and read the generated
contract themselves, which is the one thing the prose existed to save them from.

The live figures at the time of writing, from `parity/tools.json`:
`total_description_chars` **2,897** against `total_description_cap` **3,200**,
with `per_tool_description_cap` 450 across **16** tools - about **303**
characters spare, roughly two tools' worth. So a contributor reading drift #2
would have concluded the surface was welded shut, and declined to propose a tool
that fitted comfortably.

Note the pattern, because it has now happened to the **tool count** as well, in
two other places. A generated artefact with a hand-written number next to it is
a standing invitation for the second to rot. The fix is not vigilance.

### The gate, and why it encodes no number

The obvious check - assert the prose quotes the live figure - has two defects. It
encodes the number, so it would rot the same way on the next cap change. And it
contradicts the rule the section states, which is that no figure belongs there at
all.

So the gate asserts **the rule, not the value**: no cap-like figure may appear in
the normative section. It contains no threshold of its own, so it cannot drift.
It catches a four-or-five-digit figure (`2,700`, `3200`) *and* a small integer
next to a unit word (`8 characters`, `11 spare`), because drift #2 was a
one-digit number and a four-digit-only detector passes straight over it.

That second pattern was not designed in advance. The negative control caught it:
with only the four-digit rule, poisoning the section with the real
"there are 7 spare" sentence left the detector silent and the control green. The
detector was wrong, not the test - and the control is what made that visible
rather than shipping a gate that watched nothing.

`TODO.md` is **deliberately exempt**. It is a dated evidence log; recording what
a number *was* is its job, and rewriting history to match the present would
destroy the record that makes the drift visible. Only the normative document is
held figure-free.

## The universe id is a function of the place id

### RETRACTED: "the real universe id fails, so never fetch it"

This file, `AGENTS.md`, a code comment and a commit message all carried the
claim that launches with a place's real universe id *"failed 3 times in 16 with
`Error fetching latest place version`"*, and therefore that the API's value was
the one thing not to pass. I repeated it to the user **twice**, unprompted, and
recommended against the change they had proposed.

It does not hold. Re-measured 2026-10-02:

| arm | value | launches | opened on attempt 1 | errors |
|---|---|---|---|---|
| control | `universeId:0` | 6 | **6** | 0 |
| treatment | `universeId:28220420` (what the API returns) | 8 | **8** | 0 |

**14 launches, 14 successes, zero `Error fetching latest place version`.** The
value I called the broken one is the value that worked every time.

### What that establishes, and what it does not

It does **not** prove the two values are equivalent - 14 consecutive successes
cannot establish that, and 0 remains the honest choice for a template place,
which genuinely has no universe context. It establishes that **the failure did
not recur**, and that the only counter-example is a 3-of-16 nobody could
reproduce. Plausibly transient network, a Studio version difference, or a
condition specific to that window.

**The claim is withdrawn; the measurement is not.** It is still the only recorded
failure, and it is still unexplained. What changed is that it no longer supports
a rule.

### Why I was wrong, in a form worth keeping

I asserted a mechanism from a nearby observation instead of re-running the
measurement, and then compounded it: when the API returned `28220420` and the
tests pinned `28220420` as the failing value, I read that as decisive *against*
the proposal rather than as the question to test. The match was real. The
inference from it was not, because the 3-of-16 had never been reproduced and I
treated a historical note as a current fact.

The user's own hypothesis was better than mine: that the failures were a fast
single call rather than a property of the value. Testing it cost fourteen
launches and answered the question in one run.

### The design that replaced it

`build_launch_uri(place_id, universe_id=None)`. **A place's universe is not an
independent parameter - it is a function of the place id.** So the default is
`None`, meaning *ask*, and `resolve_universe_id` fetches it from
`apis.roblox.com/universes/v1/places/{place_id}/universe`.

That is better than defaulting to `0`, for a reason the old comment had
backwards. It previously said 0 must not be a default because *"a defaulted one
is a default in disguise, and it would let a caller inherit the fetch failure by
omission."* But the deeper problem was structural: `universe_id` was a value the
caller had to **already know**, and what people supply by reflex is whatever
their last place's universe was. Deriving it removes the foot-gun rather than
managing it.

Three properties the tests pin, each with a negative control:

- **An explicit value never touches the network.** Otherwise a launch would
  silently depend on connectivity and report a network failure as a bad URI.
- **A response with no `universeId` raises; it never becomes `0`.** Coercing it
  would mean "no universe context" - the exact substitution this derivation
  exists to make impossible.
- **`retries` defaults to 3**, doubling the delay, because a single fast call is
  the failure mode worth designing against on a launch path.

Both implementations changed in one pass. Python's `build_launch_uri` and
`launch_via_uri` are now `async`; Node's take `null` for the same reason and
accept an injectable `fetchImpl`.

**Not verified:** the derivation was exercised against the real API once
(`95206881` → `28220420`, one call, first attempt) but the *launch* it produced
was not re-run, because that means opening Studios on someone's desktop. The 8
launches above used the resolved value; the end-to-end path - call the API, then
launch with what it returned - is not separately measured.

## Place save, revisited: an independent implementation (2026-10-03)

The user went back to the devforum thread behind *Add support for a place save
API* and found `rodeo-rbx/rodeo` referenced from it. MIT, public, 20 stars.

### What it is, and is not

**It is not the excluded category.** It installs a Roblox Studio **plugin**, and
for its `--context elevated` identity it uses **StudioMCP itself**. It drives the
legitimate editor through sanctioned mechanisms. Executor tooling works by
injecting into a running client and ignoring ownership and auth; this does
neither. So rule 6's exclusion does not reach it, and naming it here is fine.

Worth being careful about, because the name invites a snap judgement and I have
already made one snap judgement today that turned out to be wrong.

**DOCUMENTED — the local save is host-side keystroke emulation.**
`rodeo-cli/src/studio_backend/backend.rs:376`, verbatim:

    // fire Cmd+S + wait for mtime + reply with SaveResult

and `rodeo-cli/src/commands/save.rs` requires a `session_guid` — *"Studio was
not launched by rodeo (no session) — save it from Studio directly."*

**DOCUMENTED — there is no plugin-side save.** `rodeo-plugin/src/library/`
contains no `AssetService` or `StudioService` save call. So the confirmed
mechanism is the one rule 6 already named: emulate the keystroke.

### Corrected: the flakiness is in the verification, not the keystroke

`AGENTS.md` rule 6 said the emulation *"is flaky"*, which put the blame on the
mechanism. Comparing the two implementations, the keystroke is the easy part:

| | naive emulation | rodeo |
|---|---|---|
| fires the save | yes | yes |
| **confirms it happened** | **no** | **waits for the working file's mtime to move**, up to 60s |
| on failure | silent | hard error — *"never a silent exit 0"* |
| destination write | — | copies to a `.tmp` then renames, so a failed copy cannot truncate the target |

That is the whole difference, and it is a large one. What makes naive emulation
unreliable is that **nothing observes the result**, so a save that did not happen
is indistinguishable from one that did. This is the same failure class this file
keeps cataloguing, in a different costume: a call that reports success without
evidence — like a silently-ignored `format: "png"`, or a URI launch that attaches
and opens no place.

The mtime discipline is already native here. `build-freshness.test.ts` gates on
`dist/` being newer than `src/`, and `logid` compares log filename stamps against
process creation times. The pattern was present; it was just not applied to saves.

**The instruction does not change.** Still ask the user to save. This is
source-read evidence, not measured here, and an instruction should not move on
someone else's implementation — especially one whose whole selling point is that
it verifies. Building it would be new work on an unverified path.

**Untested by me:** I read the source; I did not run it. Its own tests are real
integration tests (`tests/cli/operations/save.test.ts` launches a Studio, mutates
a place, saves, then reopens the file and asserts the change survived), which is
good evidence, but it is the author's evidence and not mine.

### It independently corroborates a finding this project already had

`rodeo-plugin/src/library/studio.luau:92-93`:

    -- This is the stable studio identity — independent of the launch
    -- session_guid (only owned/launched studios have one) and of
    -- StudioMCP's flaky id.

An unrelated implementation calls StudioMCP's `studio_id` **flaky** and mints its
own per-process identity attribute to route around it. That is this project's own
conclusion — *"`studio_id` is a transport token rather than an identity"* — reached
from the opposite direction, by someone who had no reason to agree.

Worth recording for a reason beyond the fact itself: when a finding about
*Roblox's* surface is reproduced by a third party, it is a property of that
surface rather than of our reading of it. That is a stronger claim than either
project can make alone.

### Not changed by any of this

- **Cloud save is untouched.** `rodeo` is about local files; `SavePlaceAsync` and
  its capability, rate limit and place-id rules stand as recorded.
- **No dependency is being taken.** rodeo is a separate tool with its own plugin,
  its own port, and its own lifecycle. Nothing here is being adopted.
- **Its macOS support is evidence about rodeo**, not about this project, and does
  not move `README.md`'s "macOS supported but unproven" line. That claim is about
  *this* codebase's macOS branch, and one tool working on macOS says nothing
  about whether ours does.

## Field review, 2026-10-02: what is still open

A full session driving the tool against a 94-script place, three live Studios,
`execute_luau` in every datamodel. Verdict: **intuitive in its model, hostile in
its diagnostics** - the verbs are clear and the core primitive is good, but
failure feedback points at the wrong thing often enough that a one-line bug
produced the same opaque error three times and cost two wrong hypotheses first.

Re-checked against the code 2026-10-03. **Six of seven findings are still open.**
The standalone report was removed; this is the durable part.

| # | finding | status, checked 2026-10-03 |
|---|---|---|
| 1 | **P0** - script errors are rooted in Studio's plugin, so the submitted file's line is never reported. `CommandExecution:54` is the same for every call and identifies nothing the caller wrote | **open.** No line offset anywhere in `extensions.py` |
| 2 | **P1** - `get_console_output` is an unbounded rolling buffer; data is lost silently, with nothing indicating truncation | **partly addressed.** `extended_watch_output` added with `pattern` + `max_lines`, which covers the grep half. The silent-loss half is unchanged and **cannot be fixed** - it is a relayed tool, so the 100,015-char ceiling has no marker. Documented in `rsx-transport` instead |
| 3 | **P2** - `execute_luau` vs `execute_luau_from_file`: neither says the file is re-read every call. Measured: no caching. The reviewer spent two turns chasing a cache that does not exist | **open.** `extended_server.py:788` says nothing about caching |
| 4 | **P3** - `execute_luau` returns `Failed to parse command code` on syntactically valid Luau, Client datamodel only, then succeeds unchanged | **open, cause never isolated.** One session's worth of observation |
| 5 | **P3** - `studio_id` is re-minted every launch, there is no alias, and a successful launch still returns `mesh_name: null` | **true and unchanged**, but now documented in `README.md` traps and pinned by the standing rule to re-resolve each session |
| 6 | **P4** - nothing on the surface distinguishes a user's Studio from one an agent launched, so `Play` on someone's working Studio needs a guardrail written by hand | **open.** No `owned_by` or equivalent in either tree |
| 7 | **P4** - Roblox's own error wording passes through with nothing connecting it to consequences: which instance, which script, whether repeating | **open** |

### The symptom list, which is the durable part

Every one of these exists in a consumer's instructions **only** to work around
this surface. They are a cost ledger for the findings above, and they are the
part worth keeping now the report is gone:

| guardrail | works around |
|---|---|
| a byte-identical error across code variants is in your code, not the tool | §1 blame inversion |
| never print bulk data - a ~5 MB `print` wedges the channel until restart | §2 unbounded write |
| the console arrives as one line with literal `\n` escapes | §2 formatting |
| returns truncate at exactly 100,015 characters, silently | return cap, no marker |
| never cache a `studio_id` across sessions | §5 |

**Six rules in one consumer's instruction file, all downstream of this surface.**
Fixing §1 and §2 would let four of them go. That ratio - guardrails bought per
fix - is a better way to prioritise this surface than severity labels alone.

### Do not regress these

- **`extended_wait_for`** - the single most valuable thing in the surface. Being
  unable to sleep inside an agent's runtime is the hardest constraint it works
  under, and this hands back a declarative escape (`os.clock() > 8`,
  `#Players:GetPlayers() >= 1`) *plus* structured diagnostics (`satisfied`,
  `timed_out`, `polls`, `poll_errors`, `settled_repeats`), so a timeout says
  why rather than just failing.
- **Refusing to guess when ambiguous.** An omitted `studio_id` with several
  Studios attached errors out and **names the candidates**; the same holds for
  `list_roblox_studios resolve`. This is what keeps rule 1 cheap to obey.
- **`manage_instance action=stop` returns the pid and how it resolved the target.**
  Rare, and exactly the provenance you want before killing a process.
- **Returning an arbitrary value from arbitrary Luau**, with the caveat that raw
  tables lose array-ness. This is how engine behaviour gets measured instead of
  inferred.
- **The `skill` / `extended_skill` split** - engine skills behind a live Studio
  id, transport skills behind none, ordering dependency stated.

### Priority, if this surface is worked on

1. **§1** - report the script line. Cheapest change, largest effect on accuracy.
2. **§2** - a visible `dropped` count. Not available: relayed tool.
3. **§5** - accept a stable label wherever the id is taken.
4. **§6** - record launch provenance. Deletes a rule from every consumer's
   instructions, and it is the one with a directly observed cost: an agent that
   launched its own Studios could not tell them from the user's.
5. **§3, §4** - two description and error-detail lines.
6. **§7** - annotate Roblox errors with instance path and repeat count.

**Not done, and the reason:** §2's truncation half is a property of a tool this
project relays and cannot extend. The rest are unbuilt because they are a
surface change nobody has asked for, not because they are hard.

## Why no gate can check a skill's claims (2026-10-03)

Sixteen documentation defects were fixed on 2026-10-03, all one shape: a skill
file asserting something the implementation contradicts. The obvious guard is a
gate that greps skill bodies for figures absent from source. **Measured against
the six defects fixed that day, it catches zero of them.**

| defect | would a figures-vs-source gate catch it? |
|---|---|
| `rsx-targeting.md` "47 of 47" logs | **no** - `47` is present in source |
| `logid.py` docstring "44 of 44" | **no** - `44` is present in source |
| `rsx-transport.md` "slices of 120,000" | **no** - `120,000` is present in source |
| `rsx-capture.md` "identical pixels, either is safe" | **not catchable** - attribution, not a number |
| `rsx-discovery.md` "parse error, not a nil call" | **not catchable** - prose about engine behaviour |
| `rsx-breakpoints.md` "`log_expression` must fail" | **not catchable** - a heading, not a figure |

The three figure-level failures share one property, and it is the interesting
part: **the skill and the code agreed with each other and were both wrong.**
`logid.py`'s docstring carried the same bad count as the skill, which is exactly
why the skill looked authoritative. A cross-file consistency check does not just
fail to catch this class - it *rewards* it, since two files saying the same
thing is the property it is looking for.

The defect is a **shared false premise**, and no mechanical check can see a false
premise. Catching it needs something that reads the sentence and the code and
judges whether one supports the other, which is what the subagent verification
pass did and what no test does.

**The two checks that do work, and why neither was adopted.** Both pass clean and
both fire on deliberately broken input, so they are real rather than trivially
true:

1. Every `file:line` reference in a skill body must name a file that exists and
   a line within it. Negative control: `` `extended/nope.py:1` ``,
   `` `capture.py:999999` `` and `` `ok.py:2` `` are all caught - missing file,
   out-of-range line, and ambiguous basename respectively.
2. Every `` `rsx-*` `` a skill names must be a real sibling. Currently zero
   dangling.

Rejected anyway: there were **4 `file:line` refs across 7 files** when this was
written. Re-measured 2026-10-05 there are **2, both in `rsx-capture.md`** — a
test file guarding two references is overhead that reads as safety, which is the
same failure as a gate whose negative control is trivially true. Revisit if the
count grows.

**The blind spot that is real.** Both suites assert only *structure* over skills -
name prefix, frontmatter parses, index smaller than bodies. `test_skills.py` loads
the full text of `rsx-capture.md` and never inspects a word of it. So the gate
surface over skill *content* is empty, deliberately: see above for why it cannot
be filled mechanically.

## The strip's justification, re-derived by running it (2026-10-04)

The repo went Python-only on 2026-10-03 (`e91cdb3`). Its justification: **Node's
remaining gaps were silent-wrong-answer bugs.** That rested on `bd77d97`'s commit
message and a dated narrative in this file - never re-derived. Recorded because the
answer differs from the claim in a way worth keeping.

**How.** A `git worktree` at `bd77d97` on branch `parity`, node v26.4.0, `npm install`,
`npm run build`, `npm run typecheck` (clean), `npm test` (**688 passed, 1 skipped** -
matching `bd77d97` exactly), then `parity/compare_implementations.py`, which exists only
on that branch and is pure static analysis. Worktree removed; `main` never on it.

**What `bd77d97` named, and what each is when executed:**

| named gap | measured | class |
|---|---|---|
| `placeFromCommandLine` truncates at the first space | `dist/extended/platform.js:379`, given `-localPlaceFile "C:\Users\My User\place.rbxl"` returns **`"My"`**; `"C:\Program Files\..."` returns **`"Program"`**. No throw, exit 0 | **silent wrong answer** |
| Node "computes `readOnlyHint` and ships 0 of 7" | 16 tools, **7 carry `readOnly === true`** (`extendedServer.js:858,868`); a wire entry serialises `name, description, inputSchema` only, so **0 of 7 ship** | **safe omission** - an unmarked set reads as "may mutate", which is safe, per Python's own docstring |
| `instance.ts` never imports `logid.ts` | both `logid` mentions in `instance.js` are comments (lines 6, 12); the import at line 28 takes `processRows` from `platform.js` | **honest refusal** |

**1 of 3 is a silent wrong answer.** The justification is overstated; the decision is
not. `compare_implementations.py` measures python `extended/` at 7,642 lines against
node's 6,859, and python tests at 10,471 lines in 38 files against node's 7,309 in 19 -
**5,708 python-only test lines** across 24 subjects node never covered (`typecheck`,
`readonly_hints`, `platform_macos`, `logid_formats`, `relay_guards`, `parent_edge`, and
18 more). Its one-sided-risk section names `split()` semantics as **already having
fired**: python's `split(None, n)` keeps the remainder, JS truncates, and *"every row
came back null"* in the macOS process parser. Same family as the `"My"` above -
whitespace handled differently across two languages, yielding a plausible wrong value.

**The honest statement:** *python was further ahead, and node was exposed to a class of
cross-language bug that had already produced a real defect.* Not *"every remaining gap
was a silent wrong answer."*

**Three claims in the sources above are wrong, recorded so nobody inherits them.**
(1) An earlier reading of this said `readOnlyHint` appears **zero** times in `node/`,
therefore absent - wrong needle, the code says `READ_ONLY_TOOLS` and `tool.readOnly`.
(2) `TODO.md`'s retracted item says `stopProcess(pid)` "has no PID to be given";
`processRows()` returns `pid` straight from `Get-CimInstance Win32_Process`, so the
`studio_id`-to-pid *mapping* is missing, not a pid. (3) The harness's section 5 reports
*"node/dist does not exist - the Node server has never been built here"* - true of that
worktree, false as history.

**Settles against:** re-running the harness on `parity` and finding a fourth gap that
*is* a silent wrong answer, which would make the justification understated instead.

---

## External review of 2026-10-07, verified against source: 8 defects, 5 wrong claims

An outside reviewer produced three write-ups and a 13-question transcript about
this repository. The claims were **not taken on trust**: each was checked against
the source by four independent readers working from disjoint claim sets, and the
disagreements were then resolved against the file. Measured 2026-10-07 by that
verification pass; the code had not changed since `1680942`.

**What the review is worth: roughly half of it.** Five of its specific factual
claims are wrong, two of them flattering to the reviewer and three unflattering
to this repository. That ratio is the reason the verdicts are recorded per claim
rather than the review being adopted or dismissed as a whole.

### Provenance, so a reader can tell whether they are reading the same thing

The review is **not in this repository** and lives in an ephemeral location. The
hashes below pin what was read; if a reader's copy differs, every verdict here
needs redoing.

| file | sha256 (first 16) | bytes | authored |
|---|---|---|---|
| `roblox-mcp-improvements.md` | `fcf2f70e9380e08e` | 2,926 | 2026-10-07 ~14:08Z (zip entry) |
| `roblox-mcp-final-stretch.md` | `99f17c358a4d40b7` | 1,952 | 2026-10-07 ~14:07Z (zip entry) |
| `IMPROVEMENT.md` | `de529f232e75decb` | 10,092 | 2026-10-07 15:08:26Z |
| `full.txt` (transcript) | `4d7c40c3ca8f0132` | 42,308 | see note |
| `…Questions_and_Answers.docx` | `1bed1b1955a827c5` | 19,443 | 2026-10-07 20:10:45Z (internal `docProps`) |
| `mcprevs.zip` | `772dfce147c4406f` | 7,794 | - |

**`full.txt` is not the full transcript.** Its filesystem mtime (23:11Z) is a
*copy* time, not an authoring time, so the `.docx` internal `created` is the only
authoring anchor. And the two disagree on content: both carry **13** questions,
but they are not the same 13. `full.txt` is missing the *"What about for 10?"*
exchange, which the `.docx` contains; `full.txt` instead ends with *"Now give a
download for it"*, which the `.docx` does not. Overlap is 12. A file named
`full.txt` that is missing an exchange is the same defect as a figure named
`total` that is a subset.

*Settles against:* a copy of either document containing the other's extra
exchange. That would mean one was edited after authoring and these hashes
describe an intermediate state.

### Confirmed — real defects, all reproduced at the line cited

| # | defect | evidence |
|---|---|---|
| 1 | **`stop` cannot work on macOS.** `terminate_process` hardcodes `powershell` with **zero** platform branching, so it raises `FileNotFoundError` before killing anything. The platform-aware implementation exists — `platform.terminate` (`platform.py:336-345`) has the `is_windows()` branch and the `kill -9` fallback — and **nothing in `src` calls it** | `instance.py:1262-1272`; only `.terminate(` in src is `client.py:207` `proc.terminate()` on the MCP subprocess, unrelated |
| 2 | **A launch can be attributed to the wrong Studio, and that id then kills a process.** `_identify_launched` route 1 filters only on `studio_id not in before_ids`; the `pid` it was handed is first used at `:856`, *after* route 1 has returned. One concurrent Studio inside the 75s window is credited instead. `launched: True` is returned, and `action=stop` terminates that `studio_id` | `instance.py:823-832`; `extended_server.py:1195→1203`; window `LAUNCH_WAIT=75.0` `:230` |
| 3 | **The event loop is blocked for up to 75s.** `list_studio_processes` is plain `def` (`:127`) called bare from coroutines at `:630`, `:675`, `:1024`; plus `time.sleep(2.0)` at `:727` and a synchronous `urlopen(timeout=10)` at `:448` | **zero** `asyncio.to_thread` in `instance.py` |
| 4 | **`to_thread` is known and not applied where it matters.** `stop` uses it (`extended_server.py:1203`); the launch path (`:1187`) and `resolve_pid_for_studio` (`:1195`) do not | as above |
| 5 | **The `allow_console_write` docstring contradicts its own body.** It states the flag *"declines to touch Studios the caller never named"* (`:885-889`), and eleven lines later the same function loops `for row in ranked` (`:911-916`) — `ranked` is every row with a `studio_id` — writing a join token into each until one answers | both in `_identify_launched` (783-933) |
| 6 | **`stop` has no confirmation and no revalidation.** Schema is 3 properties, no `dry_run`/`confirm`; resolve at `:1195` then kill at `:1203` with nothing between. `_pid_alive` is called only *after* the kill (`:1276`, `:1279`) | `extended_server.py:668-687`, `:1195-1203` |
| 7 | **Early exit is misreported.** `proc.poll()` returns "Studio exited during launch" (`:657-667`) *before* the new-PID scan (`:673`), so a handing-off child is never looked for | ordering only; unverified whether Roblox hands off |
| 8 | **Temp place copies are never deleted, repo-wide.** `mkstemp` + `copyfile` at `:576-579`; no `os.remove`/`unlink`/`rmtree`/`TemporaryDirectory`/`atexit` anywhere references the `"roblox-studio-"` prefix | disclosed at `:565-569` as a known limitation, not a hidden defect |

### Refuted — the review is wrong, and the errors run both ways

| claim | measured | how it was wrong |
|---|---|---|
| "`instance.py` alone **over 1,300** lines" | **1,290** | ten *under* |
| "**40-plus** functions" | **29** (24 module-level, 4 nested, 1 class) | overstated ~40% |
| "About **23,000** lines of Python" | `python/src` = **11,003**; `python/tests` = 10,879 | conflates tests with shipped code; overstates production ~2× |
| "`stop` … **silently grants console writes to any attached Studio**" | `_resolve_by_console_token:1206` passes `studio_id=studio_id` — **one** named Studio | true for the hardcoded `True`, wrong about the blast radius |
| "kills with `kill -9` on macOS" | that function has **no** macOS branch at all | describes `platform.terminate`, which `src` never calls |
| "**Zero stars**" | 1 (`mobogreatthegreat`) | **true when written** — published 07-06, review 07-07 — so this is a claim that aged, not one that was false |

Two figures were **exact** and are recorded because exact agreement is what makes
the errors above credible rather than merely annoying: **756** test functions, and
**16** contract tools matching 16 registered `extended_*` names.

### Two defects found here that the review did not report

1. **`platform.terminate`'s docstring is false.** It claims *"the only place in
   the project that kills"*, while `instance.terminate_process` duplicates the
   logic without the platform branch. So the correct implementation is dead code
   wearing a claim of exclusivity, and the wrong one is live.
2. **`python/pyproject.toml:30` still says "same 720 passed"** — a benchmark
   comment now contradicting the 744 in `docs/HISTORY.md`, and *lower* than the
   756 test functions. Related and also stale: `requires-python = ">=3.9"` is
   declared but `ci.yml` pins **3.12**, so 3.9 is declared and never exercised.

### Correction, same day: this record's author verified one claim against the wrong function

While checking the review, the claim *"the `allow_console_write` docstring
contradicts the code"* was reported as **refuted** — on the grounds that
`_resolve_by_console_token` passes an explicit `studio_id`. That was **wrong**.
The docstring making the claim lives in `_identify_launched` (783-933); the
function inspected was its helper `_resolve_by_console_token` (1180-1255). Both
facts are true; the refutation was of a claim about the wrong function. The
claim is **confirmed** — defect 5 above.

This is recorded rather than fixed silently because the error and its cause are
the useful part: two readers disagreed, and the disagreement was only resolvable
by asking *which function owns the line*, not by re-reading either answer.

### Not verified, and not claimed

- **The competitor-repository findings** (`drgost1` binding `0.0.0.0` with an
  unauthenticated `/api/execute-luau`; `EL4CTEO`'s Host/Origin defences) describe
  **other people's repositories**. The reviewer states plainly that no exploit was
  tested. Nothing here confirms or repeats them. Two of the eight repos were never
  cloned. **These are unverified claims about third-party code and are excluded
  from this record's findings entirely** — not counted as either true or false.
- **The review's Tier-1 proposals** (a POSIX branch, pinning the upstream Studio
  tool surface) are *proposals*, not defect claims, so "confirmed" does not apply.
  One incidental fact was checked: `ci.yml` `matrix.os` is
  `[windows-latest, macos-latest]` — **no Linux job**, as claimed.
- **Whether Roblox's launcher hands off to a child process** (defect 7's
  precondition) was not tested. The code ordering is confirmed; the consequence
  is conditional on a premise this record does not have.

*Settles against:* a run on macOS where `stop` returns `stopped: true`. That
would make defect 1 a harness artefact rather than a real failure.

## The skills were not in the wheel at all (2026-10-08)

`extended_skill` loaded **zero** skills from an installed wheel. Reproduced
before anything was changed: build the wheel, install it into a clean venv,
import and ask.

```
find_skills_dir() -> None
skills loaded: 0
skill names: []
```

The wheel was not broken in an interesting way. It was **correct for what it was
told to package**: `[tool.setuptools.packages.find] where = ["src"]` picks up
`roblox_studio_mcp` and its subpackages, and `[tool.setuptools.package-data]`
named one entry, `py.typed`. The skills lived at the repository root, *outside*
the package, so nothing in the configuration could reach them. The built wheel
had **29 entries, 25 of them under `roblox_studio_mcp/`, and not one markdown
file**.

### Why it was silent, which is the part that matters

`find_skills_dir()` walked up from its own source file looking for a folder
named `skills`. In a checkout that works. In site-packages it walks up out of
the install and finds nothing, so it returned `None` - and `load_skills()`
turned that into `[]`:

```python
root = directory or find_skills_dir()
if not root or not os.path.isdir(root):
    return []          # the shipped behaviour
```

So the tool answered a successful `tools/call` with an empty catalogue. The
docstring directly above it claimed the opposite: *"Walking up rather than using
a fixed relative path is what lets one copy of the skills ship with the package,
and keeps working whether it is imported from the source tree or from
site-packages."* Both halves are false. A walk-up cannot ship anything; only
`package-data` put the files in the wheel, and it was not configured to.

**This is the project's own failure class, not a new one.** An empty result that
reads as a working answer is what `AGENTS.md` exists to prevent, and the suite
had no gate over it because every test ran against the source tree, where the
walk-up always succeeds. A checkout cannot see an install bug. That is the
general lesson: the tests were not wrong, they were **run in the only
environment where the bug is invisible**.

### The fix, and why that layout

The skills moved to `python/src/roblox_studio_mcp/skills/` - inside the package -
with `package-data` extended to `["py.typed", "skills/*.md"]`. One copy, one
place, and it is the place that ships. `find_skills_dir()` now checks the
package's own folder first and keeps the upward walk only as a source-tree
fallback.

**Rejected alternatives, and why:**

| alternative | why not |
|---|---|
| keep `skills/` at the root, add `MANIFEST.in` | `MANIFEST.in` drives the **sdist**, not the wheel. The data would still be absent from the wheel. |
| keep it at the root, use `data-files` | installs to `sys.prefix`, not beside the module. The loader would then need the interpreter's prefix, and a venv and a system install disagree. |
| symlink `python/src/roblox_studio_mcp/skills` -> `../../../skills` | one copy on disk, but setuptools' `package_data` glob does not reliably follow a symlinked directory, and a symlink is the first thing to break on a Windows checkout. |
| copy `skills/` into the package at build time | two copies, and the sync is exactly the failure this project keeps paying for. |

The Reader's note about "no second copy to keep in sync" **survives** the move,
but only because the location moved with it: one copy, inside the package, and
the wheel is built from the package. What does not survive is the claim that a
walk-up could ship it.

### Verified, not asserted

Built with `python -m build --wheel` after the move: **37 entries, 8 of them
markdown**, all under `roblox_studio_mcp/skills/`. Installed into a fresh venv
and imported from outside the repository:

```
find_skills_dir() -> .../site-packages/roblox_studio_mcp/skills
skills loaded: 7
skill names: ['rsx-breakpoints', 'rsx-capture', 'rsx-console',
              'rsx-discovery', 'rsx-playtest', 'rsx-targeting',
              'rsx-transport']
```

Then the failure mode was re-armed to check the second half of the fix: deleting
`skills/` from the installed package and dispatching `extended_skill` through
the real handler. It answers a JSON-RPC **error** naming both locations it
looked in, where the old code answered `skill names: []` with `isError: false`.

The gates now cover both halves from inside the suite: `test_skills.py` builds a
real wheel from a copy of the tree and reads its listing, and imports the
package alone from outside the repository with `PYTHONPATH` stripped and the CWD
elsewhere - the two environments a checkout cannot fake.

*Settles against:* a wheel built from this tree whose listing lacks
`roblox_studio_mcp/skills/`, or an install from that wheel for which
`load_skills()` returns something other than those 7 skills.

---

## External security audit (2026-10-08): 3 shippable findings, 10 lesser ones

An external auditor read all of `python/src` plus tests, contract, `pyproject.toml`
and CI, ran the suite (793 passed), and confirmed five findings with throwaway
PoCs under `/tmp/opencode` — no repo files touched, no Studio contacted. Method
and full text: the auditor's report is the record; what follows is the verdict
table with independent re-verification where it was re-done here.

**Independently re-verified here before recording:** A1 (zero `_confined` refs
in `capture.py`; `extended_capture` in `_READONLY_TOOLS`) and A3 (only a
`startswith("game.")` check, then `local parent = {container}` spliced raw).
Both hold as stated.

| # | severity | finding | status |
|---|---|---|---|
| A1 | HIGH | `extended_capture` writes any host file via unconfined `save_path`, while marked `readOnlyHint: true` | closed (`9e3f7a0`) |
| A2 | HIGH | `allow_outside` turns confinement into a disclosure primitive (`~/.ssh/id_rsa` → `ModuleScript.Source` → model context in two calls) | closed (merged to `main`) |
| A3 | MEDIUM | game-tree paths splice raw into Luau (`local parent = {container}`); place content becomes executed code via search→write | closed (`82acaaf`) |
| A4 | MEDIUM | `stop`: no confirm/dry-run, force-only kill, console-token fallback touches unnamed Studios, `studio_id` is a transport token | closed (see `TODO.md`, 2026-10-09) |
| A5 | MEDIUM | kill target derived from user-writable log files; revalidation re-reads the same spoofable file | closed (see `TODO.md`, 2026-10-09) |
| A6 | LOW | `disabled_tools` honoured by `server.py`, silently ignored by `extended_server.py` | closed (`client.py:304`) |
| A7 | LOW | unbounded reads (`_readline_unbounded`, full-file `read_identity` fallback) | closed (64 MiB cap `client.py:39`, 4 MiB `read_identity` with `read_truncated`) |
| A8 | LOW | progress-token deadline extensions unbounded; relayed descriptions unmarked by origin | closed (600 s absolute `client.py:52`) |
| A9 | LOW | `extended_list_studios` spawns a second proxy per call | closed (reuses the caller's `studio` client) |
| A10 | LOW | `wait_seconds` the one unbounded numeric (`1e9` self-terminates; weak DoS) | closed (clamped to 90 s) |
| A11 | LOW | `_reject_unknown_arguments` exemption covers all relayed tools, not just `screen_capture` as `AGENTS.md` states | closed (AGENTS.md now states the true scope) |
| A12 | — | supply chain clean: stdlib-only true, no secrets/tokens, no install scripts; `apis.roblox.com` fetch validated, agent-unreachable | nothing to do |
| A13 | — | no network surface of its own: no socket/bind/listen anywhere in `src` | nothing to do |

**Deliberately not re-verified here:** B1 (mesh-name attacker control), B2 (macOS log parse), B3 (planted-log-to-kill end to end), B4 (`python/mac_live/`, uncommitted at audit time). Each names its own settling experiment in the report.

**Honest limit (moved from README 2026-12-19).** A human has not reviewed the
audit or these responses. Everything above was done by AI coding agents with
the gates as the only referee, so the claims are verifiable and the verification
is reproducible, but "a person read the report" is not a claim this repository
makes.

**Credit the audit gives that checks out:** `resolve_studio_id` refuses to guess
with candidates (`roblox.py:320-339`); unknown arguments refused before dispatch;
extended names take dispatch priority so upstream cannot shadow them
(`extended_server.py:1684`); the relay guard is awaited and wired (`:1737`); PID
revalidation between resolve and kill is real.

*Settles against:* a `save_path` outside the working directory being refused;
`extended_capture` absent from `_READONLY_TOOLS`; a `target_path` containing a
newline being refused rather than executed.

## The Python floor was never exercised, and the wheel tests skip silently (2026-10-09)

`requires-python = ">=3.9"` was a claim about four interpreter versions that no
job and no local run had exercised. CI ran `os: [windows-latest, macos-latest]`
with no `python-version` matrix, so it tested whatever the runner image shipped
and nothing else.

Measured here, all four present on this box, suite run with
`-o addopts=""` (the venvs lacked `pytest-xdist`, which `addopts = "-n 4"`
needs):

| python | setuptools importable | result |
|---|---|---|
| 3.9.25 | yes | 859 passed, 7 skipped, 233 subtests |
| 3.10.22 | yes | 859 passed, 7 skipped, 233 subtests |
| 3.11.17 | yes | 859 passed, 7 skipped, 233 subtests |
| 3.12.15 | **no** (fresh venv) | 849 passed, **17 skipped** |
| 3.12.15 | yes | 859 passed, 7 skipped, 233 subtests |

**The 10-test gap is a silent skip, not a failure, and that is the finding.**
`test_packaging.py`'s wheel tests are guarded by a `setUpClass` raising
`unittest.SkipTest` when `importlib.util.find_spec("setuptools")` is `None`, and a
class-level skip reports as skipped. Python stopped bundling setuptools into new
venvs at **3.12** - 3.9 to 3.11 still ship it - so every wheel assertion
(licence files, wheel contents, console-script entry point) is *absent* on a
bare 3.12 run while the suite still exits 0.

`setuptools` now appears in `[dev]` explicitly, which is what CI installs.
Without that the new 3.12 job would have been green while checking nothing about
the artifact PyPI actually serves.

The remaining seven skips are environmental and are not gaps: five `pyright is
not installed`, one `needs live Studio`, one `only 2 sections; no index needed`.

## The socket query was the whole cost, and it is now a syscall (2026-10-09)

`attached_pids()` asked Windows which Studio holds the mesh connection on 13469
by running `Get-NetTCPConnection` through PowerShell. Measured here on Windows
Python 3.12, same machine, same moment, both paths returning the same seven pids:

| method | per call | rows read |
|---|---|---|
| `iphlpapi!GetExtendedTcpTable` via ctypes | **31 ms** (IPv4), **89 ms** (v4+v6) | 4,469 |
| `Get-NetTCPConnection` through PowerShell | **27.0 s** | same table |

About **300x**. The query is not the difference - both reach the same kernel
table. The cost is that PowerShell materialises every row as a .NET
`NetTCPConnection` object and then pushes each one through a `Where-Object`
scriptblock, re-parsed per row: 4,469 allocations plus 4,469 scriptblock
invocations to answer a question about one port. The table has been measured at
14,948 rows in the same session, so the absolute figure moves with the machine.

**A first measurement said 14.5 ms and did not hold.** Re-measured under the same
code it was 31 ms for IPv4 and 89 ms with both families. The 14.5 ms figure came
from a probe that read one address family only, and it was quoted in three
docstrings and two test files before that was checked. Corrected everywhere; the
range is what the code now claims, not a constant.

**The trap this writes for, recorded because it nearly shipped.** A ctypes call
whose `argtypes` are undeclared *guesses* the pointer parameter, and the guess
succeeds: the call returns 0 and the buffer reads back as a plausible **one-row**
table with a plausible pid. No exception, no non-zero return. That happened on the
first version of this function and only surfaced because it was diffed against the
PowerShell answer. The struct layouts are also not order-portable - `MIB_TCP6ROW`
puts state and ports *after* the two 16-byte addresses where `MIB_TCPROW` puts
them first - and ports come back in network byte order, so the comparison is
against `socket.htons(13469)`.

**`NativeAndShellAgree`** in `python/tests/test_platform_macos.py` is the parity
test, gated behind `ROBLOX_STUDIO_MCP_SOCKET_PARITY=1` because the slow side
costs 27 s. It is the only thing that would catch a silent struct regression, so
it is written to compare the two rather than to assert a value.

Two smaller wins on the same path, both structural rather than measured: the
witness now reads the AutoSaves lock (a directory listing, no subprocess) before
the socket table, because either witness alone confirms; and `attached_pids`
takes a `studio_pids` argument so a caller asking one membership question about
an already-known Studio pid skips the `Get-CimInstance` enumeration (~1 s) that
the intersection used to pay for. The lock-first ordering is pinned by a test
that fails if the order is swapped back.

*Settles against:* `attached_pids()` still running `Get-NetTCPConnection` through
PowerShell on any path that does not need a filtered list; a struct layout change
that does not trip the parity test.

## Fresh runners could not build wheels: `invalid command 'bdist_wheel'` (2026-10-10)

CI failed all 8 legs while Linux stayed green. The macOS log gave it away in
one line, repeated across 9 errors and 1 failure: `error: invalid command
'bdist_wheel'` from the test's in-process `setuptools.build_meta` call.

The test builds wheels with the *runtime* setuptools - whatever the runner
image ships, because unpinned `setuptools` in `[dev]` is already satisfied by
the bundled copy and pip keeps it. But `requires` (the *build* environment)
already floors `setuptools>=77` for the SPDX license string and
`license-files`. So the build env and the test env disagreed by construction,
and the test env lost: a setuptools with no `bdist_wheel` command.

Verified pieces, not the whole chain (CI's exact bundled version is unknown):
`wheel` 0.48.0 registers `bdist_wheel` under `[distutils.commands]` entry
points (read off the downloaded wheel); setuptools 84 prefers its own module
("never loaded from wheel", read off its `dist.py`), so the package is inert
where it is not needed. And the floor mechanism end-to-end: a 3.9 venv
holding setuptools 69.5.1, after `pip install -e ".[dev]"` with the new
floor, came out at setuptools 82.0.1 + wheel 0.48.0 with the packaging suite
green - the same editable-install path CI takes.

Fix: `[dev]` carries `setuptools>=77` (same floor as the build) and `wheel`
(entry-point rescue). Retracted on the way: blaming the Python version (3.9
legs failed, but so did every other version) and blaming a startup death on
macOS (the legs ran the suite in ~9 s and failed on content, not startup -
timing shapes are not evidence).

*Settles against:* a fresh `pip install -e ".[dev]"` whose packaging tests
fail on `bdist_wheel`.

## One test owned the suite's runtime, and it was a mock (2026-10-13)

`pytest python/tests` measured **71.26 s**, of which **60.07 s was one test**:
`test_skills.py::TestBuiltinSkillRelay::test_no_studio_names_the_fix`. That arm
hands the skill relay a client reporting *zero* attached Studios, and the
handler answers that through `RobloxStudio.resolve_studio_id`, which rides a
**60 s** readiness window (`RESOLVE_TIMEOUT = 60.0`, widened on purpose: a
fresh proxy's Studio uplink lags its handshake by seconds, so an empty mesh is
transient, not a failure). So a fully mocked test paid, in full, a timeout that
exists for a real proxy warming up - to assert an error string.

The window is not the defect, and it was not shortened. The test now rides 0 s
of it: the real resolution path still runs (empty mesh, same raise, same code),
and the window itself stays pinned by `test_core.py::TestResolveReadiness`.

**The rest, by measurement rather than by eye.** cProfile over the pointer
sweep: source-file reads were 0.42 s of a 4.76 s gate; the rest was
**1200 `lstat` calls inside `realpath` (1.23 s)** plus 242 `stat` calls for
name resolution, because this tree is on the **9p bridge** (`/mnt/c`), where
each metadata call round-trips into Windows. Fixed with a per-sweep memo for
the three pure lookups (name -> target, target -> relative, target -> line
count) and a syntactic `relative_to` for source paths that are already
base-joined: 5.24 s -> 1.41 s. The `test_progress.py` delay arms were scaled
from 2.5/1.0/0.8 s of sleeping to ~0.2 s by decoupling each assertion from the
timing it happened to be expressed in.

**Where the remaining ~18 s goes** (11 clean runs, 14.5-21.9 s, variance from
the bridge): the planted-pointer control's `copytree` of this tree over 9p
(3.4-6.0 s, noisy), the pointer sweep (1.4 s), and ~2.5 s of **fixed** cost per
invocation - four xdist workers each importing a 0.3 s package. No single test
is dominant now; the mean is 0.112 s.

**A flake was found on the way and the first fix was wrong.** Halving the
delays to 0.05 s ticks against 0.3 s deadlines made
`test_a_raising_hook_does_not_break_the_call` fail ~1 run in 12 under `-n 4`.
Raising the numbers again would have hidden it; the actual fix was
decoupling - that arm's claim (a raising hook does not break the call) says
nothing about scheduling, so it no longer depends on a tick landing inside a
window. Only `test_progress_extends_the_deadline` keeps a tight ratio, because
there the extension *is* the claim.

*Settles against:* the suite regressing past ~25 s, or a `realpath`-shaped
profile reappearing in the pointer sweep.

## macOS research (2026-10-11): sourced, and most of it still unverified

Three research arms (Studio-MCP usage on macOS, existing-solution comparison,
macOS observability primitives) reported on 2026-10-11. **This is web-sourced,
not measured on a Mac** - provenance is the point of recording it, and the
split below is the one the reports made themselves.

### Tool safety, from our own Windows measurement

`capture_plugin_gui` returns **screen contents at the widget's position, not a
widget render** - Roblox's own tool description concedes this when Studio is
occluded or minimised. Observed on Windows returning the whole screen, and null
when occluded. Roblox's text explains the *kind* of output, not its extent, and
it promises screen contents rather than null, so either the tools changed after
the description (they are new) or minimised and occluded take different paths.
**Not a Windows-vs-macOS difference by construction:** the mechanism is a screen
crop, which no apple ScreenCaptureKit per-window path shares. Deny-listed in
this project's config; `docs/catalog.js` records the behaviour.
*(Update 2026-10-20: both plugin-GUI tools are **no longer offered upstream** -
`capture_plugin_gui` and `list_plugin_guis` were dropped by the 2026-10-15
Studio update, measured. The finding above stands as history, and it is why
the tool was deny-listed before it disappeared. The catalog entry and the
runbook row are gone; see "Upstream surface drifted 30 -> 28" below.)*

### `lsof` for Studio attribution

`lsof -iTCP:<port> -sTCP:ESTABLISHED -t` needs **no sudo for the invoking
user's own loopback sockets** (two independent guides agree; an older Stack
Overflow report of nothing returned was never root-caused). On **Sequoia+** it
is not system-wide ground truth: a MacRumors thread documents `sudo lsof -i`
missing Safari/WebKit traffic that `netstat`, Activity Monitor, tcpdump and
Wireshark all see. Confounder first: `lsof`'s 9-char command truncation and
Apple's `com.apple.WebKit.Networking` rename make a name-grep miss on a healthy
system too, so **match PIDs by number, never by COMMAND**. Two candidate causes
were raised and neither established: UDP/QUIC traffic invisible to a TCP query,
and Safari connections held over a Unix-domain socket. No poster produced a
changelog, a `man` diff, or entitlement proof.

*Consequence for this project:* `platform.parse_ps_row` and
`platform.attached_pids` (the `lsof`) stay **inferred on macOS**. Keep `lsof`
primary but corroborate emptiness with a second primitive.

### Studio logs on macOS

`~/Library/Logs/Roblox` is the strongest-sourced player-log location (a platform
table cross-confirming the Windows `%localappdata%\Roblox\logs` family, where
the per-launch timestamped filename plus `archive/` retention is verified). The
official Roblox Studio-log article **403'd every fetch** and is cited by URL
only. The doc that would have nailed the FLog line format
(`worships/roblox-fastlog-viewer/docs/fastlog.md`) is **404** - repo appears
gone.

So the specific claim this project cares about, that the
`UIThreadNotifier ... for process 'N'` line is present on macOS, remains
**unverified from any fetched source**. `Superwheat/renium` was cited as the
fourth converging piece: the repo **is real** (github.com/Superwheat/renium,
Rust Studio-to-folder sync, verified by direct fetch after a research subagent
wrongly reported it nonexistent), but **only existence was checked - not the
`studio_log_for_process` function** the claim rests on. The marker claim is
therefore still open, and `TODO.md` carries the correction.

### Per-window capture on macOS

`CGWindowListCreateImage` is **deprecated, not removed** (macOS 14 warning
text quoted from a real build log; WebKit tracks moving off it to
ScreenCaptureKit). Replacement is documented and fetched: `SCShareableContent` ->
`SCContentFilter` -> `SCStream`, and the single-frame `SCScreenshotManager`
(macOS 14+). Whether macOS 15 *obsoletes* it outright is **unverified** -
project-specific warnings-as-errors reports only, bodies behind a login.
Permissions are per-app TCC with a full quit-and-relaunch, and Sequoia adds
monthly re-prompts, a persistent orange indicator, and one-session grants. There
is **no permission-free headless path**; MDM pre-authorisation is the only
enterprise bypass found.

*Consequence for this project:* a macOS per-window capture route is
**designable but unbuilt**, and it would need the Screen Recording grant in the
calling binary's name - including for `screencapture -l <windowid>` over SSH,
which must run in the loginwindow bootstrap context
(`launchctl bsexec <loginwindow-pid>`).

*Settles against:* a real macOS Studio log showing (or not showing) the
`UIThreadNotifier` line, and a real `lsof` run there - neither of which this
repository has.

## Live run on a user-opened Studio (2026-10-14)

User put their open Studio in scope and asked for a live test. Read-only tier
plus execute-level reads; no play-mode change, no stop, no pixel capture (the
capture path executes the heaviest code in someone else's open place and its
megabyte inline result buys nothing this run had not already shown).

- Attach: one instance, `Place1`, id `540231d8-...` (freshly minted, as expected).
- State: Edit mode, Edit datamodel only.
- Identity: `0_181877`, `place_id 0`, `game_id 0` — an unpublished baseplate,
  matching the template-recovery profile. The returned note is the corrected
  string (restart non-survival with measured ids), which also confirms the
  running server picked up the current code.
- Console delta (`extended_watch_output`): one line, the baseplate template
  asset load (`asset/?id=95206881`). Otherwise quiet.
- `list_plugin_guis`: 100+ entries (builtin `edit_builtin_*` plus cloud
  plugins), all Edit datamodel. Works as documented; the deny-listed
  `capture_plugin_gui` was not invoked.

*Settles for:* the reviewer's "one recorded live run on Windows" criterion, for
the read tier. Play-mode, pixel-capture, and launch/stop paths remain
unrecorded on a live instance.

### Heavier tiers on the same instance, user idle (2026-10-14)

With the user away from the keyboard, the pixel and play tiers ran against the
same open `Place1` (id `540231d8-...`):

- `extended_capture`: **1406x754 lossless PNG, 731,952 bytes**, valid PNG magic
  in the returned bytes. (Viewport differs from the 1226x756 measured 2026-10-11;
  the window was resized since. Size, not content, was verified - the ~1 MB
  base64 result was not rendered.)
- `extended_run_tests` (defaults, 2 s): `{passed: true, console_lines: [],
  errors: []}` on the empty baseplate.
- Post-run `get_studio_state`: Edit mode, Edit datamodel - the runner's
  `try/finally` stop restored the pre-run mode as documented.

Not run: `stop` (terminates the user's process - never without asking), new
launches (unasked process creation), `save_path` capture writes.

### Full-scope live battery on a throwaway baseplate (2026-10-14, evening)

User-scoped a contentless baseplate (`Place1`, id `540231d8-...`) with "do
anything, including full stop testing". Irreversible steps ordered last. Their
Studio was idle throughout; a second Studio was launched and stopped as the
operator's own instance.

**Pixel paths died mid-session, and it is environmental, not the tools.**
`extended_capture` succeeded once (1406x754 lossless PNG), then failed every
later call with `ERR no contentId` (CaptureScreenshot callback never fires):
with `save_path`, without it after a retry, after ~15 minutes, and on a
freshly launched Studio that had never captured. `screen_capture` on the same
instance hung past the 120 s leg. Meanwhile `execute_luau` (`return 1 + 1`
-> `2`), console reads, and the mesh all work. So the DataModel path is alive
and the compositor path is dead on both Studios - the signature of a Windows
session that stopped compositing (minimised/locked/RDP-away) after the first
capture, not of a code defect. The `save_path` failure was a red herring:
same error with and without it. Unretried pending the display state.

**Launch + mesh, live.** `make_place` + `launch` returned verified:true, pid
14772, fresh id `e7b38e2d-...`; mesh showed both rows with distinct debug ids
(`0_181877` vs `0_181460`). An unpinned `extended_studio_identity` with two
attached refused with both candidates named - the exactly-one rule observed
live. (Unpinned *relayed* calls never reach that rule: their schemas require
`studio_id`, so the client refuses first.)

**Stop on the operator's own instance: full path, graceful.** Dry run reported
pid 14772 via log-command-line match, mesh-witnessed, nothing killed, no token
printed. Real stop terminated via `taskkill /PID (WM_CLOSE)` with
`forced: false` - no save-dialog hang on the temp throwaway - and the mesh
returned to 1.

**Stop on the user-opened instance: correctly refused.** Dry run:
`resolved: false`, "no Studio log mentions place 'Place1'" (File > New carries
no place path for the log route to match), candidates `[20688]`,
`needs_console_write: true`. The real stop returned the same refusal and killed
nothing. Whether the console-token fallback printed is not visible in the
result; `execute_luau` proven alive minutes later means the print path was at
least reachable. This is the route-1 residual live: a Studio the tool did not
launch and whose log names no place cannot be corroborated, so A5 refuses -
working as designed, and the reason user-opened Studios are unstoppable here.

**Two record corrections from this battery.** (1) There is no `confirm`
parameter on stop - schema is action/studio_id/dry_run/place_path only, and no
`confirm` string exists in source. `dry_run` is the sole authorisation
mechanism; "confirm" was plan language that never landed. (2) Today's captures
left one `Payload_*` scratch module per attempt under
`PluginGuiService/RBXCapture` in the user's place, and no delete tool exists
to remove them (TODO:167) - capture litters by construction.

*Still open:* pixel-path retest once the display state is known; completing
the console-token stop on a place-path-less Studio; whether a locked session
explains both outages (one user question covers all three).

### Pixel outage resolved: screen-off, confirmed by retest (2026-10-14/15)

User confirmed the Windows screen was off; with it back on, retested on the
same `Place1`:

- `extended_capture` plain: 1406x754 lossless PNG again. Outage was
  environmental, not the tool.
- `extended_capture` with `save_path`: succeeded, file landed at the server
  cwd (`.../RobloxStudioMCP/live-tier-test.png`, removed after verification):
  valid PNG magic, 1406x754, 731,944 bytes, **no `.part` leftovers**. This is
  the first live exercise of the atomic-write path including the `fdopen`
  failure guard (previously mock-only). The earlier `save_path` failure is
  fully explained by the outage - same `ERR no contentId`, same recovery.
- `screen_capture` (relayed): fast `null`, not the earlier 120 s hang. So the
  hang was the dying session and the null is the steady state: the screen is
  on but Studio itself is not visibly composited (minimised or covered), which
  is exactly the documented null condition. Two different failure modes, one
  tool - worth distinguishing in future reports.

### The delete gap is an interface, not a capability (2026-10-20)

Re-measured after a peer session consulted this repo while scoping a
Linux-side server, and re-scoped because that consultation exposed a framing
error that had been sitting in `TODO.md` unexamined.

**Measured.** `execute_luau` runs arbitrary Luau by design. Upstream's own
description (`contract/upstream_live_dump.json`, the `execute_luau` row) is
about the main thread and chunking; it places no restriction on what the code
may do, and `:Destroy()` is ordinary Luau. Live proof on the user's scoped
Studio, 2026-10-15: `game.PluginGuiService.RBXCapture:Destroy()` removed the
capture scratch, and a follow-up
`game.PluginGuiService:FindFirstChild("RBXCapture") == nil` returned `true`.

**So `TODO.md`'s "No delete tool" was framed wrong.** It read as a missing
*capability*. The capability is present and intended; what is missing is a
*guardrailed interface* - a dry run, an explicit target pin, and refusal when
the path is ambiguous - the same shape `stop` has, where `dry_run` is the sole
authorisation mechanism and there is no `confirm` parameter at all (see the
2026-10-14 live-battery section above). A raw `:Destroy()` arriving as a code
string takes any path with no dry run, no pin and no refusal, so a typo
becomes data loss; and because the intent is inside the code, the tool list
does not show it and neither does the audit trail. That is the whole gap -
which is why the human's correction ("not a workaround, it is the intended
way") landed: the framing, not the capability, was the error.

**Sourced, not measured.** `Roblox_Cloud.place_prune` - a separate project on
this box, owned by another session, not this repo - is described in the live
catalog as "Remove dead instances from a place: empty Folders, optionally
name-pattern leftovers. Dry-run by default." That is precisely the shape
proposed above, already implemented - but for *place files*, not a live
DataModel. Read from the provider's own tool descriptions; **not run here**, so
its behaviour is the provider's claim, not a measurement. The remaining gap is
therefore narrower than `TODO.md` implied: deleting scratch inside a *running*
Studio.

**Two stale figures corrected.** `TODO.md:143` and `TODO.md:284` both carried
"3,104 of 3,200 / 96 chars of headroom", measured 2026-10-14 at `3322893`.
The description rewrites moved it afterwards: `b611d92` took the total
3,126 → 2,705, and `b090bf7` added four missing steering notes back
(→ 2,916). Re-measured 2026-10-20 from `contract/tools.json`: **2,916 of
3,200, 284 chars of headroom**, per-tool cap 450. A ~150-char
`delete_instance` fits the total again (2,916 + 150 = 3,066), so the budget
is no longer the obstacle; what remains is the user decision that a 17th tool
is (TODO:143).

**A third figure, and the method it needed.** `TODO.md:155` paired the schema
size with the description total ("3,091 schema chars against 3,104 description
chars — 49.9%"), so the description half went stale with the others. The
schema half is *not* stale: it is still 3,091, because the rewrites touched
descriptions only. The ratio moved to **51.5%** (3,091 of 6,007) purely
because descriptions shrank by 188 — so the schema is now slightly *over*
half the payload, which the old wording ("about half") understated.

The method was not recorded, so the first attempt measured the wrong thing:
the *full* input schemas come to 12,358 chars and would overstate the schema
side ~4×. The 3,091 figure is the **normalised** schema in
`contract/tools.json` — `sum(len(json.dumps(tool["schema"], sort_keys=True)))`
over the 16 rows. That method was confirmed by running it against the
contract as committed at `3322893`, where it reproduces 3,091 exactly; only
then was it applied to the current contract. Reproducing a number before
comparing it is the whole difference between a corrected figure and a new
wrong one. The method is now written into the item.

### Upstream surface drifted 30 → 28, and the "Windows-only" reason was wrong (2026-10-20)

A peer session asked how a Linux-side server could reach this one. The answer
given — "topology forbids it" — was wrong, and checking it on this machine
corrected two separate claims at once.

**The correction, measured.** `/mnt/c/Windows/System32/cmd.exe` exists and
**runs from this WSL shell** (`cmd.exe /c "echo CMD_WORKS"` → `CMD_WORKS`); it
is simply not on the WSL `PATH`, so a bare `cmd.exe` lookup fails. More
decisively, this project's own MCP config launches the extended server as a
Windows binary from the Linux service: `command:
["/mnt/c/Users/User/AppData/Local/Programs/Python/Python312/python.exe", "-m",
"roblox_studio_mcp.extended_server"]` with `PYTHONPATH:
C:/Users/User/Source/RobloxStudioMCP/python/src`. **A Linux-side server can
spawn this server as a child stdio process and reach the live tree, with
nothing added here.** The `TODO.md` claim "WSL has no `cmd.exe`" was true only
of a bare lookup and false in the sense that mattered.

**The upstream surface changed, and the repo's own grader says so.** The
capture is read-only by construction (handshake + one `tools/list`, no
DataModel touch). Re-run from *this* WSL shell, driving the **Windows Python**
by absolute path — the same invocation the MCP config uses:

```
PYTHONPATH=C:/Users/User/Source/RobloxStudioMCP/python/src \
  /mnt/c/Users/User/AppData/Local/Programs/Python/Python312/python.exe \
  contract/build_upstream.py --live
```

- Two independent captures, a minute apart: **28 tools each, identical name
  sets, identical `server_info`**.
- Against the committed 2026-10-11 snapshot, `compare_snapshot` returns two
  **FAIL** (`capture_plugin_gui`, `list_plugin_guis` — "pinned in the snapshot
  but absent from the live tools/list"), one **WARNING** (`generate_texture`
  gained an optional `model` parameter) and one **WARNING** (`skill`'s
  description length 3011 → 4860, **+1,849 chars** — "the list is paid every
  session, so a large jump is worth a look"). `checked=30, live_count=28`.
- Under this repo's own threshold (`TRANSIENT_MISSING_LIMIT = 3`) two missing
  is a **FAIL**, not the mass-disappearance case a flaky uplink produces — so
  the grader reads this as "Studio dropped them", and its own remedy applies:
  refresh the snapshot if the change is real.

**Why they dropped: a Studio update, with the timeline as the evidence.** The
old dump records its own route — "live tools/list through StudioMCP.exe direct
(WSL: no cmd.exe; equivalent to mcp.bat resolution)" — a *different route*
from today's `cmd.exe /c … mcp.bat`. Route was therefore a confound, and it
was checked rather than assumed: `mcp.bat` resolves to a single
`StudioMCP.exe` under `%LOCALAPPDATA%\Roblox\Versions\version-4f087c32742644ab\`,
whose directory is dated **2026-10-15** — after the 2026-10-11 capture — and
the older version directory is gone, so the old binary cannot be A/B'd now.
The only Studio install present is that one (the sibling
`version-11f155f3450f4c8e` is a *Player* install: `RobloxPlayerBeta.exe`, no
`StudioMCP.exe`). The drop is therefore best explained by the 2026-10-15
Studio update — **supported by the timeline, not confirmed by direct
comparison**, because the old binary no longer exists.

**Acted on, not just recorded.** `contract/upstream_live_dump.json` and
`contract/upstream_tools.json` are refreshed to the 28-tool surface captured
2026-10-20. The `Plugin GUI (relayed)` catalog category and the runbook row
for `capture_plugin_gui` are removed: a catalog that advertises tools the
upstream no longer serves is the "plausible wrong answer" this repo keeps
paying for. The measured findings about those tools (screen contents at the
widget's position, the whole screen, null when occluded) stay above as
history — they were true when measured, and they are why the tool was
deny-listed before it disappeared.

**What a reader should not conclude.** This is *not* evidence that upstream
tool text is stable: `skill`'s description grew 1,849 chars in nine days, and
`generate_texture` gained a parameter. Both are WARNINGs from the grader
precisely because the list is paid on every call of every session. And the
`generate_texture` case has a local consequence: it is **deny-listed in this
project's operator config**, so a disabled tool gained capability while
disabled — the deny-list's rationale deserves a look, not a silent keep.

### Upstream surface drifted 28 → 35, and the Open Cloud release landed (2026-11-05)

On 2026-11-04 Roblox announced an MCP expansion — Open Cloud through
`open_cloud_invoke`, a per-game permission page, and three new skills. The
post was treated as a lead, not a source: what follows is measured.

**Two captures, one Studio update apart.** The committed snapshot pinned a
28-tool surface from 2026-10-20. Both captures are read-only by construction
(handshake + one `tools/list`) and were run with the Windows Python by absolute
path, the recipe in the section above:

- **before** the update, against `StudioMCP.exe` in
  `Versions/version-10df9a8218db45da` (2026-10-30): **34 tools**.
- **after**, against `Versions/version-fee454b8e2094ba9` (2026-11-05 10:41):
  **35 tools**, and the only name-level difference between the two captures is
  `open_cloud_invoke`.

So six of the seven arrived *before* this release — `auto_setup_avatar`,
`create_skill`, `edit_skill`, `generate_avatar`, `generate_scene`,
`list_skills` — and had sat unrecorded since 2026-10-20, because the live
comparison only runs when someone asks for it. The release added the seventh.

**The grader's reading.** `compare_snapshot(committed, live)` returns 7
WARNING `new`, 1 WARNING `description-length`, **0 FAIL**, and no property or
required-set change: additive, and nothing a caller built against the old
snapshot breaks.

**What it costs.** Relayed description text went 26,809 → 34,933 chars
(**+8,124, +30%**), and that list is paid on every call of every session. The
largest single jump is `skill`, 4,860 → 8,997 (**+4,137**), and the cause is
readable in the text: it embeds each enabled skill as a `<name>` entry. Three
of them are the announced `rbx-open-cloud-usage`, `rbx-permissions` and
`rbx-import-asset` — which is also the confirmation that the skills shipped,
taken from the live `tools/list` with no Studio attached. `open_cloud_invoke`
itself is 2,653 chars.

**Re-measured 2026-11-08, and the skill count is a roster property, not a
release one.** `skill` is now 10,013 chars embedding **17 of 17** entries, and
the 35-tool total is 35,807 (**+874** over the figures above). Two independent
readings agree: `list_skills` on a live Studio returns all 17, and
`AssistantDisabledSkills` in
`%LOCALAPPDATA%\Roblox\AssistantSettings\<userId>.json` is `[]` — both
including `rbx-convert-to-streaming` and `rbx-input-action-system`. An earlier
version of this paragraph called those two "disabled on this machine": true
when written, and misleading as recorded, because the embedded set tracks the
operator's roster rather than anything the release fixed. The cost is real; the
specific skill count is not a stable figure to quote.

**Acted on.** `contract/upstream_live_dump.json` and
`contract/upstream_tools.json` refreshed to the 35-tool surface; `docs/catalog.js`
gained rows for all seven, including a new **Open Cloud (relayed)** category;
the `skill` catalog row stopped quoting a count (it said "7 available" against a
live 15); the merged-list comment in `extended_server.py` stopped quoting counts
altogether — that was the third place a count rotted; and `rsx-discovery` now
points at `list_skills` for the roster instead of carrying a closed one.

> **Corrected 2026-11-23, re-corrected 2026-11-24.** Both old names are gone
> from the *exported* surface, but not because the tracker renamed them:
> `ToolNames.luac.s` carries `skill` and `list_skills` in **both** 0.747
> (`785c571294`) and 0.748 (`4f0309a132`). The new names come from the proxy's
> export, gated by `FFlagAssistantMcpRobloxSkillToolNames` (`true` here). A
> default-flag catalog on 2026-11-24 shows `get_roblox_skill` /
> `list_roblox_skills` and no old name. **The earlier version of this note
> claimed the 0.748 disassembly carries the new names and neither old one; that
> was wrong**, and the grep it described had never been run against 0.748. A
> caller on a build without the flag still sees `skill`, which is why the steer
> table and `extended_skill` handle both spellings.
>
> No artifact for this lives in the repository, so re-check it at the source:
> `https://raw.githubusercontent.com/MaximumADHD/Roblox-Client-Tracker/<commit>/
> CompiledPackages/AssistantHarness/<hash>/AssistantHarness/Engine/Providers/ToolNames.luac.s`
> with commit `785c571294` (0.747) and `4f0309a132` (0.748) and grep for `skill`
> and `list_skills`. A capture derived from these files cannot show it: the
> builder rewrites the name through `WIRE_ALIASES` first, so `get_roblox_skill`
> in `contract/upstream_tool_gates_capture.json` is the alias, not the raw entry.

**Measured 2026-11-08, with a published game and a Studio attached** (place
115059942886966, universe 10767424665, full access granted on its Assistant MCP
Permissions page). The scope gate has two tiers: `scopes` passed is checked
before any HTTP, and an ungranted one returns `Could not acquire an Open Cloud
access token: Scope 'X' has not been granted.` — including for a fabricated
name like `foo:bar`, so the check compares the literal string rather than
consulting a vocabulary. Omitting `scopes` calls the endpoint, where a missing
grant is `403 INSUFFICIENT_SCOPE`. Reads that returned 200: universe, place,
game-pass list, user-restriction list. `standard-datastores` returned 403
`INSUFFICIENT_SCOPE` even with `universe-datastores.objects:list` passed — a
scope-name mistake in the probe, not re-tested. Badge, developer-product and
memory-store paths returned 404 with `{"errors":[{"code":0,"message":""}]}`,
which answers path or availability, not permission.

**`files` was exercised, not only read.** The gates fire in a fixed order:
extension first (`files[1].path must be an asset file with one of these
extensions: …`, so `.txt` and extensionless paths never reach the directory
check), then the approved-directory check against
`approvedUploadDirectories` in
`%LOCALAPPDATA%\Roblox\AssistantSettings\<userId>.json`. A real upload then
worked: `POST /assets/v1/assets` with `happy.png` (68,016 bytes, 337×347) from
the approved directory returned 200 with `operations/d366547d-…`, and polling
it returned `done: true`, `assetId 88700585882443`, `assetType Image`,
`moderationState Approved`, `state Active`, `isPublished true`. Read back
independently through the Cloud server's API-key path with the same fields, so
this is not the Studio token agreeing with itself.

**Still not established.** Which Open Cloud endpoints reject the Studio token
outright, as the FAQ claims. One 68 KB PNG went through once — the 5-file /
20 MB / 15-extension caps are still description-only, and no rejected upload was
attempted, so a failure leaving a partial asset is unknown. No mutating endpoint
other than the asset upload was called. `open_cloud_invoke` is also neither
deny-listed nor steered: there is no `extended_*` alternative to redirect a
caller to.

**What a reader should not conclude.** That this release moved the surface. It
moved by one tool; the other six had been live for at least three weeks. The
gate did not miss them because it was wrong, but because nothing samples the
live surface on a schedule — it compares on demand, and nobody had asked.

### Upstream surface drifted 35 → 38, and the Assistant's list is not this list (2026-11-11)

Re-captured with `contract/build_upstream.py --live`. Three additions and no
removals: `generate_animation`, `save_place`, `submit_feedback`. Relayed
description text went 35,807 → 38,535 chars (**+2,728**), which is the whole
cost change — `save_place` alone is 1,330 and `submit_feedback` 855.

**The grader's reading** (`compare_snapshot` against the 2026-11-05 snapshot):
six WARNINGs, **0 FAIL** — three `new` (`generate_animation`, `save_place`,
`submit_feedback`), one `property-added` (`generate_scene` gained an optional
`useMeshGen`), and two `description-length` (`list_roblox_studios` 435 → 608,
`skill` 8,997 → 9,948). No removal, no required-set change, so nothing a caller
built against the old snapshot breaks. The `skill` figure differs from the
10,013 measured on 2026-11-08 from the proxy's own tool cache — same roster of
17, slightly different text, and the point stands either way: it is paid every
session and it grew.

`save_place` changes a rule rather than a list. `AGENTS.md` said local save "has
no API" and to ask the user, which was true when written; the new description
says a file-opened place is written back to that file and a Roblox-hosted one
becomes a new place version. **Not measured** — calling it is a write — so the
rule now says confirm first and names the description as the only evidence.

**The comparison that prompted this.** Roblox Assistant's own enumeration of 37
tools is not the MCP surface. The names only look interchangeable because the
Assistant prefixes `studio_`, and once that is stripped:

| | count | which |
| --- | --- | --- |
| shared | 33 | same name |
| Assistant only | 4 | `from_history`, `ask_questions`, `update_plan`, `complete_todo_items` |
| MCP only | 5 | `list_roblox_studios`, `list_skills`, `open_cloud_invoke`, `screen_capture`, `submit_feedback` |

Neither list contains the other, so a claim about what "the assistant can do"
does not transfer to the relayed surface, or back. The Assistant keeps
conversation-scoped tools no MCP client can call (`from_history` replays earlier
reads), and the MCP surface carries tools its list never mentions. One caveat
worth keeping: the 37 is the Assistant's own description of itself, pasted by
the user — a claim, not a capture, unlike the 38.

### DPI: measured live against an emulated device (2026-11-05)

The question was "how to get the exact DPI from Roblox". Measured on a user-launched
Studio (`Place2`, an unsaved local place, place_id 0), in Edit mode, via
`execute_luau`. The Studio was restored to default (no device active) after each
probe with `StopSimulationAsync`.

**What the engine exposes.** `StudioDeviceSimulatorService` has exactly six members
in this build — `GetDeviceListAsync`, `SetDeviceAsync`, `SetResolutionAsync`,
`SetOrientationAsync`, `GetPixelDensityAsync`, `StopSimulationAsync`. (The member
list in `rsx-discovery.md` previously carried eight names from the client-side
`StudioDeviceEmulatorService` class; those are **not** members of the Studio
service and have been corrected.)

**The read-back.** `GetPixelDensityAsync` returns the per-device **logical** DPI
(raw PPI ÷ scale factor). It requires an active device — with none active it
raises `StudioDeviceSimulatorService: no device is active — call SetDeviceAsync()
first`. Measured:

| device | GetPixelDensityAsync | ViewportSize (logical px) |
|---|---|---|
| ipad_10th_generation | 132 | 818 × 1178 |
| iphone_16_pro | 153.33 | 818 × 1178 |
| 5K (custom, dpi 96) | 96 | 5119 × 2880 |
| average_laptop | 96 | 5119 × 2880 |
| meta_quest_3 | 406 | 687 × 736 |
| samsung_galaxy_tab_S11 | 137 | 687 × 736 |
| iphone_6_Plus | 133.67 | 413 × 735 |

The custom-device rows match the registry's `d<N>dpi` field (5K → 96; the
iPad's 132 matches the earlier measurement). `SetDeviceAsync` succeeds for every
device tested and `StopSimulationAsync` restores the default cleanly.

**What is *not* exposed to game code.** `GuiService.GetRawScreenScale`,
`GetResolutionScale`, `GetAutoUIScaleHundredths` and `GetEffectiveUIScaleHundredths`
all exist in the client API dump but are `RobloxScriptSecurity`; called from
`execute_luau` they raise `The current thread cannot call '...' (lacking
capability RobloxScript)`. `ViewportSize` is in **logical** pixels, so the
physical render size is `ViewportSize × (rawPPI / GetPixelDensityAsync)` —
but raw PPI is not available in-game.

**The one fully-measurable route from inside a place** is to compare the
capture PNG's pixel dimensions (physical) against `ViewportSize` (logical):
`scale = png_width / viewport_width`. That is the only way to recover the exact
DPI scale without Studio or the registry, and it is what `extended_capture`
already produces byte-exactly.

**What a reader should not conclude.** That ViewportSize is the device's
physical resolution — it is the logical resolution, and it does not always update
between consecutive `SetDeviceAsync` calls in one script (some rows above repeat a
previous viewport). And that `GetPixelDensityAsync` is a global: it is undefined
until a device is active.

### `extended_tree_snapshot`: built, and verified against a live Studio (2026-10-20)

A peer session needed a bounded live-tree read. The maintainer's ruling closed
the competing delete-tool candidate (`execute_luau` is the intended way — see
the TODO ruling), which left the slot uncontested, and the tool was built.

**What it is.** `extended_tree_snapshot` reads the instance tree under a path
and returns nodes with their class name and child count, plus flags saying
what was cut. **Not a diff** — the previous snapshot and the comparison belong
to the consumer's store, because this server keeps no state and should not
grow any. The seam is one-way on purpose.

**Measured live, on the user's scoped Studio**, through the Windows Python
driving the Studio proxy (read-only: the walk only reads the tree):

| case | result |
|---|---|
| `game.Workspace`, depth 3, 200 nodes | 9,596 chars, 200 nodes, `truncated=true`, `depth_limited=true` |
| `game`, depth 10, 1,000 nodes | 70,171 chars, 1,000 nodes, `truncated=true`, `depth_limited=false` |
| `game.NoSuchThing` | `ERR NOT_FOUND` → `NOT_FOUND` |
| `game`, depth 10, 2,000 nodes (over the cap) | 99,691 chars, **trailer missing** → `SIZE_LIMIT` |

The last row is the negative control, and it is the one that matters: the
`execute_luau` return channel truncates **with no error**, so a snapshot that
lost its tail would have been handed back as a complete tree. The walk ends
with a trailer line, and a missing trailer is a refusal. Measured, not
assumed: the tool refuses rather than returning half a tree.

**Two things the live run corrected**, which the unit tests could not have:

1. **The truncation point is not the number the capture path quotes.** The
   repository's recorded figure is 100,015 characters (measured 2026-09-30 in
   `extended/capture.py`); the live reply cut at **99,691** characters of
   returned text. The limit evidently applies to the response payload rather
   than the text alone. The guard does not depend on the number - it detects
   the missing trailer - so it is correct either way, but the quoted figure is
   a payload limit, not a text limit.
2. **Real instance names contain spaces.** The tree includes a service called
   `Run Service`, so the *output* paths carry names an *input* path cannot
   address: the input path is spliced into generated Luau and is therefore
   identifier-only (`writer.validate_game_tree_path`, regex-only by design —
   it exists after a PoC-measured injection). The result says so, because a
   consumer that reads `game.Run Service` out of a snapshot and feeds it back
   would otherwise get `INVALID_ARGUMENT` with no explanation.

**The cost.** 168 characters of description; the total went from 2,916 to
**3,084 of 3,200**, leaving **116** — less than a whole tool, so the next
addition has to be funded by trimming. Nothing was trimmed to fit this one.

### The snapshot is canonical: stable, sensitive, hashable (2026-10-20)

A consumer that diffs two snapshots needs three properties, and a tool that
merely *works* does not have them. Measured live on the user's scoped Studio,
each property proved rather than asserted:

| property | what was done | result |
|---|---|---|
| **stable** | two snapshots of an unchanged tree | **byte-identical** — same sha256 (`fa38782064e4…`), full reports equal |
| **sensitive** | one scratch `Folder` added to `Workspace` | digest changed (`21a90aebca19…`), node count 8 → 10 |
| **hashable** | the report serialised with sorted keys | sha256 of the serialised report, 64 hex chars |

And the round trip: removing the scratch `Folder` restored the **original
digest exactly** (`fa38782064e4…`), which is both a second proof of
sensitivity and a proof that the probe left no residue — the read does not
disturb the tree it reads.

**Why this is the property that separates the snapshot from `search_game_tree`.**
The relayed `search_game_tree` already returns flat JSON with
path/className/childSummary, `max_depth` and `head_limit` — an exploratory
reader exists, and a new tree reader would duplicate it. The difference is
that a *search* is filtered, limited, and warns when it truncates, and
truncation that differs between two runs reads as "the tree changed". A diff
input has to be stable in ordering, bounded, and hashable. The snapshot is:
`GetChildren` order is walk order (not sorted, because a canonical read that
silently sorted would hide a reordering), the bounds are enforced rather than
advisory, and a reply that would not fit the return channel is refused
instead of truncated.

Pinned by `python/tests/test_tree_snapshot.py::TestCanonical` (4 tests: same
bytes, different bytes, hashable, and the order is the walk order).

### The file root under a WSL cwd is a UNC path, not `C:\Windows` (2026-10-20)

A peer session was told — and repeated as fact — that a Linux-side adapter
spawning this server "has to use a Windows-side cwd, since a WSL cwd silently
becomes `C:\Windows`". Measured, on this machine, it does not. The claim came
from the peer's own summary rather than from a measurement, which is the same
error the peer corrected elsewhere in the same exchange; this section is the
measurement.

**What the Windows process inherits.** The server spawned from a WSL working
directory (`/tmp/opencode`) starts with

```
cwd: \\wsl.localhost\ubuntu-ai\tmp\opencode
```

— a UNC path into the WSL filesystem, not `C:\Windows`. `file_root()` resolves
to that same UNC path, because the root is the working directory read per
call.

**A file written on the WSL side is reachable, in every path form an adapter
would use.** With `/tmp/opencode/probe.luau` written from Linux, the Windows
process reports the file as existing and readable by all three:

| path form | `os.path.exists` | `_confined()` |
|---|---|---|
| `\\wsl.localhost\ubuntu-ai\tmp\opencode\probe.luau` | true | **accepted** |
| `/tmp/opencode/probe.luau` (WSL-style) | true | **accepted** |
| `probe.luau` (relative) | true | **accepted** |

All three resolve to the same file, so an adapter may use whichever form is
convenient — the relative one is the least to get wrong.

**And the confinement still holds.** A path outside the root is still refused:
`/etc/passwd` resolves to `\\wsl.localhost\ubuntu-ai\etc\passwd`, which is
outside the root, and the call is refused with `CAPABILITY_DENIED`. So a UNC
root does **not** turn the boundary into a no-op: the root moved with the cwd
and the check still compares against it.

**Why it matters to a consumer.** `extended_execute_luau_from_file` confines
the file to the operator's file root, so a Linux-side adapter had a reason to
believe it had to place its `.luau` on the Windows side. It does not: it can
write the file on the WSL side, under the cwd it chose for the child, and pass
the relative path. The remaining advice is only this — **choose the child's
cwd deliberately and record it**, because the file root is that cwd, so the
same relative path means different files under different roots.

No test pins this: the behaviour is WSL-specific (a UNC cwd) and the CI matrix
runs Windows and macOS without WSL, so a test would be skipped everywhere it
could matter. The measurement is recorded here instead.

### CI: three macOS legs cancelled for want of a runner (2026-10-20)

A push of `c4d0ce5` came back `failure` with three macOS legs not green. The
cause was not the code, and the distinction matters because a red run on a
docstring change invites a hunt for a change that did not break anything.

- The three legs were **cancelled**, not failed — no test assertion ran.
- `runner_name` was **empty** for all three: they were never assigned a
  runner. They sat queued for 15 minutes (18:19:28 → 18:34:29) and were
  cancelled at the end of it.
- The five legs that did run — all four Windows, and macOS 3.11 — passed.
- `gh run rerun --failed` put them on fresh runners: **8/8 green**, with no
  code change between the two runs.

The change itself was checked rather than assumed innocent: the docstring
edit adds UNC paths, so the module was compiled under `-W error` (a
`\\<` sequence in a non-raw docstring would be an invalid escape, and a
warning in 3.12 is one release away from an error). It compiles clean.

**What to do next time:** a cancelled leg is not a failed leg. Read
`conclusion` before reading the log — "cancelled" with an empty
`runner_name` is GitHub failing to allocate a runner, and the fix is a
re-run, not a bisect.

### A real CI failure, and the control that proves the fix (2026-10-20)

A later push came back with one leg red — `windows-latest, 3.10` — and this
one was a genuine failure, unlike the cancelled legs above:
`tests/test_progress.py::TestProgressDeadlines::test_silence_still_times_out`,
`1 failed, 945 passed, 4 skipped`.

**What it actually was.** The arm died in its **setup**, not in its claim:

```
MCPConnectionError: Timed out waiting for 'initialize': 0.3s per leg
```

`MCPClient.connect()` applies the client's per-leg deadline to the
`initialize` handshake, and that handshake has to spawn a Python process. The
arm's 0.3s deadline was meant for the *tool call* under test; the fake server
answers `initialize` instantly, so the whole 0.3s went to a cold subprocess
spawn on a loaded runner. The arm never reached its own assertion.

**The fix, and why it is the fix and not a bigger number.** The connect gets
its own budget (`CONNECT_TIMEOUT`), and the call's deadline is restored
afterwards, so the arm still tests a 0.3s deadline where the claim is. This is
the same decoupling this module's other arms already use, for the same reason
(the module docstring records an earlier arm that failed 1 run in 12 for
depending on where a tick landed).

**The control, run rather than asserted.** A fake server that is slow to
start (1.0s before answering `initialize`) was used to reproduce the CI
failure and then to test the fix against the same slow starter:

| pattern | result |
|---|---|
| old (0.3s governs the connect) | **FAILED IN SETUP** — "Timed out waiting for 'initialize': 0.3s per leg", the CI failure reproduced exactly |
| new (30s connect, 0.3s call) | connect OK, and the call **timed out at 0.3s as intended** |

So the fix survives the failure mode *and* preserves the claim: the arm still
asserts that silence times out, rather than passing because the setup got
roomier. Pinned by a cheap guard
(`test_the_connect_is_not_governed_by_the_call_deadline`), which reaches the
assertion only if the connect completed and the call deadline was restored.

**It recurred, so it is a property of the account rather than a one-off.**
The next push (`091d35a`) came back with two macOS legs cancelled the same
way — again `runner_name` empty, again the legs that ran were green — and
`gh run rerun --failed` again put them on fresh runners with 8/8 green and no
code change in between. Two pushes, two cancellations, both macOS-only, both
resolved by a re-run. Worth knowing for two reasons: a red run on this repo
may mean "GitHub had no macOS runner", not "the code is broken", and the
macOS half of the matrix is the unreliable half on this account. The four
Windows legs and the macOS legs that did get a runner have passed every time.

**The one genuine failure in that stretch is fixed separately** — see below.

### The per-instance id: the requested `UniqueId` is gated, and what is readable instead (2026-10-20)

Two sessions asked for the same thing: put each instance's `UniqueId` in the
snapshot's nodes, so a diff can pair by identity rather than by
`(path, occurrence)`. The motivation is sound and measured on their side: a
rename that carried an edit could never be claimed (the content differs
precisely because it was edited), and renaming one of several same-named
siblings shifted the others' occurrence numbering, so a real change was
reported against the wrong instance.

**The requested id cannot be read live, and that is measured, not inferred.**
The repository's record said `game.UniqueId` — the *DataModel's* — is
unreadable under `execute_luau` ("The current thread cannot read 'UniqueId'",
the `RobloxScript` capability). Re-measured on a live Studio, **the gate is
wider than that member**: every instance refuses, with the same message —
the DataModel, three services, three children of `Workspace`, and a freshly
created instance:

```
pcall(function() return inst.UniqueId end)
  -> false  "The current thread cannot read 'UniqueId' (lacking capability RobloxScript)"
```

`GetAttribute("UniqueId")` is `nil` (it is a property, not an attribute), and
`DebugId` is not a valid member (it is a method). So a live snapshot cannot
carry the file's `UniqueId`; that value exists only in a saved place file,
which is the Cloud peer's side.

**What *is* readable is a per-instance identity, and it behaves the way the
diff needs.** `instance:GetDebugId()`:

| property | measured |
|---|---|
| readable | yes, for every instance tried (DataModel, service, child) |
| distinct per instance | yes — `Camera` `0_197807`, `Baseplate` `0_197818`, `Terrain` `0_197828`, `SpawnLocation` `0_197822` |
| stable across a rename | yes — `0_662740` before and after |
| stable across a reparent | yes — `0_662740` before and after |
| stable across two reads | yes |

**It is shipped as `debugId`, not as `uniqueId`.** The field is named for the
id it carries: a consumer that assumed the live id and the file's `UniqueId`
were the same value would pair the wrong instances, silently. It is also
session-scoped — like the DataModel's own debug id — so it pairs two live
snapshots and does not survive a Studio restart.

**The four canonical properties, re-measured live with the id in the node:**
two snapshots of an unchanged tree are **byte-identical** (digest
`da2f84d126ace5c7…` twice); a scratch Folder appearing changes the digest; and
removing it restores the **original** digest exactly. The walk order is
untouched — the id is a field, not a sort key — so a reordering is still
visible. The digest's *value* changes (a new field), its *properties* do not.

**The cost, measured on a live 1,000-node walk of the same tree:**

| | chars | time |
|---|---|---|
| without the id | 76,761 | 61.3 ms |
| with the id | 84,753 | 95.3 ms cold, 65.1 ms warm |

The id is 8 characters (`0_197818`), not a 36-character GUID, so it costs
**+7,992 chars and about +8 µs per node**. The node ceiling therefore does
**not** have to move: a 1,000-node walk still fits the 100,015-character
return channel (85 KB against the limit), though the margin narrows from 24%
to 15%. The read is `pcall`-guarded, so an instance that cannot answer does
not break the walk — it is reported with an empty id, and the report says how
many nodes carry one (`nodes_with_id`, `nodes_without_id`).

**One caveat the requester should know:** a live id and the file's `UniqueId`
are different values in different namespaces, so a live snapshot cannot be
paired with a saved file by id. Live-to-live pairing is what this serves.

### The encoding of absence: a coverage counter can only count what the encoding lets it count

Found by a peer session's rule breaking this repo's shape, before anyone
built against it. The instance: the snapshot's per-instance id was emitted as
an **empty string** when the instance could not answer. A consumer testing
`node.get("debugId") is not None` reads `""` as **present**, and so pairs two
id-less nodes with each other.

**The class, stated properly.** The wrong pairs were not a mistake in the
pairing code - the pairing could have been perfect and the diff still wrong.
The fabricated correspondence was manufactured by the *encoding of absence*.
And the coverage counters could not have caught it: they would have reported
**full coverage**, because by the encoding's own definition every node "had"
an id. **Reporting your own coverage is not the same as being correct, and
the two have to be checked separately.** A counter counts what the encoding
lets it count; if absence is encoded as something some readers call presence,
the counter reports a clean bill of health over a silently wrong diff.

**The fix here:** an absent id is **null**, not `""`. Null says "no id here"
under every reading - `node["debugId"]` gives `None` (and a `KeyError` on a
three-field node stays loud), `.get()` gives `None`, truthiness is false, and
`is not None` is false. The empty string satisfied only the first three. The
report says it in words, so a consumer that reads only the report never has to
infer the rule.

**The consumer-side rule that came out of it, worth more than the fix:** an id
counts only if it is a **non-empty string**. `""`, null and a missing key all
mean "no id to pair on". That is robust across every shape this tool has
published, which turns a version pin into a courtesy rather than a gate.

The general form, for the next time: **when a value may be absent, ask what a
reader who does not know the convention will conclude from it.** An empty
string, a zero, and an empty collection are all values; only null and a
missing key read as absence. The cost of the wrong choice is not a crash -
it is a wrong answer that reports itself as complete.

### The proxy binary has its own six flags (2026-11-23)

`MEASURED`. `mcp.bat -V` prints `StudioMCP 1.0.0 (1bee6fb)` - a build id the MCP
handshake does not carry, which is why `build_upstream.py` records it as
`proxy_version` and `build_snapshot` surfaces it as `proxy.build`.

`mcp.bat -v` logs its own flag loader before the handshake: it parses
`StudioAppSettings.json`, then `ClientAppSettings.json`, and reports
`fast flags loaded declared=6 found=5`. The six declared names sit concatenated
in `StudioMCP.exe` (found with `grep -ao 'FFlag[A-Za-z0-9_]*'`):

- `FFlagStudioMCPCaptureHook` - true
- `FFlagStudioMCPProxyTokenRotate` - **in neither settings file**; this is the missing sixth
- `FFlagStudioMCPTelemetryEnabled` - true
- `FFlagStudioMCPListStudiosFanOut` - true
- `FFlagStudioMCPProxyTokenEnforce` - true
- `FFlagStudioMCPReannounceClientOnReconnect` - true

Three consequences. **The proxy is a layer of its own**, over the Assistant's
registry and relay table: `FFlagStudioMCPCaptureHook` is the proxy-side half of
video capture, and the list-studios fan-out is proxy behaviour rather than a tool
gate. **It reads `ClientAppSettings.json` itself**, so a local override changes
what the proxy offers as well as what Studio runs - which is why a capture is
profile-tagged instead of assumed. And **a declared flag can be absent from every
settings layer**, leaving the proxy's own default as the only value in play and
nothing in `upstream_flags.json` recording it.

## The process list cost a second per call, and most of it was a duplicate (2026-10-22)

Asked: why does the extended studio list take so long. Measured, same machine,
same moment, medians of three:

| step | cost |
| --- | --- |
| `Get-CimInstance Win32_Process` (one PowerShell spawn) | **1.093 s** |
| `_mesh_holders_native` (the ctypes socket query) | 0.094 s |
| `attached_pids()` - ctypes **plus a second process enumeration** | 1.094 s |
| `attached_pids(studio_pids=...)` - ctypes only | 0.079 s |
| `list_studio_processes(attachment=True)` | **2.109 s** |
| `list_studio_processes(attachment=False)` | 0.953 s |

**Two costs, and the bigger one was duplicated work.** The attachment lookup
intersects the socket holders with the Studio processes, and it was computing
the second set with a *second, uncached* PowerShell spawn - the very set the
caller already had. `platform.attached_pids` already took a `studio_pids`
argument for exactly this, documented and unused. Passing it removed a whole
spawn: the warm-cache case went from 1.1 s to 0.08 s.

**The ctypes call was not the suspect.** The user's hypothesis was that the
ctypes socket query was slow; it is 0.094 s against 1.093 s for the process
enumeration, and it is not on the registry list's path at all. It *is* on the
launch path, where the enumeration is read twice - once with the attachment
lookup and once per poll.

**And the enumeration itself did not need PowerShell.** `CreateToolhelp32Snapshot`
enumerates the processes in 0.016 s, and the command line - where the role and
the place file come from - can be read from each process's PEB
(`NtQueryInformationProcess` for the PEB, then `ProcessParameters` and its
`CommandLine`). Measured against the query it replaces, same two pids, same
command lines, creation times matching to the millisecond:

| | median |
| --- | --- |
| the native read | **0.015 s** |
| `Get-CimInstance` | 1.062 s |

**68x, with the same answer.** The end-to-end effect on the tool, measured
through the layer with the change reverted and restored - the negative control,
not an inference:

| `extended_manage_instance(action="list")` | before | after |
| --- | --- | --- |
| first call | 2.827 s | 1.275 s |
| second | 1.983 s | 0.084 s |
| third | 2.751 s | 0.080 s |

`extended_list_studios(refresh=true)` was 0.225 s in **both** runs - it does
not read the process list, so it is the control that shows the change is
specific to the path that was slow.

**The native read declines rather than guessing.** A Studio whose command
line cannot be read would arrive with no role and no place, which is a wrong
answer rather than a missing one, so `_process_rows_native` returns ``None``
and the query answers instead. The native path is used only when it produced
a complete answer.

**Two traps, both paid for in a crash and a wrong answer.** `PROCESSENTRY32W`
carries a *wide* `szExeFile`; declaring it as bytes matches nothing and looks
like "no Studio is running". And `UNICODE_STRING.Buffer` is an **address**:
declaring it as a character pointer makes ctypes dereference it as a string,
and the read of another process's memory killed the interpreter. Both are the
same lesson the socket query records: declare the prototype, or the call
returns something plausible.

**What was rejected, and why.** A persistent PowerShell host was measured at
0.984 s per query - the CIM query is the cost, not the startup, so keeping the
host alive buys nothing. `tasklist` is 0.343 s but carries no command line.
`pwsh` is not installed here. `pywin32` is available in the Windows python,
but it would add a dependency to a package that has none.

## Two Studios on one place, and the launch answered with the wrong one (2026-10-22)

The open item was "route-1 PID tie: name-based check can't separate
same-place Studios; tie the newcomer via mesh PID mapping or console token, or
downgrade `verified`". It needed a live multi-Studio setup, so one was built:
a throwaway place, launched twice.

**The first launch was right.** `place_path` -> `roblox-studio-_91ojr5d.rbxl`,
pid 9484, `studio_id 2b495bf0...`, `verified: true`.

**The second launch named the first Studio.** The same place, a new process
(pid 22116), and the answer was:

```
studio_id: 2b495bf0-be62-4a66-b713-2461dd97b0db   <- the FIRST Studio's id
pid: 22116                                          <- the process it started
verified: (absent)
```

The mesh held two rows with the **same name** and different ids
(`2b495bf0...`, `a4cfdc9b...`), so the launch reported a Studio it had not
started. Every later call on that id would have gone to the wrong Studio.

**The mechanism, read off the code.** The launch polls for the new *process*
every 2 s while the Studio takes ~10 s to open the file and attach. On the
first poll the new Studio has no mesh row yet, so the before/after diff
finds no arrival, and the code fell through to the **name** route - which
compared the launched process's own log identity against the mesh names. The
pre-existing Studio had the same place open, so its name matched, and it was
credited. The route that could not go wrong (the diff) was never reached,
because the retry loop only runs when the identification *fails*.

**The fix, in two parts.** A row that was already attached before the launch
cannot be the newcomer, so the name route now excludes those rows - which
turns the misattribution into a refusal, and the refusal into a retry, and the
retry into the diff answering correctly.

**There is no mesh PID mapping to tie with.** The TODO offered "mesh PID
mapping" as the first option, and it does not exist: a mesh row is
`{id, name}` and a Studio's log states
`{pid, place_path, session_guid, started}`. The two ids are unrelated -
neither is derived from the other, checked against md5/sha1/sha256 of the
session guid - and no log line records a mesh connection. So the tie has to
be at the **process** level: a place name identifies a process only while no
other live process has that place open.

**Which is what `verified` now means.** A credit is verified when every other
live Studio claiming the same place name is already accounted for by a row
that was attached before the launch - so it cannot have produced the new row.
A claimant that *started during* the launch window owns no pre-existing row
and could have produced it, so that case is provisional, with the reason
carried in the answer (`provisional_because`). The ordinary two-Studio case -
the other Studio attached before the launch - stays verified, because the
count lines up: two claimants, two pre-existing rows.

**The limit that remains, stated rather than implied:** a mesh row with no
live process behind it cannot be detected. In practice every mesh row has
one - the mesh is local - so the check sees it.

### The proxy is one serial queue per connection (2026-11-11)

Measured while testing `save_place` under load, and it decides what "simultaneous"
can mean here. A `Promise.all` of six `save_place` calls is **not** six concurrent
saves: each one took 6.5-7.0 s, in the order they were issued, while a
5,000-part spawn took 5.7 s. The saves did not interleave with the spawn - they
queued behind it and only then ran, returning `Saved` followed by five
`NotNeeded` at 0.1-0.2 s each.

Consequences worth knowing before writing a caller:

- **A long `execute_luau` blocks every other tool call.** There is no parallel
  window to save into, so a save cannot land mid-mutation - which is the safe
  failure, but it also means a slow spawn cannot be overlapped with status reads.
- **`Busy` is unreachable from one client**, for the same reason. It needs a
  second client, or the Studio UI's own Ctrl+S.
- **Twenty sequential saves of an unchanged place cost 2.07 s total** (median
  90 ms, max 206 ms), all `NotNeeded`, with no write: the file's mtime did not
  move across them.

The burst left one write: 5,000 identical parts grew the `.rbxl` by 970 bytes
(91,751 -> 92,721), which is compression doing its job rather than a small save.

**Across two clients the queue does not hold.** It is per connection, not per
Studio. Two independent MCP client processes - separate `python.exe`, separate
proxy - calling `save_place` at the same wall-clock instant returned one `Saved`
and one `Failed` (*"Saving the local place file failed. Check the Output window
for details."*) in **4 of 4 rounds** with a dirtying write first, and in the one
ad-hoc attempt before that: **5 for 5**. The file grew once per round, so the
loser's `Failed` does not mean nothing was written - it means that call lost. A
caller who retries on `Failed` writes twice; a caller who treats it as "not
saved" and moves on is wrong about the disk either way.

**`Busy` never appeared.** Not with six calls in one client, not with two
clients racing. Only a running playtest produced it. So the description's
"another save or publish is in progress" does not describe what two MCP clients
see: they collide on the file instead of being refused.

**The collision is `Busy`'s condition, reported as `Failed`.** Studio's own log
carries `Error saving file '<path>' - Another save in progress, please try
again later.` once per losing call: **6 lines for 6 collisions** across the three
races, while the tool reported `Failed` every time. So the state the description
calls `Busy` *is* reachable - it is simply not reported as `Busy`. The file-save
layer returns an error string, and the wrapper maps it to `Failed` with "check
the Output window for details", which is where the actual reason lives. A caller
branching on `Busy` will never see it from a save race; a caller reading only the
status cannot tell a lost race from a failed write.

The same Output had two unrelated lines: `ContentId: rbxassetid://6034281898
failed due to: Asset is not approved for the requester`, which is a content
permission warning with nothing to do with saving, and `auto-recovery file was
created`, which is what a failed save leaves behind. The Studio then shut down
cleanly (`DataModelShutdown`, `RCC: 288`), so the race does not crash it.

### `save_place` reports a translated `filePath` (2026-11-11)

`stress-city.mcp-test.rbxlx` saved to disk - 39,419,248 bytes - and the tool
reported
`filePath=/home/ai/.config/opencode/agent-records/stress-city/stress-city.mcp-test.rbxlx`.
That path does not exist. The file is at
`C:/Users/User/.config/opencode/agent-records/stress-city/`: same tail, different
root, so the reported string is the Windows path with `C:/Users/User` rewritten
to `/home/ai`. A caller that stats the reported path concludes the save failed
when it succeeded - and a caller that trusts the status was right here, which is
the reverse of what this note first said.

**The false negative was mine, and it came from an errored command.** Two
searches came back empty and I read them as absence:

- `timeout 45 find /mnt/c/Users/User -maxdepth 5 -iname "stress-city*"` followed
  by `echo done`. The directory sits 4 levels down and would have matched. With a
  9p `find` under `timeout`, a killed search prints nothing and `done` prints
  anyway, so an empty result and a truncated result are indistinguishable.
- `find /home/ai -name "stress-city*"`, which was correct: the WSL path really
  does not exist, which is what made the wrong conclusion feel confirmed.

The rule this earns: a bounded search whose command can be killed is not a
measurement - check the exit status, and treat "no matches" from `timeout ... |
head` as unknown until re-run unbounded.

### save_place under three clients, and the cloud path (2026-11-11)

**The first control was invalid, and it hid the real variable.** A solo save on
the 39 MB `stress-city` place took **27 ms** and returned `NotNeeded` - a save
with nothing to write, which measures the status check and never touches the
disk. A save that actually writes there takes **4.1-7.5 s**, so "the place being
too big" was dismissed on a measurement that did no work.

**Three clients: every call reports failure and the save still lands.** Three
independent client processes saving at one instant each returned
`Network action PlaceSave.savePlace ... Target is not reachable ... No OnInvoke
handler responded`, all three at **5,075 ms** - an identical figure, so a timeout
rather than a race outcome. The place was written regardless: the file grew
39,419,248 -> 39,461,273 bytes.

**Corrected the same day: one client does this too.** A single client, strictly
sequential - dirty, save, wait for the reply, nothing else in flight - failed
**4 of 16** real saves with a ~5 s `Target is not reachable` timeout (4,082,
5,149, 5,820, 7,450 ms), plus **3 more** that failed in 169-312 ms because the
previous timed-out save was still running. Successful saves in the same series
took 4,351-5,966 ms, so the durations overlap: the same elapsed time ends in
`Saved` or in a timeout depending on something below the tool. Every failure
that could be checked had written the file anyway (markers 201 and 206 present
on disk after the call reported `ERROR`).

So client count is not the trigger; place size is. The two-client result stands
on its own - the loser failed in ~450 ms, before any timeout, which is a real
file-lock collision - but the "1 / 2 / 3 clients" ladder I recorded was
measuring the place's save cost, and the "1 client works" rung was a `NotNeeded`
call that did not test anything.

**The cloud path.** `save_place` on a published, Team Create place returned
`Saved`, `location: "TeamCreate"`, `version: 76`, "Saved to Roblox." That
confirms the description's "saved to Roblox as a new place version", and names a
`location` value the local cases never show.

**The two new anchor passes ran live**, against a probe script inside that place
rather than its own code: `strict: true` refused an rstrip-only anchor with
"matched only after the rstrip fallback, and strict is on", and a `script_read`
line copied verbatim - prefixes included - applied with
`matched_by {0: "prefix-stripped"}`. `replace_all` replaced three occurrences in
one call. One artefact worth knowing: the prefix line used as `new_string`
carried its `NN->` into the script, since only the anchor is stripped - correct,
but easy to do by accident when reusing a read line for both sides.

### A non-Luau call queues a save, and grep carries no prefixes (2026-11-11)

**The serial queue is not specific to Luau.** `extended_capture` is a ~1.1 s
call that runs no user code. Alone, a `NotNeeded` save on the 39 MB place
returns in **95-109 ms** (n=2). Issued while a capture was in flight on the same
connection, the same save returned at **1,167-1,297 ms** - 43-77 ms *after* the
capture reported - so it waited for the capture and then did its own ~50 ms of
work. **3 of 3.** The queue therefore holds for a screenshot call, not only for
an `execute_luau`. That is one non-Luau call type, not all of them.

**Studio's grep excerpt is not numbered.** Raw `script_grep` returns plain text:

    Path: ServerScriptService.AnchorProbe | Line: 1 | local a = return 3

No `NN->` prefix anywhere in the reply, and `extended_script_grep` returns
`"excerpt": "local a = return 3"` unchanged - same text, no strip needed. But
`script_read` *is* numbered (`     1->local function add(a, b)`, measured the
same day), and `script_read` is what the enrichment fallback excerpts from.

So the strip added in `grep.py` is **defensive on the relay path** - this build
sends nothing to strip - and **load-bearing only on the fallback**, which the
text format reaches when a matched line's content comes back empty. Three tests
now pin both paths: a prefixed relay excerpt is stripped, an unprefixed one is
left byte-identical, and a prefixed `script_read` body is stripped before
excerpting.

### Place size, measured against a small place (2026-11-11)

The 39 MB results above needed one control: the same dirty-save loop on a
different place. `make_place` + `launch` gave a **91,061-byte** baseplate, and
ten rounds of (write a script, save) returned **10 of 10 `Saved`** in
**332-2,285 ms** (median 416 ms), growing the file to 91,439 bytes. No timeouts,
no `Failed`.

Against **4 timeouts in 16** saves on the 39 MB place that is a clean split
across a **430x** size difference, so the ~5 s failure tracks the place's save
cost rather than the client count or the connection. The failure is still not a
hard threshold - successful 39 MB saves ran to 5,966 ms while one timed out at
4,082 ms - so it reads as "slow enough to lose a race inside Studio", not as a
fixed cutoff.

**Fourth confirmed "failed but wrote".** After the probe script was destroyed,
the save reported the ~5 s timeout (5,731 ms) and the file nevertheless shrank
39,461,292 -> 39,460,346 bytes with `AnchorProbe` and its marker gone from disk.

### An unattached proxy relays its whole catalog (2026-11-24)

The default surface is a property of an **attached Studio**, not of the proxy
alone. Measured on one connection: a freshly spawned `StudioMCP.exe` (own
process, no Studio open - `list_roblox_studios` on the same connection answers
`{"studios": []}`) returns **49** tools from `tools/list`. That is the same 49
names as `%LOCALAPPDATA%\Roblox\StudioMCP\tools-cache.json`, the proxy's own
catalog.

The override file is **not** the driver in that state: the same capture was run
twice, once with `ClientAppSettings.json` present and once with it moved aside
(sha256 checked before and after the move), and both gave 49. With a Studio
attached and the file parked, the same command gives **41** - and 39 earlier the
same day, before `list_plugin_actions` and `open_plugin` appeared (see the gate
section below).

Three consequences, all of them traps this cost a pass to find:

* **A pin cannot be re-captured without a Studio.** `--live` from a shell with
  no Studio open writes the *unfiltered* catalog into
  `contract/upstream_tools.json` while labelling it `profile: default`. Both
  files were reverted after this was noticed.
* **The doctor used to invite exactly that refresh.** With no Studio attached it
  printed ten `new <tool>: upstream added a tool ... refresh the snapshot to
  record it` warnings, whose fix is the wrong pin. Extra live tools are now
  reported once as `ungraded` when step 3 found no Studio;
  `compare_snapshot(..., studio_attached=False)` carries the rule. A *missing*
  pinned tool still fails there, because nothing filters a detached list.
* **`LOCALAPPDATA` is only half the provenance gap.** With it set to the Windows
  tree, `--live` records `overrides: present` and `absent` correctly (both
  observed). What remains is the Studio: the field can only be honest about a
  capture that had one.

**Confirmed the same day, with a Studio this session launched.** A copy of
`Template_95206881` in Windows temp, launched through `RobloxStudioBeta.exe
--task EditFile`, override file parked (sha256 `5807085f...` before and after),
one instance attached, `--live --profile default` -> **41 tools, `overrides:
absent`, `profile: default`**, and `doctor` reported `OK 1 Studio instance(s)`
plus `OK 41 tools, no drift`. That is the pin now committed: the earlier
39-tool capture is superseded, and the difference is additive
(`list_plugin_actions`, `open_plugin`), which the grading policy treats as a
warning rather than a failure.

**The same split showed up independently, same day.** Seven tools left a
session's catalog - `asset_quality`, `list_place`, `list_plugin_guis` and the four
multi-player ones - which is exactly the override-only set minus
`capture_plugin_gui`; that one is absent from the session for a separate reason -
a client-side deny-list on that operator's machine. Whatever changed that
Studio's flags, the set that moved is the one this capture pair predicts.

**Settles against:** a fresh proxy with no Studio attached that returns 41, or a
Studio-attached capture with the override file parked that returns 49.

### One of the twelve unresolved gates resolves (2026-11-24)

`StudioAppSettings.json` is rewritten by Studio on each start, so the flag
snapshot (captured 2026-11-23) had aged. Re-read on 2026-11-24 (11:17:23Z,
27,972 keys against 27,933): **377 -> 378 flags**, the addition being
`FFlagAssistantActivatePluginTool = true`. That resolves one of the twelve gates
in `contract/upstream_tool_gates.json` that read `default: null` - the ones on
`list_plugin_actions` and `open_plugin` - leaving **eleven**, each named in the
generated file.

The eleven are not a parsing gap. Ten are flags Studio's settings file simply
does not record (`FFlagAssistantAssetQualityTool`, `...AvatarAutoSetupTool`,
`...AvatarGenTool`, `...ListPluginGuisTool`, `...McpListPlaceTool`,
`...MultiPlayerAgents`, `...OpenCloudInvokeTool`, `FFlagDebugLogAssistantUI`,
`FFlagPlaytestVision`, `EngineFeatureAssistantExecuteLuauArguments`), and the
eleventh is a computed `FlagUtils.getIsAnimationGenEnabled()`. Three of the ten
have a **suffixed sibling** in the same file (`...AvatarAutoSetupTool5`,
`...OpenCloudInvokeTool2`, `...ExecuteLuauArguments2`) which is deliberately not
merged: a suffix is a different flag, and merging it would be a guess recorded as
a measurement.

**Corroborated by a capture, not just by a settings file.** A default-flag
capture taken later the same day - a Studio this session launched with
`ClientAppSettings.json` parked - relays **41** tools: the 39 above plus
`list_plugin_actions` and `open_plugin`, which are exactly the two tools this
flag gates in the map. That is consistency, not the flip test: it shows the relay
table and the recorded default agree, and it does not prove the flag is the only
thing deciding them.

Resolving the rest is the method the flags builder already names - flip one flag,
diff `tools/list`. It needs a Studio and a launch per flag.

**Settles against:** a settings file that records one of those names exactly, a
flip that shows a suffixed sibling really gates the tool, or a default-flag
capture that relays the two plugin tools while this flag reads anything but
`true`.

### Beta features are per account, and they do not decide this surface (2026-11-24)

Two reads of Studio's **Beta Features** dialog, same build, different accounts:

* **This machine's account** - *Animation Generation in Assistant* on,
  *Playtest Agent* on, *Auto-Enable Upcoming Features* on.
* **An account that has never opened a place** - *Animation Generation in
  Assistant* **on**, *Playtest Agent* **off**. This is the strongest baseline
  available: a brand-new account with no place history, so the default-on set is
  not something Studio derived from local use. Whether it survives opening a
  place is not established.

So the beta set belongs to the account, not to the build, and a never-used
account does not start empty. **Confirmed by the account owner on 2026-11-24**:
the toggles are per account. That is testimony rather than a measurement this
tree can reproduce - no file here carries the set, and the settings file is
silent on it, which is why the limit is stated rather than papered over.

**What that does not mean is that betas explain the relayed surface.** Reading
the two tools the dialog names, in `contract/upstream_tool_gates.json`:

| tool | relay cell (external) | relayed | reading |
|---|---|---|---|
| `generate_animation` | `FFlagAssistantAnimationGenEnableExternalMCP`, recorded `true` | yes | the relay layer offers it; no beta is needed to explain it |
| `look` | `never` | no | offered to no MCP client on any account, whatever `FFlagPlaytestVision` says |

An earlier version of this section claimed both as beta effects, and called
`look` "relayed while its only gate is unrecorded". **Both were wrong**: `look`
is not relayed at all, and `generate_animation` is explained by a recorded relay
flag. A name match is not a mechanism, and the relay cell is where the answer
actually lives.

What the settings file *can* see of a beta is its rollout flags, not the
account's choice - all three are recorded:
`FFlagAnimationGenerationInAssistantBetaFeature2 = true`,
`FIntAnimationGenerationInAssistantBetaFeatureRolloutPercent = 100`,
`FStringAnimationGenerationInAssistantBetaFeatureUrl` (a devforum URL).

What remains genuinely unexplained: two pinned tools whose relay cell names flags
that nothing records - `generate_avatar` (`FFlagAssistantAvatarGenTool`) and
`open_cloud_invoke` (`EngineFeatureAssistantExecuteLuauArguments`,
`FFlagAssistantOpenCloudInvokeTool`). Those, not the two betas in the dialog, are
the candidates for a switch outside the settings file - though Roblox's own docs
list both tools (see *What Roblox's own docs say*), so "unrecorded" says nothing
about whether the tool ships.

**The account's beta choice is recorded nowhere local, at any stage.** This
environment's secrets gate refuses to read `AssistantSettings/<userId>.json`
directly, so the files were supplied for inspection on 2026-11-24. The
never-opened-an-account's file was `{"AssistantSkillsCloudMigrated": true}` (44 B).
The file is **not append-only** - keys come and go between starts:

| stage | size | what changed |
|---|---|---|
| account created, no place | 44 B | `AssistantSkillsCloudMigrated` alone |
| place opened, MCP server off | 100 B | +`integrations: {integrations: []}` |
| MCP server enabled, prompt sharing off | 259 B | +`mcp-server.enabled: true`, `mcp-prompt-sharing.enabled: false`, `AssistantMcpCaptureHooksInstalled: false` |
| place start, MCP already on | 211 B | `integrations` back, `AssistantMcpCaptureHooksInstalled` gone |
| new start, default flags | 155 B | `integrations` gone; the two `mcp-*` keys and the migration flag remain |

So `AssistantMcpCaptureHooksInstalled` is per-install state that does not
survive a start, and `integrations` is written when the list is populated rather
than re-created empty on every launch. Across these five files the only keys
present at every stage are `mcp-server.enabled`, `mcp-prompt-sharing.enabled`
and `AssistantSkillsCloudMigrated`.

The used account's file adds the local preferences and the tool state
(`AssistantDisabledSkills: []`, `AssistantModeToolStates: {Agent: {execute_luau:
true}}`, `AssistantEnabledSkills` with six `rbx-*` names,
`approvedUploadDirectories`, `UseElevatedCapabilities: false`), plus the disabled
`RSX` integration.

**No beta key appears at any stage, including after a place was opened.** So the
dialog is not merely the best local evidence of the beta set - it is the only
one, and "did the set survive opening a place" cannot be answered from the file
at all.

The account-level switches that *are* recorded locally, none of them a beta:

| key | value here | what it decides |
|---|---|---|
| `mcp-server.enabled` | `true` | the Studio MCP server toggle the doctor's FIX names |
| `AssistantModeToolStates` | `{Agent: {execute_luau: true}}` | the per-mode allowlist - "may this model call it in this mode" - which the gate map deliberately excludes |
| `AssistantDisabledSkills` | `[]` | which `rbx-*` skills the Assistant hides |
| `integrations` | one `RSX` entry at `http://127.0.0.1:8765/mcp`, `disabled: true` | external MCP wiring, not the relay table |

What an MCP client is offered is still the relay table's answer, and the per-mode
allowlist is a different question; that boundary is why the gate map exists.

**Settles against:** a copy of the surface captured with only the two dialog betas
changed that adds or removes a pinned tool, or one of those two unexplained gates
resolving to a name the settings file records.
### What Roblox's own docs say (checked 2026-11-26)

Not a measurement of this machine: `Roblox/creator-docs`, `content/en-us/studio/mcp.md`
and `.../mcp-open-cloud.md`, read from `raw.githubusercontent.com/Roblox/creator-docs/main`.

* **Both unexplained tools are documented product surface.** `mcp.md` carries a row
  each for `generate_animation` ("Generates an R15 animation from a text prompt, or
  converts an existing R6 animation to R15 from its asset ID") and `generate_avatar`
  ("Generate a new rigged, animatable R15 avatar"). So the unrecorded relay gates
  (`FFlagAssistantAvatarGenTool`, `FFlagAssistantAnimationGenTool`) are a fact about
  this machine's settings file, not evidence that either tool is experimental.
* **`open_cloud_invoke` is first-class in the docs too**, with per-game permissions
  stored on the account ("Only you can change your permissions. Your client can't
  enable them on its own"), which matches a tool relayed while
  `FFlagAssistantOpenCloudInvokeTool` records nowhere.
* **The docs lag the skill rename.** `mcp.md` still lists `skill`, not
  `get_roblox_skill` / `list_roblox_skills` - independent support for the finding
  that the new names are the proxy's export rather than a rename in `ToolNames`.
* **One row contradicts the shipped schema.** `mcp.md` says `screen_capture` "can
  also record video" during a playtest; the live `screen_capture` takes only
  `capture_id`, `camera_position`, `look_at_position` and `studio_id`, and its own
  description sends motion to `video_capture` - a separate tool taking
  `datamodel_type`, `is_start`, `studio_id`. The repo's steer ("motion is not
  here") matches the schema, not the docs page.
* **Provenance cross-check.** The tracker's `roblox` branch head is `4f0309a13265`
  (2026-11-17) and its `version.txt` reads `0.748.0.7481526` - the build installed
  here. So the `0.748` commit the gate map's provenance cites is the tracker's
  current head, not a stale branch.

**Settles against:** a `mcp.md` revision that drops those rows, or a `screen_capture`
schema that grows video parameters.

### The relayed text shrank while the surface grew (2026-11-28)

The open item has been re-measured by hand four times. It now has a recorded
number instead.

| capture | tools | description chars | source |
|---|---|---|---|
| 2026-10-11 | 30 | 25,798 | `684cb16` |
| 2026-10-20 | 28 | 26,809 | `a1eb317` |
| 2026-11-05 | 35 | 34,933 | `e0b5d10` |
| 2026-11-11 | 38 | 38,535 | `cbed7c6` |
| 2026-11-28 | 41 | 33,695 | `ac9862e` |

**The last row runs against the item's own premise.** Three more tools, and
4,840 fewer characters: `skill` (9,948) and `list_skills` (169) became
`get_roblox_skill` (345) and `list_roblox_skills` (2,842) - the rename moved the
embedded roster out of the fetch tool. Net -10,117 removed, +4,660 added
(`list_roblox_skills` 2,842, `video_capture` 911, `get_roblox_skill` 345,
`open_plugin` 324, `list_plugin_actions` 238), and retained tools grew 617, for
38,535 - 10,117 + 4,660 + 617 = 33,695.

So "upstream text grows" is not a trend, it is a risk with a shape: **one tool
can carry a session's budget** (`skill` was 26% of the whole surface at
2026-11-11) and the largest entries move for reasons that have nothing to do
with tool count. No cap in this repo governs it - the 4,200 limit covers this
package's own extended descriptions - so the number is recorded rather than
enforced: `contract/upstream_tools.json` now carries
`description_chars_total`, and the doctor prints it beside "no drift".

**A client-side deny-list hides some of these tools on an operator machine.**
Membership is that operator's MCP client configuration, outside this repository,
so this record carries neither the names nor the effective count - only the
surface Studio relays: 41 tools, 33,695 chars.

Two corrections to the TODO entry: `capture_plugin_gui` is not "gone upstream" -
it is absent from the *default* surface and present with this machine's overrides
(gate `FFlagAssistantListPluginGuisTool`), which is why the 49-tool override
capture lists it; and the deny-list entry for it is therefore moot for the pin,
not for every surface.

One limit the same run exposed, and it is the unattached trap one state over:
with a Studio attached **and this machine's override file active**, the proxy
answers 49 and the doctor grades the eight extras as `new` - it cannot read the
flag file, so it cannot tell an override-only tool from an upstream addition. The
warning now says so and points at a default-flag capture, because refreshing from
an overridden surface is how the pin would become one box's flags.

**Settles against:** a capture whose total falls while its tool count also falls,
or a `skill`-sized description appearing on a surface that then totals under
30,000.

### The throwaway-place lifecycle, run live (2026-10-20, moved from TODO)

**Measured end to end.** The lifecycle was exercised live on 2026-10-20: `make_place` writes one `mkstemp` entry (`roblox-studio-*.rbxl`) into the platform temp dir, `action=launch` opens it with `--task EditFile --localPlaceFile`, and `cleanup_throwaway_place` removes it. The whole chain was run on 2026-10-20 to measure the per-instance id (the attached Studio was closed, so an instance of my own was launched for it): `make_place` → `C:\Users\User\AppData\Local\Temp\roblox-studio-0lccqtzr.rbxl`; `action=launch` → pid 20916, `verified: true`, mesh name `roblox-studio-0lccqtzr.rbxl`; `action=stop` with `dry_run: true` first (resolved by the mesh name against the process's own log command line, `would_stop: true`), then the real stop (`stopped: true`); `cleanup_throwaway_place` → True, and the file was confirmed gone. The scratch instances the probes left behind were removed in the same session, and `RobloxStudioBeta.exe` was confirmed to have no process left.

**The standing obligation is unchanged and is now a stated rule, not a note:** a place made by `make_place` is a *file the caller owns*, and nothing deletes it automatically — the caller deletes it with `cleanup_throwaway_place`, which refuses to remove anything it did not make (not a `roblox-studio-*.rbxl` name, not in the platform temp dir, already gone, or still held open by Studio). The helper's guard is unit-tested (`test_throwaway_cleanup.py`); this entry records that the live path around it works.

### The 39-tool pin, and the Studio that produced it (2026-11-24, moved from TODO)

Captured from a Studio this session launched with `ClientAppSettings.json`
moved aside; backup kept, file restored, Studio stopped afterwards. Against
49 with overrides: ten tools were override-only and are gone (`asset_quality`,
`capture_plugin_gui`, `list_place`, `list_plugin_actions`, `list_plugin_guis`,
`open_plugin`, four multi-player), and `video_capture` stayed. The dump
records `overrides: unknown`, not `absent`, because the capturing shell had no
`LOCALAPPDATA` - the profile was explicit and the file's absence was checked
by hand, but the field cannot vouch for it and does not pretend to. That gap
is now closed for future captures: `--live` writes `profile` into the dump, so
intent and verifiable state are both recorded (added after review). `docs/catalog.js` gained
`video_capture` / `get_roblox_skill` / `list_roblox_skills` and lost the two
dead skill rows; the gate map re-joined to 39 relayed; `doctor` reports
39 tools, no drift.
**Corrected in the same pass:** the skill rename is not a `ToolNames` change.
Both 0.747 and 0.748 carry `skill` / `list_skills`; the proxy exports
`get_roblox_skill` / `list_roblox_skills` behind
`FFlagAssistantMcpRobloxSkillToolNames` (true here). An earlier note claimed
the 0.748 disassembly held the new names - it never did, and that grep had not
been run.

### The FLog formats were already read (2026-11-28, moved from TODO)

**The open item was stale: this parser already reads all four FLog shapes.**
Measured by feeding one PID line - `Constructing UIThreadNotifier for process
'16240'` - to `parse_identity` in each prefix shape:

| shape | line prefix | `classify_line` | `pid` |
|---|---|---|---|
| type 4 | `2024-04-13T01:10:24.830Z,0.830709,6c08,6 [FLog::Output]` | `type4` | 16240 |
| type 1 | `1712972981.05664,7fb4,6 [FLog::Output]` | `type1` | 16240 |
| type 2 | `1712972981.05664,7fb4,6` (no channel marker) | `type2` | 16240 |
| type 3 | `0.499384 6c08:` | `type3` | 16240 |

**The negative lookahead was never the cause**, and it is left in place. Types 2
and 3 lost the PID because `_PID_RE` required a literal `UIThreadNotifier]`
before the message, so a line without the channel marker could not match; the
fix went there. `format_report` still separates "this log has no PID" from
"this log is in a format I do not read", which is the distinction the item
existed to protect. Coverage: `python/tests/test_logid_formats.py`.

**Settles against:** a shape in that table that `parse_identity` reads as
`pid: None`, or a fifth FLog prefix this module classifies as unrecognised.


### A live proxy run, driven from Python (2026-12-02)

Run from the Linux side with no MCP client in the path: a fresh venv,
`python -m roblox_studio_mcp.extended_server` over stdin/stdout, JSON-RPC
written by hand. That is the shape CONTRIBUTING asks for - a result that
depends on a client configuration is not a measurement of this code.

| check | answer |
|---|---|
| `initialize` | `RobloxStudio 1.0.0`, protocol `2024-11-05` |
| `tools/list` | **66 tools = 49 relayed + 17 extended** |
| `extended_studio_identity`, no Studio | `NO_STUDIO`, "No Roblox Studio instances are connected..." |
| `extended_manage_instance` `action=launch, dry_run=true` | refused, `INVALID_ARGUMENT`: "dry_run applies only to action='stop'..." |
| `extended_manage_instance` `action=list` | `processes: []`, `mesh: []` - no Studio, and it says so |

The 49 is the whole-catalog number such an install relays, not the pin's 41 -
the difference is what the ungraded rule exists for, and `doctor` graded it
that way: **8 ungraded** in one note, plus `subagent`'s new optional
`context` parameter as a warning, and exit 1 only because no Studio was
attached, which is the documented detached behaviour.

**The doctor's description total was the pinned number, printed only on the
clean arm.** Against this live proxy the pinned figure was the only one it ever
showed, so the one thing the number exists for - growth - could not be seen. It
now reports `<live> description chars live (<pinned> pinned)` when the surface
is clean, and a `relayed description total` note when it has drifted.

**Settles against:** re-running the same two commands at this commit and getting
a different tool count with the same override file, or the doctor printing no
live figure on either arm.

### The URI failure is graded, not guessed (2026-12-02, moved from TODO)

`os.startfile` raised one `OSError` for two situations whose recoveries are
opposite: a scheme with no handler registered ("install Studio") and a handler
whose executable has since been deleted ("repair the handler"). The second is
checkable, so it is checked instead of guessed.

| registry says | code | what the message names |
|---|---|---|
| no command value | `NOT_FOUND` | install or repair Studio |
| command, its executable missing | `LAUNCH_FAILED` | repair the handler, quoting the command |
| command, executable present, or unreadable | `UNKNOWN` | nothing invented; the OS words and the probe's findings travel with it |

The read is the default value of
`HKEY_CLASSES_ROOT\<scheme>\shell\open\command`, the merged machine-plus-user
view Explorer itself resolves. `registered` is tri-state so **"could not read
the registry" never renders as "not registered"**: an access-denied key must not
send a caller off to reinstall Studio.

An unquoted command is split at its first `%`-placeholder, because an unquoted
path containing spaces cannot be recovered by any whitespace split; a quoted one
ends at the closing quote.

**Not verified on Windows.** Every case is a fixture: `os.startfile`, the
registry read and the platform predicate are faked on Linux, so the
classification and the command parsing are exercised and a real registry
answering the same shape is not. Coverage:
`python/tests/test_platform_open_uri.py`.

**Settles against:** a Windows run where a registered, present handler produces
one of the two graded codes, or where a real `roblox-studio:` command string is
parsed to the wrong executable.

### WSL is not macOS: a live launch from this shell (2026-12-02)

Launched a Studio of my own and drove it with the shipped server over
stdio - no MCP client in the path:

    cmd.exe /c start "" "<...>\RobloxStudioBeta.exe" --task EditFile
      --localPlaceFile "C:\Users\User\AppData\Local\Temp\launch-probe.rbxl"

A fresh proxy saw it at once, and every check answered:

| check | answer |
|---|---|
| `extended_list_studios` | 1 instance, `studio_id c431112e-...`, `debug_id 0_201531`, registered, `id_changed: false` |
| `extended_studio_identity` | the debug id plus its `studio_id` echo, datamodel `Edit` |
| `execute_luau` with `return 1 + 1` | `2` |
| `manage_instance(action=launch, dry_run=true)` | refused `INVALID_ARGUMENT`, before any side effect |
| `tools/list` | 66 = 49 relayed + 17 extended |

**But `manage_instance action=list` answered wrong.** It reported pid
**74825**, role `edit`, place `launch-probe.rbxl`, `attached_to_mesh:
false`. Windows had exactly one Studio - **13352** - and it *was* attached
(established to port 13469). 74825 was the WSL launcher itself:

    /init /mnt/c/Windows/System32/cmd.exe /c start ...\RobloxStudioBeta.exe --task EditFile ...

From WSL `is_windows()` is false, so `process_rows` took the macOS
`ps` branch, and `parse_ps_row` matches any command line that mentions
the Studio binary. Every field of the row is plausible, which is what makes it
dangerous: a `stop` resolved from that list targets the launcher, not the
Studio.

**Which platform, corrected.** This run hosted the server with Linux
python and is kept for the WSL finding only; the supported mode is the
Windows server, measured in the section below. The `is_wsl()` routing
this produced is a fallback for in-process Linux use, not the intended path.

Fixed the same day. `is_wsl()` detects the host, and the process, socket
and liveness reads go through `powershell.exe` - the same queries Windows
uses - so `ps` and `lsof` are never consulted from WSL. After the fix
the same call returned `[13352]` and `attached: [13352]`, matching the
OS.

**The launch call hung, and that was already written down.** `cmd.exe /c
start` does not return while the launched process lives: the call sat past its
timeout and was backgrounded, while the Studio was up and answering. The
`windows-interop` skill records this shape for a Windows GUI ("must not inherit
the shell's stdout"); the cost here was not loading the skill before launching,
not an unknown trap. It now names `cmd.exe /c start` explicitly.

**Settles against:** on WSL, `action=list` naming a pid that
`Get-CimInstance Win32_Process` does not return, an `attached_to_mesh`
that disagrees with `Get-NetTCPConnection -RemotePort 13469`, or any
`ps` row being consulted at all.

### The intended mode is a Windows server, and it found two defects (2026-12-02)

The client is meant to host the *server* on Windows - what
`opencode.json` wires: `Python312\python.exe -m
roblox_studio_mcp.extended_server` with a Windows `PYTHONPATH`, reached from
WSL by a shim. The Linux-python runs earlier the same day were the wrong
platform to measure on; the WSL routing added for them is a fallback, not the
supported mode.

Run properly - Windows python driving a Windows server - against a Studio
launched by this session, with another Studio also attached:

| check | answer |
|---|---|
| `list_roblox_studios` | two instances; the bare-launched one and `launch-probe2.rbxl` |
| `extended_studio_identity` `studio_id=08b5316e-...` | `debug_id 0_201288`, datamodel `Edit` |
| `execute_luau` `return game:GetDebugId()`, same id | `0_201288` - the two agree, so targeting picked the right instance |
| `manage_instance action=list` | both pids, `attached_to_mesh: true` for each |
| `dry_run` on `launch` | refused `INVALID_ARGUMENT` |

Two defects came out of it:

**The ty gate ran the wrong binary.** `_ty_bin` probed
`<dirname(sys.executable)>/ty`, and Windows ships `ty.exe`, so the probe
always missed the venv's pinned ty and fell through to `PATH` - which held
an unpinned 0.0.115. The gate then reported rule-rename warnings as if the
source had changed, while claiming to run the pin. Now resolved with
`shutil.which("ty", path=dirname(sys.executable))`, so the interpreter's own
scripts directory wins on both platforms.

**A place came back as `launch-probe2.rbxl `** - trailing space, from an
unquoted Windows command line. `_path_after` stripped the value's left edge
only; it now strips both, so a parsed place can equal the mesh's name.

**Settles against:** on Windows, `_ty_bin()` naming a binary outside the
running interpreter's scripts directory, or `place_from_command_line`
returning a value with whitespace at either end.


### The gate runs where the runners are (2026-12-02)

Three consecutive pushes were red with nothing wrong in the tree. The evidence is
in the jobs, not the logs:

| run | event | jobs |
|---|---|---|
| `46914743033` | push | 5 success, 3 cancelled (`macos-latest`) |
| `46947701747` | push | 7 success, 1 cancelled (`macos-latest`, 3.12) |
| `46947798026` | push | 6 success, 2 cancelled (`macos-latest`) |

Every cancelled job had `runner_name: ""` and `steps: []` - it never received a
runner - and was cancelled fifteen minutes after queueing. **Every job that got a
runner passed.** GitHub's own annotation names the cause: *"Due to capacity
constraints, jobs targeting macOS arm64 runners may experience longer queue
times."* A run whose conclusion is `failure` for that reason reports the platform,
not the code, and a gate that does that is worse than no gate.

One red push was genuine: `46925840422` (`3b40043`) failed on Windows *and*
macOS because three tests asserted a Linux host. That is fixed (`is_wsl` takes
`host_platform`), and it is the argument *for* a Linux runner rather than against
one - the defect was invisible on the host it was written on.

So the matrix is `windows-latest` and `ubuntu-24.04` at 3.9 and 3.12 - the floor
and the newest interpreter; macOS is out.

**`ubuntu-latest` is not usable for the floor.** It is Ubuntu 26.04, and
setup-python publishes 3.9 builds for 22.04 and 24.04 only: run `47066905665`
failed during setup with *"The version 3.9 with architecture x64 was not
found for Ubuntu 26.04"*, while the three other jobs were green. The
manifest confirms it - `platform_version` 22.04 and 24.04 for 3.9.25,
none for 26.04 - so the Linux runner is pinned to `ubuntu-24.04`.

The macOS-specific code still runs on every job through fixtures; what is
lost is the host check itself, which `studio-bundle-probe.yml` covers manually.

**Correction.** Before this, `ci.yml` carried a comment claiming a push to main
"created no workflow run at all". That was false: the runs existed - `46947701747`
was created at 19:07:40, seconds after the push. `gh run list` lags behind run
creation, and a ninety-second poll read the lag as absence.

**Settles against:** a red run in which every job that was assigned a runner
passed.


### The search tools, measured on a live Studio (2026-12-03)

A review reported three defects in the audit tools. Reproduced against a Studio
this session launched (audit-probe.rbxl, debug id 0_201860), seeded with
scripts at known depths - including one three levels down, a sixty-script Bulk
folder, and one script whose matching line is line 2 of 3.

| claim | measured |
|---|---|
| search_and_read returns [] for populated Workspace / ReplicatedStorage | **does not reproduce.** game.Workspace returned 3 scripts (one at depth 3), game.ReplicatedStorage returned 2 |
| a typo and an empty subtree look identical | **reproduces, by a different mechanism** - see below |
| script_grep ignores root_path | **reproduces.** root_path=game.ReplicatedStorage returned Workspace and ServerScriptService hits |
| script_grep ignores max_results above 50 | **reproduces.** max_results=80 returned exactly 50 hits, silently |
| script_grep ignores context_lines | **reproduces.** context_lines=2 stored 2 in the output and returned a one-line excerpt |

The typo mechanism: `search_game_tree` answers a path that does not exist with
prose - `Error: Could not find instance at path 'game.DoesNotExist'` - which
failed `json.loads`, and the caller returned `[]`. An existing subtree always
lists its own root node (measured: game.ServerStorage returned six rows
including ServerStorage), so the empty list was never ambiguous; it was a
dropped error message.

The relay's schema is the reason all three grep arguments had to move into this
package: `script_grep` declares only `query` and `studio_id`, and its description
says results are capped at 50.

Fixed: `_tree_failure` raises INVALID_ARGUMENT carrying Studio's own line;
`_under_root` filters hits locally; `max_results` above 50 is refused with the
reason rather than silently short; `_fill_excerpts` reads the source when
context is asked for, and skips the read at 0.

**Settles against:** a grep with root_path set returning a path outside it; a
max_results above 50 returning fewer hits with a success status; an excerpt
whose line count does not match the context_lines beside it.

### extended_playtest_report: a verdict, not a second definition (2026-12-03)

G5's missing capability. It wraps `run_tests` rather than replacing it, so the
two tools cannot disagree about what "passed" means, and it reports five
verdicts: pass, flaky, fail, blocked, timeout.

**Provenance (shape, not dependency).** The report-v1 schema and verdict
vocabulary were aligned with `go7studio/roblox-playtest`'s
`project-contract.md`, read 2026-12-03. That project defines a machine-readable
playtest report shape (`.playtest/report.json`, schema
`go7-roblox-playtest/report-v1`) with those five verdicts, gates, totals, and
failures. This tool emits that shape so callers can gate on a verdict; it does
not import or call that project. The name belongs here as provenance, not in the
README's user-facing surface.

Two distinctions the wrapper adds, both of which the underlying run flattens:

- **blocked is not fail.** A play session that will not start, or a named test
  script that is missing, means nothing was tested. Reporting fail sends the
  reader looking for a bug in the game.
- **A protocol FAIL line counts.** The dev-hook protocol prints `FAIL <name> <detail>`;
  `run_tests`' error hints do not include the bare word, so such a line passed
  straight through. Found by writing the test, not by reading the code.

**A verdict the code could not reach, corrected the same day.** The timeout
verdict was declared, documented as "a single attempt ran past its own budget",
and assigned nowhere: run_tests settles on its own wait_seconds and has no
separate deadline, so nothing could produce it. It is now real - timeout_seconds
gives a per-attempt wall-clock budget - and it is claimed only when the future is
still pending, because a plain wait_for cannot tell its own expiry from a timeout
the run raised itself. Cancelling still stops the play session, through
run_tests' finally; the test asserts that rather than assuming it.

Live: verdict pass, duration 32.7 s, schema go7-roblox-playtest/report-v1,
studio 0_201860.

**Settles against:** a report whose verdict is fail with an empty failures list,
or one whose verdict is blocked while a play session actually ran.


### extended_studio_identity works during play (2026-12-03)

**The failure.** `extended_studio_identity` called `execute_luau` with
`datamodel_type="Edit"` only. During a running play session the Edit datamodel
is unavailable, so the tool raised `Edit datamodel is not available in Play mode`
instead of returning identity. Observed live on ics dev place (0_201877,
placeId 104454743123785) immediately after a timed-out playtest: `studio_identity`
failed with that error while Studio was still settling out of play.

**The fix.** `read_in_band_identity` now tries Edit first, then Server. It
returns the identity and, when asked, which datamodel answered. The tool reports
`datamodel` and warns when the value came from a play session, because play
debug ids differ from Edit debug ids for the same Studio (measured, see the
GetDebugId section above).

**Settles against:** `extended_studio_identity` raising "Edit datamodel is not
available in Play mode" while a play session is running and Server execute_luau
can answer.


### playtest_report schema (roblox-studio-mcp/playtest-report/v1, 2026-12-03)

**Why a new schema.** The earlier go7-aligned report shape mixed useful signal
with low-signal/redundant fields. Removed or demoted: `newFailures`
(duplicated failure count), hardcoded `command`, `gates` as a fixed 2-3 id
checklist, top-level `console`/totals duplication, and the implicit assumption
that a single attempt can mean "flaky". Added: `verdict_reason`, per-attempt
outcomes with their own verdict/errors/warnings, `summary` counts, explicit
`config`, `place` identity, `signals` (protocol/console/exercised paths),
and `limitations` that state what the run cannot prove (no timeout budget,
single attempt, no protocol lines, timeout settling).

**Verdict semantics.** `blocked` is terminal. `timeout`/ `fail` are attempt
outcomes; later attempts may produce `flaky` (timeout-then-pass,
fail-then-pass). `timeout` requires an explicit `timeout_seconds` budget
because `run_tests` settles on `wait_seconds`; without a budget the verdict
is unreachable.

**Still missing / intentionally not claimed.** No live hung-Studio proof (unit
seam only). No structured Roblox error classification beyond console/protocol
lines. No assertion that console cleanliness means gameplay correctness.
`root_path` filtering in grep still happens after the relay's 50-hit cap; a
matching hit after the cap is invisible.

### make_place downloads/caches by place id; launch_uri action (2026-12-17)

**Implementation.** `extended_manage_instance action=make_place` accepts an
optional `place_id` (default `DEFAULT_PLACE_ID = 95206881`, the baseplate
template). `extended/places.py` downloads the place once through Roblox asset
delivery (`GET /v2/assetId/<id>` -> pre-signed CDN location), caches it under
the per-user cache (`%LOCALAPPDATA%\\RobloxStudioMCP\\places\\place-<id>.rbxl`
on Windows; override `ROBLOX_STUDIO_PLACE_CACHE`), and `make_place` copies the
cached file to a unique `roblox-studio-*.rbxl` temp path per call. Authentication
uses explicit `ROBLOSECURITY` or `ROBLOX_COOKIE_FILE` when set, otherwise the
Windows Studio DPAPI store (`RobloxCookies.dat`); the cookie is only sent to a
Roblox host and never returned/logged/embedded in an error. `action=places` now
lists cached places instead of Roblox autosave recovery copies.

**Measured live (Windows Python, 2026-12-17).** `ensure_place()` on a cache miss
decrypted the local Studio store via `powershell.exe` DPAPI (cookie length 959,
value never printed), got a pre-signed `fts.rbxcdn.com` URL, received a 15,849
byte gzip body (header `1f 8b`) that decoded to **60,980 bytes** starting
`<roblox!\\x89\\xff\\r\\n`; wrote
`C:\\Users\\User\\AppData\\Local\\RobloxStudioMCP\\places\\place-95206881.rbxl`.
The second call returned `cached=True` without network; `make_place` copied it
to `C:\\Users\\User\\AppData\\Local\\Temp\\roblox-studio-5lfynh7c.rbxl` (60,980
bytes) with `source="cache"`, and `cleanup_throwaway_place` returned `True`.
Unit tests cover v2/CDN host check/no-cookie-on-CDN, gzip decode, auth errors,
cache reuse/atomic write, custom place ids, and cookie sources (`test_place_cache.py`).

`action=launch_uri` exposes the previously direct-call-only URI route:
`place_id` required, optional `universe_id`, returns `{uri, opened: true}` and
does not wait for Studio attach (call `list`/`extended_list_studios`). Unit
tests drive `platform.open_uri` with the exact four-key URI and derived universe;
the tool action itself has not yet been live-time-tested against Studio.

**Settles against:** a cache miss downloading on every `make_place` call, a
cookie value appearing in output/errors, or `launch_uri` omitting either key.

### Headless Studio Early Access (2026-12-18)

**Source.** Roblox Developer Forum thread 5038555, *[Early Access Program]
Headless Roblox Studio MCP* (posted 2026-12-18T22:34Z; ZHeadlessDaemon channel,
build 0.752.400.7521754+, Windows/Mac only). Announcement claims, not yet
independently measured: `--headless` launches without a window and with exact
arguments `-localPlaceFile <path> --headless`, `-placeId <id> --headless`, or
`--headless` alone; one place per process; list entries carry `headless: true`
and `mode: Unavailable` / `state: Place is not open` until a place opens; a
no-place launch picks a place through relayed `list_place` + `open_place`
(which returns a new `studio_id`); `close_place` exits the headless process;
`ChangeHistoryService`, `StudioTestService`, `HttpService:GetSecret`, device
emulator, and undo are unavailable; screen is 1920x1080; recordings stop at
30s; attribute-only changes do not save; Team Create reopen can show the
previous version for a few seconds.

**Implemented here in response.** \`extended_manage_instance action=launch\`
accepts \`headless: true\` with \`place_path\`, \`place_id\`, or neither, and
builds the exact announcement arguments (no \`--task EditFile\` in headless mode).
\`logid.parse_identity\` and \`place_from_command_line\` recognise single-dash
\`-localPlaceFile\` and \`--headless\`; headless processes report role \`edit\`.
Headless launch identification accepts a new mesh row with \`headless: true\`
and no place/file/name matching a placeless headless log, or a headless
\`placeId\` row matching the log's \`-placeId\`. \`extended_list_studios\` rows
pass through \`headless\`, \`mode\`, \`state\`, \`file\` and \`universe_id\`.

**Not live-validated here.** Local Studio at the time was build 0.751.0.7511598
(latest log name; binary has no \`--headless\` marker) while the announcement
requires 0.752.400.7521754+ on the ZHeadlessDaemon channel. Unit tests cover
argument construction, log parsing, row matching, launch response and tool
validation only. **Settles against:** one live headless launch on an updated
build (place_path, place_id and no-place variants), and a check that mesh
\`headless\`/row fields match the announcement.

### Design-quirk cleanup from multi-model review (2026-12-20)

Three read-only subagent reviews (DeepSeek V4.1 Flash Free, Hy4 Flash Free, SubQ
Savant 1.4 Free) found high-confidence contract/reality mismatches and some
latent traps. Fixed here:

- **Docs vs contract count:** AGENTS/README/docs content now quote 18 extended
  tools (contract truth); `test_docs_freshness.py` now asserts those counts equal
  `contract/tools.json`. `AGENTS.md` lists `extended_playtest_report`.
- **`extended_playtest_report` schema/handler mismatch:** added `targets` to the
  schema (recorded in `config.targets`); removed unused `project`/`agent` args and
  the handler's unreachable `project` forward.
- **`extended_wait_for` falsy default:** `timeout_seconds` missing/None still
  defaults to 30.0; explicit `0`, negative, bool, or non-number now raises
  `INVALID_ARGUMENT` instead of silently becoming 30s.
- **`extended_list_studios` dead `studio_id`:** handler no longer reads an
  undeclared `studio_id`; schema stays `refresh`/`resolve`.
- **`extended_manage_instance` action default:** handler now requires `action`
  (`_require_str`) matching the schema; missing/empty action raises
  `INVALID_ARGUMENT` instead of silently listing.
- **Stale error-payload comment:** docstring now says the stable code lives at
  `data.code`; JSON-RPC `error.code` stays `-32000`.
- **`launch_uri` misleading success field:** response now reports
  `dispatched: true, attached: false` (no `opened: true`) because only the URI was
  handed to the OS handler; tests and RUNBOOK updated. Correction to the
  2026-12-17 note above: the field then was `opened: true`, which overstated
  attachment.
- **Module-global relay notes:** `_RELAY_GUARD_NOTES` removed; dispatch allocates a
  per-request `guard_notes` list, passes it to the relayed-tool guard, and attaches
  `proxy_note` from it. No cross-request leakage if dispatch becomes concurrent.

Left intentionally (documented traps): extended unknown-arg rejection is exempt
for relayed upstream tools; `extended_capture` is not marked read-only; nested
camelCase aliases in update/search payloads; session-scoped identity; singleton
`RobloxStudio.connect()` reuse; `stop` console-token authority.

Follow-up from the same review thread (2026-12-20):

- **Relayed unknown-arg exemption documented in user-facing docs:** README's
  gates section, the RUNBOOK `INVALID_ARGUMENT` row and `rsx-transport` now say
  that rejection applies only to extended tools, why relayed schemas are not
  validated here, and that a relayed typo can still be ignored. A feedback
  request to Studio can name the same gap; it was drafted, not sent.
- **`extended_update_script` schema advertises snake_case only:** removed the
  advertised `replaceAll` item property. `oldString`/`newString`/`replaceAll`
  remain accepted as unadvertised fallbacks in the handler/normalizer; tests
  pin both the hidden-alias behavior and its absence from the schema.
- **Unadvertised camelCase aliases (internal note):** the canonical edit fields
  are `old_string`/`new_string`/`replace_all`; the handler and
  `extended/updater.py` also accept Claude-style `oldString`/`newString`/
  `replaceAll` as compatibility fallbacks. `extended_script_grep` likewise
  parses relay result aliases `path`/`target_file`/`name` and
  `line_number`/`line`/`lineNumber`. These are deliberately not advertised
  in the schema or public descriptions; keep them as internal compatibility only.
- **README count drift fixed:** the agent-connect paragraph still said `16`
  extra tools while the tree listing said `18`. Both now say 18, the false
  "no tool count quoted in this file" claim is gone, and the docs-freshness gate
  checks **every** count match rather than only the first.
- **`GetDebugId` wording:** `extended_studio_identity` and the README traps
  now say explicitly that it is a session-scoped label, not a unique ID; it is
  still useful only for separating two live Studios on the same place.
- **Runbook stop text corrected:** the line "Non-dry-run requires `confirm=true`"
  was stale — there is no `confirm` parameter and never was (see the 2026-10-09
  record above). Step 6 now describes what `dry_run` actually does (resolve +
  revalidate, report `pid`/`would_stop`, no kill, no console token) and when a
  real stop may print the `RBXPID` join token.
- **Singleton scope clarified:** `get_singleton` and README now say the shared
  connection is per Python process; separate MCP servers/processes still each
  launch their own proxy child. The default was left unchanged.

**Settles against:** missing `action` listing studios, `timeout_seconds: 0`
waiting 30s, `targets` rejected by `extended_playtest_report`, `_RELAY_GUARD_NOTES`
returning, docs quoting a count other than contract/tools.json, a README warning
that counts are absent while quoting one, and a runbook demanding a `confirm`
argument the schema does not declare.