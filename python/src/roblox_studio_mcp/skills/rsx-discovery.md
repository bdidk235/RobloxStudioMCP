---
name: rsx-discovery
description: ReflectionService returns method tables, not strings, so a type check finds nothing. Read before probing for an API.
---

# Discovering what Studio exposes

## Reflection method entries are tables, not strings

`ReflectionService:GetMethodsOfClass(cls)` returns a table of **tables**, each
with `Name`, `Display`, `Owner`, `Parameters` and `Permits`.

```lua
-- WRONG: matches nothing, and you conclude the method does not exist
for _, m in ipairs(RS:GetMethodsOfClass(cls)) do
  if type(m) == "string" and m:find("AddPlayer") then ... end
end

-- RIGHT: GetMethodsOfClass returns nil for some classes (StudioService), and
-- ipairs(nil) throws, which aborts the call and discards every prior print
local ok, methods = pcall(function() return RS:GetMethodsOfClass(cls) end)
for _, m in ipairs(ok and methods or {}) do
  if m.Name:find("AddPlayer") then ... end
end
```

This cost real time here: `StudioTestService:AddPlayers` was reported as
non-existent for several rounds because of exactly that filter.

## Reflection is not the same as runtime

`GetService` resolves things that reflection cannot see. Keep a `pcall` probe as
a fallback rather than trusting one or the other.

- `StudioService` resolves through `GetService` but `GetMethodsOfClass` returns
  **nil** for it, and `GetClass` returns nil (unverified).
- `ScriptDebuggerService` is the same.
- `StudioTestService` *is* reflection-visible, and has 50 methods (unverified).

`GetClasses()` returns about 640 classes (unverified); filtering on `Permits.GetService`
gives the service roster.

## An invalid member read throws and discards your output

This is the sharpest edge. Reading a member that does not exist raises, which
aborts the whole `execute_luau` call, so anything already printed is lost.

```lua
-- WRONG: one bad name throws away every result
local res = svc.NotAMember

-- RIGHT
local ok, res = pcall(function() return svc[name] end)
```

Always guard member reads in a loop over names you did not write yourself.

## The useful services, and what they are for

| service | members worth knowing |
|---|---|
| `StudioTestService` | `AddPlayers`, `EndTest`, `LeaveTest`, `CanLeaveTest`, `EditModeActive` — all confirmed by use — plus `ExecuteMultiplayerTestAsync`, which is **not** (see below) |
| `ScriptDebuggerService` | `AddBreakpoint`, `RemoveBreakpoint`, `ClearBreakpoints`, `OnStopped` |
| `StudioDeviceSimulatorService` | `GetDeviceListAsync` (47 devices), `SetDeviceAsync`, `SetResolutionAsync`, `SetOrientationAsync`, `GetPixelDensityAsync` (needs an active device — call `SetDeviceAsync` first), `StopSimulationAsync` |
| `CaptureService` + `AssetService` | `CaptureScreenshot` then `CreateEditableImageAsync` |
| `ScriptEditorService` | `UpdateSourceAsync` for chunked writes |
| `SceneAnalysisService` | rendering, memory, instance composition |

`ExecuteMultiplayerTestAsync` is the one member above not confirmed by use: an
attempt to drive it blocked past the 120 s tool-call timeout. See `rsx-playtest`
for why it is not a substitute for the `-task StartServer` route.

## Prefer the shipped skills to re-deriving this

Roblox ships these through the relayed `get_roblox_skill` tool, and they are far more
complete than anything reconstructed by hand. The set is Studio's and grows
(`list_roblox_skills` returns the current list); the ones that matter most here:

- `rbx-debug` - debugger, `OnStopped`, structured variable inspection
- `rbx-device-simulator-lua` - device profiles, orientation, layout
- `rbx-perf-profiling` - MicroProfiler through `LibMP`
- `rbx-scene-analysis` - `SceneAnalysisService`
- `rbx-docs-search` - engine API and creator docs
- `rbx-open-cloud-usage` / `rbx-permissions` - Open Cloud calls and the
  per-game MCP permission model

Check there before writing a probe. The `rsx-*` skills in this folder cover
only what is specific to this transport, which is where the traps actually are.

## `EncodingService` is real, buffer-native, and invisible to reflection

`EncodingService:Base64Encode(buffer)` works and returns a **buffer of ASCII
base64 bytes**. Measured on a 3,718,728-byte frame: 7.5 ms, against 527 ms for a
hand-rolled per-3-byte Luau loop, byte-for-byte identical. 70x.

`GetMethodsOfClass("EncodingService")` does **not** list it, so reflection cannot
answer the question - it has to be called. This project once carried the opposite
claim ("rejects a buffer") and a hand-rolled loop justified by it.

Pair it with `buffer.tostring`, which is a single C-level copy (5 ms for 4.9 MB).
That is safe *only* because base64 output is pure ASCII, so no byte reaches 0x80
and none is sign-extended. Hand-rolled pixels would not be.

`EncodingService:CompressBuffer(buffer, algorithm)` also works. The second
argument is required and of type `CompressionAlgorithm`, and **only `0` is
accepted** - ints 1-3 and strings both fail with "Unable to cast ... to
CompressionAlgorithm". There is no `Enum.CompressionAlgorithm` reachable by name,
and `Enum.CompressionFormat` / `ZstdCompressionLevel` do not exist in this build.

## RunService needs a colon in raw Luau

`RunService:IsEdit()` and `RunService:IsServer()`. `RunService.IsEdit()` is valid
Luau, so it parses, and then fails at the call with `attempt to call a nil value
(field 'IsEdit')` — the engine's wording for a member that is not there.

The codebase does not separate the two, so there is no earlier signal to catch it
by: `extended/errors.py` maps `attempt to call`, `failed to parse` and
`unexpected symbol` all to the single `LUA_ERROR`, so a wrong member and
malformed source arrive as one code. Handle the code you get rather than looking
for a distinction that does not exist.

## Capabilities cannot be introspected

`getcapabilities` returns nil, and `SecurityCapabilities:GetCapabilities` is
not a valid member. Required capabilities cannot be enumerated, so you cannot
ask what a given call will be permitted to do. Attempt it and handle failure.

One gate is measured, and it is worth carrying because the member looks
ordinary: `game.UniqueId` is **unreadable** under `execute_luau` — "The current
thread cannot read 'UniqueId'", the `RobloxScript` capability. `ReflectionService`
does not list it either, because capability-gating removes it from the class
registry, so neither a read nor a reflection probe answers it. That is what leaves
`game:GetDebugId()` as the usable in-band identifier, alongside two dead ends
(`game.JobId` empty outside a session, `game.Parent` `None`). See `rsx-targeting`.

**The gate is wider than that one member — measured 2026-10-20.** It is not
just the DataModel's own `UniqueId`: *every* instance refuses the read, with
the same message. A child, a service, and a freshly created one all answer
"The current thread cannot read 'UniqueId' (lacking capability RobloxScript)".
So a live read cannot produce the `UniqueId` that Studio writes into a saved
place file; that id exists only in the file.

**What *is* readable is a per-instance identity: `instance:GetDebugId()`.** It
is distinct per instance (measured: four children of `Workspace` gave four
different ids) and it is **stable across a rename and a reparent** (measured:
one instance kept `0_662740` through both). That is what a diff pairs on —
pairing on identity rather than on `(path, occurrence)` stops a renamed
same-named sibling from shifting the others' numbering. It is scoped to the
Studio session, and it is *not* the file's `UniqueId`, so the two must not be
assumed to be the same value. `extended_tree_snapshot` carries it as
`debugId`.

`settings()` belongs with those dead ends rather than under reflection, and it
used to sit in the wrong place: it **does not exist** under `execute_luau`
(probed and ruled out; whether it is capability-gated or simply absent is
unverified, and the difference does not change the answer). It is one of the
paths to a process id that do not work — `os.getpid`, `ProcessService`,
`game.ProcessId`, `DiagnosticsService` and `settings()` are all ruled out —
and that list is what leaves `game:GetDebugId()` as the only in-band identifier
that survives a restart. See `rsx-targeting`.

## A place that did not open says why, in the log

A Studio that attaches to the mesh but never gets a place name is not a mystery.
The `[telemetryLog]` channel carries the whole open attempt:

```
State: OpenPlaceInitialization -> CreateDataModel -> LoadDataModel
  -> WaitForStreaming -> PostLoadDataModel -> EnterDataModelScope
  -> PreSuccess -> OpenPlaceSuccess
```

and on failure, `State: OpenPlaceFailure` with `ErrorType` and an
`ErrorMessage` on the next lines. Measured over 25 Edit launches: 20 opened,
2 failed "Error fetching latest place version" (**all URI launches**), and 3
never reached a terminal state because sign-in never completed - those spin on
`status:403 Forbidden` and never log `Login got Standalone DM ready`.

**That 2-in-25 did not reproduce.** Re-measured 2026-10-02 over 14 fresh
launches - 6 on `universeId:0`, 8 on the place's real universe id - every one
opened on the first attempt with zero errors. The distribution above is still the
best record of the failure's *shape*, but not its *rate*: read it as "this
happens sometimes", not "roughly 1 launch in 12". In particular, **do not
attribute it to the universe id** - an earlier note here did, and that inference
was withdrawn. See `rsx-targeting`.

So a URI launch with no place name is usually a **failed fetch of the published
place**. Retrying the transport cannot fix that; the launch has to be retried -
which is why `resolve_universe_id` retries three times by default, and why
`extended_manage_instance action=launch` is the layer that should retry rather
than the transport.

**Headless Studio (Early Access, 2026-12-17)** launches without a window through
`RobloxStudioBeta.exe` with exactly `-localPlaceFile <path> --headless`,
`-placeId <id> --headless`, or `--headless` alone (build `0.752.400.7521754+`
from the `ZHeadlessDaemon` channel; signed-in user required; Windows/Mac only).
A no-place launch appears with `headless: true`, `mode: Unavailable` and
`state: Place is not open`; call `list_place` then `open_place` — the latter
returns a **new `studio_id`** to use afterward. Headless has no undo
(`ChangeHistoryService` disabled), no `StudioTestService` or
`HttpService:GetSecret`, a fixed 1920x1080 screen, 30s recording cap, and does
not save attribute-only changes. Finish with `save_place` then `close_place`;
the process exits by itself — do not stop or kill it.

**Two traps, both of which gave wrong answers before being caught:**

- The sequence **continues past the terminal state** to `PlaceIdle`. Taking the
  last state reported **0 of 21 successful launches as opened**. Only the
  terminal states decide the outcome.
- **`OpenPlacePreSuccess` ends with the word "Success"** and is a *progress*
  state. A `endswith("Success")` test calls a half-finished load a success, which
  is the worst direction to be wrong in. Spell the terminal set out.

`Hang In Progress` is **not** a hang: it appears in logs that then open their
place normally, including one with 5 instances already running. Only
`Hang Detected` means it escalated, and that string appears in **0 of 47** logs
here - so a startup hang did not happen on this machine at Studio 0.741. Another
implementation (`Superwheat/renium`) documents the opposite for the same Studio
version, reporting that a window opened while another is running hangs on the
sign-in mutex. It did not reproduce here; treat it as possible, not established.

The outcome lines land wherever the load finished, so reading this needs the
**whole** log. The 64 KB prefix that makes identity reads cheap is not enough and
would silently report "no outcome". `Running instance count at launch N` is a
real line in the log and is worth reading: it says how many Studios were already
running when this one started.

## Return shapes: arrays and Vector2

`execute_luau` and `extended_execute_luau_from_file` both return values through
Studio's serialiser, which converts Luau arrays to string-keyed objects and
Vector2 to a comma-separated string. This is not repairable — the two shapes
are indistinguishable on the wire. See `rsx-transport` for the full table and
the `HttpService:JSONEncode` workaround.

## What is in the tree

`rbx-scene-analysis` (Roblox's own skill, relayed) answers most questions
about what is *in* the tree. `extended_tree_snapshot` is the bounded,
diffable read: every node under a path with its class name and child count,
plus flags saying what the bounds cut. Use it when the question is "what is
here"; `search_game_tree` is the one for "where is X".

Two things it does deliberately, both because the alternative is a wrong
answer rather than a missing one:

- **It is a snapshot, not a diff.** The previous snapshot and the comparison
  belong to whoever asked for them — this server keeps no state, and a
  diffing tool would make it keep some.
- **A read that would not fit the return channel is refused**, not returned
  half-read. The channel truncates with no error (see `rsx-transport`), so a
  truncated tree would arrive looking complete, and the flags would say
  nothing was missing.

## Reflect last, and only for what a lookup cannot answer

Roblox's own `rbx-docs-search` skill — the relayed `get_roblox_skill` tool, no plugin —
documents the API surface, and `rbx-scene-analysis` answers most questions about
what is *in* the tree. Consult those **before** writing a probe.

Reflection is for the residue that neither can cover: whether a method exists in
*this* Studio build, which `GetMethodsOfClass` will not list (it omits
`EncodingService:Base64Encode`, so reflection could not have contradicted the
wrong note that this skill opens with), and what a service returns today.

The habit worth keeping from that failure: reflection gave a confident `no`, and
confidence was the problem. When a lookup and a reflection disagree, believe the
lookup.

## See also

- `rsx-transport` — return truncation, array-ness loss, scratch-module ceiling, base64, and the `extended_wait_for` unparseable-condition abort.
- `rsx-playtest` — `extended_wait_for` in the context of play testing, and the `-task StartServer` route.
- `rsx-targeting` — instance identity, `studio_id` resolution, and the log-based launch diagnosis.
- `rsx-console` — the console channel and its own truncation behaviour.
