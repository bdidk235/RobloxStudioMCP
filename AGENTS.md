# AGENTS.md - Roblox Studio MCP Project

## STANDING RULES

These are not conventions. Each one exists because the alternative was measured.
Bulk-data, agent-runtime sleep and commit-signing rules moved to the global
AGENTS.md on 2026-10-03 - they are not specific to this repository.

1. **Touch only a Studio instance you launched yourself, or one the user has
   explicitly put in scope.** Stated by the user 2026-10-02, replacing the rule
   keyed on the place name "Game TESTING". That rule treated a *name* as the
   handle on the thing to avoid, and a name is not one: a place can be reached
   without it ever appearing in this repository, and on 2026-10-02 it fired on a
   URL slug alone without the name being confirmable. The instance is the unit.
   - "Touch" covers read, write, execute, launch, stop and capture. An instance
     you did not create is off limits until the user grants it - by naming the
     instance, or by asking for the work that reaches it. If a tool call would
     reach an ungranted one, stop and ask.
   - A grant may be scoped. **Read-only** permits list, identity, grep and
     watch, and nothing else.
   - Grants are per-instance and never carry over to another one. None are
     currently recorded, and none are needed to state this: any instance you
     did not launch is already covered.
   - Before any call needing an explicit `studio_id`, resolve it with
     `extended_list_studios`. An omitted `studio_id` is a guess whenever more
     than one Studio is attached.
2. **A `.py` edit needs the MCP server restarted.** The process holds the module
   in memory: a config change may restart it, but a code edit never does and
   there is no reload path, so without a restart you measure the old code and
   conclude the fix failed. How you restart depends on what launched it - a
   terminal process is stopped and started again, a client-managed one that
   client's way.
   - Restart **after** editing, **before** measuring anything live. Every
     pre-restart result describes the old code, not the fix.
   - A restart re-initialises the tool namespace and re-mints `studio_id`: re-read
     the catalog and re-resolve the id rather than assuming tools vanished or
     reusing the old address. Restarting is not yours alone - another agent
     restarting mid-session drops the namespace out from under you and changes
     *which* code you measure.
3. **Saving a place: local and cloud are different operations, easy to conflate,
   and both are writes - confirm first.**
   - **Local (`.rbxl` on disk) - `save_place` exists upstream as of 2026-11-11;
     before that there was none.** All four local statuses are measured:
     `NotNeeded` when clean; `Saved`, which moved the throwaway file 91,210 ->
     91,474 bytes; `Busy` from a running playtest; `NeedsUserAction`
     (`location: Unsaved`) for a never-saved `Place1`. **The status was right and
     the `filePath` was wrong:** `stress-city` saved 39 MB but reported
     `/home/ai/.config/.../stress-city.mcp-test.rbxlx`, while the file is at
     `C:/Users/User/.config/...` - a translated path, so a caller checking the
     reported one concludes the save failed. Verify at Studio's own path, not the
     reported string. Concurrent saves serialise **per connection,
     not per Studio:** five simultaneous calls from one client gave one `Saved`
     and four `NotNeeded` (5 of 5 rounds, ~1 s); two clients collide - one
     `Saved`, one `Failed`, which is Studio's "another save in progress" rather
     than `Busy`. **A single client fails too on a 39 MB place:** real saves take
     4-7 s, 4 of 16 returned a ~5 s "Target is not reachable" timeout with the
     write landing anyway, and the next call then collides with the save still
     running. So place size, not client count, is what breaks saves - a 91 KB
     place: 10 of 10 `Saved`, 0.3-2.3 s. Cloud saves work (`location:
     TeamCreate`, `version: 76`). It is
     still a write - ask first. For anything not that tool the older finding
     stands: no plugin-side save exists, and `rodeo` drives one from the **host**
     side by firing `Cmd+S` and waiting for the working file's mtime to move.
     - **Corrected 2026-10-03: the flakiness is in the *verification*, not the
       keystroke.** Naive emulation fails because nothing confirms the save
       happened - wait for the file's mtime, fail loudly if it does not move, and
       copy atomically. **Still ask the user**: source-read evidence, not measured
       here.
     - `user_keyboard_input` does **not** help - the docs
       file it under *Player input simulation* and it is client-datamodel only, so
       it drives the game, not the editor. Ask, then verify the file changed.
   - **Cloud - `AssetService:SavePlaceAsync`,** and the place id is **not** a free
     variable. Two cases, both measured here, and they differ:
      - *Template place* - the id is the template's own, read off the
        `Template_<id>_AutoRecovery_<n>` filename by `template_place_id()`. Pair
        it with **universe id 0** (`URI_UNIVERSE_ID`) to say "this place, no
        universe context" - which is what a template is, and what *File > New*
        emits. **Or pass no universe at all**, which derives one from the place id
        via the API: `build_launch_uri(place_id)` does that, and both forms are
        measured to open the place.
        - **Do not read "use universe id 0 for template places" as a rule.** An
          earlier version of this file said exactly that, because the place's real
          universe id was recorded as "failed 3 times in 16 with `Error fetching
          latest place version`". Re-tested 2026-10-02, that did not reproduce:
          **8 of 8 launches on the real id succeeded on the first attempt**, 6 of 6
          on 0, zero errors, no retries needed. The 3-of-16 is the only
          counter-example and could not be reproduced. **The claim is withdrawn,
          not the measurement** - see `docs/EVIDENCE.md`, *The universe id is a
          function of the place id*.
     - *Unsaved local place* - there is **no place id to pass**. Studio reports
       `PlaceId: 0`, and this project's own copies are named `roblox-studio-*.rbxl`,
       for which `template_place_id()` returns `None` rather than a fabricated one.
       Pass no `PlaceId`.
     It writes to Roblox's cloud, **not** to disk; it is **rate-limited** per minute
     *and* per player; and it needs `AssetCreateUpdate` on the place. Ask first,
     because omitting `PlaceId` saves the *open* place, which may be a published one.
   - **Never** use "saveinstance" scripts - executor-based exploit tooling that
     works by ignoring Roblox's ownership and auth model. Same reason as rule 1:
     the mechanism is the violation. `docs/EVIDENCE.md` records why, unnamed.
   - **No MCP exposed any of this at survey time.** Not the official
     `Roblox/studio-rust-mcp-server` (6 tools), not the built-in Studio MCP
     (34 then), and not the four community servers checked; method in
     `docs/EVIDENCE.md`. **Corrected 2026-11-23:** it now relays `save_place` -
     save without publish, Team Create and local files - so that half is false;
     cloud `SavePlaceAsync` and publishing remain unexposed. Current relayed
     count: `contract/upstream_tools.json`.
4. **Run the gates before claiming anything works.** `pytest`, which already
   includes the type gate. A gate that has not been run is not a gate.
## Gates

| | command | what it catches |
|---|---|---|
| Python tests | `PYTHONPATH=python/src python -m pytest python/tests -q` | behaviour. **Already includes the type gate** - `test_typecheck.py` runs it as a subprocess (ty locally, ~0.4 s; pyright for the suite plus pinned ty for the gate in CI) and is collected by this command; running it separately pays twice. Run from the repo root - bare `tests` exits 4. |
| Python types | covered above | wrong key, `None` deref, wrong argument type |
| Contract | `PYTHONPATH=python/src python -m pytest python/tests/test_contract.py -q` | generated contract still matches the server |

Two of these catch **silent** wrong answers, which is the failure class this
project keeps paying for:

- **Unknown arguments are refused** before dispatch. A silently
  ignored parameter produces a *plausible wrong answer* and reports success -
  three separate incidents here did exactly that. Relayed tools are fully
  exempt: the check is inside the extended-handler branch, since parameters
  can't be added to Roblox's tools.
- **`tests/test_closed_sets.py`** checks exhaustiveness over the closed sets:
  every error code is producible, every advertised `action` is handled rather
  than merely accepted. This is what found `LAUNCH_FAILED` being unreachable -
  something no type checker would have caught.

**A run refused upstream reads as silence** - the same failure class from the
other direction: not a wrong answer but no answer. `error.type` on the
assistant row is the discriminator: `provider.*` is refused or truncated
upstream, `aborted` is a deliberate stop, not a failure. Only rows that
consumed **no tokens at all** read as absence - 5 refusals (402 quota, 403
auth) *and* 3 stops, measured across this machine's session store 2026-10-04.
One refusal cost a review arm on 2026-10-03 and three of four still came back,
so the batch **read** as clean - nothing reported otherwise. `finish=error` is
**not** the field: roughly five of every six `finish=error` rows are `aborted`.
That ratio holds as the box is used, the absolute counts do not, so take the
ratio. **Settles against:** a refused run leaving any trace besides the
assistant row's `error.type`.

`contract/tools.json` is generated by `contract/build_contract.py` and asserted by
the suite. Regenerate it after a *deliberate* surface change; the diff is the
contract report.

Type checking: **pyright** was chosen over mypy on measured evidence - both found
the same 7 real defects, but mypy also reported a false positive on the dict
comprehension in `extended/instance.py` (it narrows the loop variable, not the
container); `ty` is now the default. Reasoning: `docs/EVIDENCE.md`. Honest limit:
a defaulted `.get()` on a missing key is legal, so the checker is a backstop and
the `TypedDict` on `WatchResult` is the actual fix.

## Launching a Studio

`extended_manage_instance` has two launch actions. `action=launch` takes
`place_path`; with `headless=true` (Early Access build `ZHeadlessDaemon`
0.752.400.7521754+) it takes `place_path`, `place_id`, or neither and passes
exactly `-localPlaceFile <path> --headless`, `-placeId <id> --headless`, or
`--headless`. Headless has no undo, no `StudioTestService` or
`ChangeHistoryService`; finish with `save_place` then `close_place` (the
process exits) - do not stop or kill it. `action=launch_uri` takes `place_id`
and optional `universe_id`, opened through the protocol handler;
`make_place` downloads/caches a place (default 95206881 baseplate) and returns
a unique temp copy, which `launch` opens. The URI route is dispatched with
`os.startfile`; `subprocess.Popen` cannot do it. Measured 2026-11-08 by direct
call on place 115059942886966 (universe 10767424665); exposed as a tool action
2026-12-17:

```
roblox-studio:1+task:EditPlace+placeId:<id>+universeId:<id>
```

- **Four keys, and both ids.** Four is what `build_launch_uri()` emits and what
  `test_closed_sets.py::LaunchUriIsComplete` pins - **not** a measured minimum.
  `TODO.md` records that the minimality is only half measured, so do not read
  this as "fewer will not work"; it has not been established either way.
- **Dropping `universeId` still attaches**, so a process count passes - but
  Studio comes up with no place open, which only shows when you ask it for a
  name. This is the trap: the launch *looks* successful.
- *Uncorroborated here:* an earlier eleven-key prefix failed with an `Error`
  dialog and never attached. No source in this repo records it, and no log on
  this machine either - the oldest Studio log is 2026-10-02, after the fact.
  **Settles against:** the session where it failed, if one is ever found.

**File route** (a place that exists only on disk):
`--task EditFile --localPlaceFile <path>`.

- A launch that starts but fails to identify returns `launched: false` **with
  `started_but_unidentified: true`** and an `identified_by` field. **Do not
  re-launch.** The process is live and a second launch orphans it. Read the
  Studio log under `%LOCALAPPDATA%\Roblox\logs` for `State: OpenPlaceFailure`
  instead; a `name: null` check is meaningless on this route. **This bug once
  shipped and always reported failure on a successful launch, leaving the orphan
  invisible** - it is why the flag exists, not a hypothetical.
  *The `OpenPlaceFailure` string itself is uncorroborated.* No source in this
  repo contains it; the sibling `State: OpenPlaceInitialization` is real and
  appears in this machine's logs, but `OpenPlaceFailure` appears in none of
  them, and none of those 15 sessions failed a launch, so its absence bounds
  nothing. **Settles against:** one real failed launch.
- `action=list` returns `processes` and `mesh` as two lists, **deliberately
  unjoined** - the join is what cannot be trusted when two Studios share a place
  and both report mesh name `Place1`.

## MCP Server

Uses the **extended** Studio MCP server (`roblox_studio_mcp.extended_server`),
which adds **18** tools on top of the raw Studio MCP tools:

- `extended_write_script` - full-body script replacement with status return (`created` / `wrote` / `unchanged`)
- `extended_update_script` - batch edits with graceful skipping (`skip_missing`, `skip_no_ops`) and structured `UpdateResult`
- `extended_script_grep` - regex/substring grep with context lines, in file order (nothing ranks them) (`regex=true` for PCRE)
- `extended_script_search_and_read` - search for scripts + batch-read their source
- `extended_insert_asset_from_file` - insert local files (scripts via write_script, models via game:LoadLocalAsset, images via store_image)
- `extended_watch_output` - console lines since your last call, filtered by `pattern`, capped by `max_lines`
- `extended_run_tests` - play test + capture console output as test summary
- `extended_playtest_report` - verdict report over the same run; console/protocol evidence only
- `extended_execute_luau_from_file` - execute Luau source read from a local file
- `extended_breakpoints` / `extended_clear_breakpoints` - non-halting logpoints
- `extended_capture` - lossless PNG
- `extended_tree_snapshot` - bounded instance tree: className, child counts, `debugId`, truncation flags
- `extended_skill` - transport skills, read before driving the transport
- `extended_studio_identity` / `extended_list_studios` - instance targeting
- `extended_wait_for` - host-side polling, the only way to wait
- `extended_manage_instance` - Studio instances and places: list, places, make_place, launch, launch_uri, stop

### Registered as the `Roblox_Studio` MCP client.

### The tool list is budgeted

The tool descriptions are budgeted - a per-tool cap and a total cap - and
`tests/test_contract.py` enforces both. The list is paid on every call of every
session, so adding a tool is a deliberate decision about permanent cost, not a
free addition.

**No cap, usage or headroom figure is written here, and that is deliberate.**
This section has carried a wrong one three times: a total that survived a cap
raise, and two different headroom figures in *adjacent bullets* that disagreed
with each other and with the contract. That is the same drift that hit the tool
count in two other places, twice. Every figure belongs in one place only:

| want | read |
| --- | --- |
| the live caps and usage | `contract/tools.json` - `total_description_cap`, `per_tool_description_cap`, `total_description_chars` |
| whether a change fits | regenerate and read the diff |
| why a figure was what it was | `docs/EVIDENCE.md`, *The tool list is budgeted* |

`test_docs_freshness.py` enforces the rule above by failing if a cap-like figure
appears in this section. It encodes no number itself, so it cannot rot the way
the prose did. `test_contract.py` likewise derives its caps from the contract
rather than hardcoding them, so **the enforcement was never the thing that
drifted** - only the documentation was.

New surface is funded by trimming existing descriptions, never by raising the cap.

## Upstream checks
Read-only: `check_upstream.ps1` / `refresh_upstream.py --check`.
Refresh (Windows): `refresh_upstream.py --refresh --profile all`.

## Short commits

Subject ~60 chars, body ~700 unless the detail is nowhere else. What the repo
already records, point at instead. Rule: `CONTRIBUTING.md`.

## Where the record lives

`docs/EVIDENCE.md` is the record of what was **measured** versus **inferred**,
with provenance kept separate on purpose; `TODO.md` carries the open work and the
withdrawals. Read the first before proposing anything that depends on a prior
finding - several plausible-sounding ideas are already marked retracted, and the
reason is usually a measurement that contradicted the obvious reading.
