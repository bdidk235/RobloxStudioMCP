# TODO — open work only

> **Every open item in this repository, and the claims that have been
> withdrawn.** Nothing else. Closed research lives in
> [`docs/EVIDENCE.md`](docs/EVIDENCE.md) and in git history; this file used
> to hold all of it, and reaching the work meant crossing 1,300 lines of
> findings that were already settled.
>
> **Open work, then withdrawals.** `- [ ]` is work someone could pick up
> today; the count is whatever `- [ ]` returns, so it is not written here.
> Withdrawals are kept because the value of a ledger is that a retraction
> stays visible — an item struck from this list tends to be re-derived.

> **Provenance tags.** `MEASURED` / `DOCUMENTED` were executed or read and
> the output quoted. `INFERRED` is reasoning from a source not read.
> `UNVERIFIED` is a known unknown.
>
> **Standing constraint on live Studio work** — an instance the agent did not
> launch is off limits, reads included, unless a user puts it in scope. It is
> mirrored in `AGENTS.md` rule 1 and both must change together.

## Open items

- [x] **DONE 2026-11-23 — Studio's skill drift reported upstream.** `rbx-device-simulator-lua` says `execute_luau` cannot read `PlayerGui` in Play (three places) and to call a nonexistent `set_active_studio` (five); `submit_feedback` sent, 1,589 bytes, acknowledged. `rbx-*` skills are read-only here (`edit_skill` answers not found), so the correction we control is the steer text plus the `rsx-targeting.md` note.

- [x] **DONE 2026-11-24 — the pin is the default surface again: 39 tools, doctor PASS.** *(Superseded later the same day: 41, see the second 2026-11-24 entry.)*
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

- [x] **DONE 2026-11-24 — the pin is 41 tools, from a default-flag Studio, with
  both provenance fields filled.**
  `LOCALAPPDATA` pointed at the Windows tree, `ClientAppSettings.json` moved
  aside (sha256 `5807085f` before and after), a temp copy of the
  `Template_95206881` baseplate opened through `RobloxStudioBeta.exe --task
  EditFile`, one instance attached: `--live --profile default` wrote **41
  tools, `overrides: absent`, `profile: default`**, and `doctor` reported
  `OK 1 Studio instance(s)` plus `OK 41 tools, no drift`. Eight tools are
  override-only; the two of the earlier ten that now relay without overrides
  (`list_plugin_actions`, `open_plugin`) do so because Studio records
  `FFlagAssistantActivatePluginTool = true`. The 39-tool entry is superseded.
  A proxy with **no** Studio attached still answers 49 (its whole catalog), so
  extras are graded `ungraded` there instead of "upstream added a tool". Both
  measurements and the falsifiers: `docs/EVIDENCE.md`, *An unattached proxy
  relays its whole catalog*.
  **Beta features are per account**, not per build, and they do not explain the
  surface: `generate_animation` relays on a recorded flag, `look` is offered to
  nobody. Two pinned tools stay unexplained: `generate_avatar`, `open_cloud_invoke`.
  Correction and falsifiers: `docs/EVIDENCE.md`, *Beta features are per account*.

- [x] **DONE 2026-10-08 — `extended_skill` shipped 0 skills, and said nothing.** Measured before and after by building the wheel and installing it into a clean venv: the wheel had 29 entries, none of them markdown, because `skills/` sat at the repository root, outside the package, so `package-data` could not reach it. The loader then turned the miss into `[]` and the tool answered a successful call with an empty catalogue — the silent-empty class in this project's own terms, with a docstring above it asserting the opposite. Fixed both halves: the skills moved to `python/src/roblox_studio_mcp/skills/` with `["py.typed", "skills/*.md"]` in `package-data`, and `load_skills()` raises rather than returning empty. Verified by build: 37 wheel entries, 8 markdown, and 7 skills loaded from the installed copy. Full measurement and rejected alternatives in `docs/EVIDENCE.md`, *The skills were not in the wheel at all*.

- [x] **DONE 2026-10-08 — the skills folder move invalidated two paths that nothing guarded.** `test_skill_refs.py` computed its own folder from the test file's location, so after the move it would have globbed a directory that no longer exists and **passed vacuously**; `contract/find_unused_python.py` scanned a stale `skills/` path. Both updated, and `test_skill_refs.py` now fails if its folder disappears instead of iterating over nothing. The general shape: a test that derives its input from a path it does not assert is one rename away from being a test that cannot fail.

### Open items: skills and guards, reviewed 2026-10-01

- [x] **DONE 2026-10-05 — `skills/README.md` cost figures deleted, not corrected.** Both totals are gone and the ratio is cited instead. Re-measured before editing: the **body figure was wrong** (claimed 55,465, actual **72,139**) and the **index figure was right** (claimed 1,985, actual **1,984**), which is the worse outcome — one correct number beside a wrong one makes the whole line read as trustworthy. Nothing pinned either: the only gate is `index < bodies//4`, which passes at 2.7%, 7% and 25%. *An earlier revision of this item quoted 27,000 / 52,982 / 7%, and then a second revision quoted 55,465 — so the record of the drift was itself drifting, which is the argument for deleting the numbers rather than refreshing them.*

- [x] **DONE 2026-10-05 — the "never raise the cap" policy line was already gone.** `:110` already reads "The total was 2,700 until 2026-10-01, when it was raised to 3,200 by decision", and `:104-108` already points at `contract/tools.json` for the live figures rather than quoting them. Closed by reading the section, not the single line the item named — which is why this took a second pass.

- [x] **DONE 2026-10-08 — all five gaps closed in `skills/README.md`.** Reachability exception (OnStopped per-DataModel, verified at `rsx-breakpoints.md:164`), the read-before-driving rule (`AGENTS.md:195`), neither-tool-serves-the-other's-names, host-side identity state (`registry.py:1,60`), and the explicit `SKILL_IGNORED` note (`skills.py:49`). Each verified against source before writing.

- [x] **`rsx-playtest.md` — the file's only recipe is the call it says wedges.** Steps 2-4 instruct `ExecuteMultiplayerTestAsync` called directly, while the same file records that it blocks past 120 s and that the timeout is the exact condition that wedges the test service permanently. It also never mentions the confirmed `-task StartServer` route. **An agent following it ends up needing a Studio restart.**

  > **Resolved 2026-10-03** - **already fixed** before this pass (`rsx-playtest.md:226,236`); the tracker was stale, not the file.

- [x] **`rsx-playtest.md` — `extended_run_tests` overstates what it does.** "Starts the engine's runner" is wrong: it calls `start_play()` (the local single-player session) and never touches `StudioTestService`. `passed` is `not errors and not missing` over a console substring scan, and `test_paths` is optional — **so a place with no tests returns `passed: true`.** "Green-check only" in the tool description is right; "did the suite go green" is not.

  > **Resolved 2026-10-03** - **already fixed** - the description now reads "Play the place; console as {passed, console_lines, errors}".

- [x] **`rsx-playtest.md` — no `extended_wait_for` guidance**, so "poll until the count reaches N" names no mechanism. Two behaviours an agent needs are undocumented: a non-boolean return is `INVALID_ARGUMENT` (not a pass), and three hung polls abort `TIMEOUT` naming a restart.

  > **Resolved 2026-10-03** - **already fixed** - there is now a section on waiting plus a poll snippet.

- [x] **`rsx-playtest.md` — "all confirmed" is not true for three items:** `ExecutePlayModeAsync` appears nowhere else in the repo (its row's own class of claim, but unsourced); the `AddPlayers` 1–8 bound has no provenance; and the `EndTest` section is headed "Reproduced" with no `TODO.md` entry — and this file says the StartServer route works for `AddPlayers` **but not** for ending a test with a value, a combination the file presents as one loop. *(The line ref was `TODO.md:1687`, back when this file was 2,790 lines; it named a line that no longer exists, so it is dropped rather than renumbered.)*

  > **Resolved 2026-10-03** - **already fixed**; one residue survives: `ExecutePlayModeAsync` still appears at line 29 only, now marked unsourced.

- [x] **`rsx-playtest.md` — `IsRunning() and IsServer()` is called a confirmed gate** but the file's own evidence shows both true at the moment of refusal. As a preflight checklist it teaches a diagnostic that always passes. The real gate is whether the session can host players.

  > **Resolved 2026-10-03** - **already fixed** - the file now says the opposite, that it is documented and not the real gate.

- [x] **`rsx-playtest.md` — "no way to address the second or third client" is overstated.** Each `StartClient` is a separate process with its own mesh row and `studio_id`; the real gap is a convenience mapping, not reachability.

  > **Resolved 2026-10-03** - **already fixed** - reframed as a lookup gap, not a reachability limit.

- [x] **`rsx-targeting.md` — repeats a retraction TODO made twice:** "the URI route does not join". `logid.py` falls back to the place id and narrows by the `AutoRecovery_N` counter. **This one will re-stale from `logid.py`'s own module docstring**, which carries the same sentence — fix both or neither.

  > **Resolved 2026-10-03** - **fixed here, in both places** - `rsx-targeting.md` and the `logid.py:34-38` docstring that carried the same claim. The docstring also held a third stale figure (44/44), corrected in the same pass.

- [x] **`rsx-targeting.md` — stale numbers:** "47 of 47" logs carry the PID line (corrected to **64/66**, and the 2 exceptions are what `no_pid_reason` exists to explain); "64 KB prefix" (raised to **256 KB**); "3,809 bytes in every log measured" (largest of 43). It also never mentions `no_pid_reason`, so "no PID line" reads as "process is gone".

  > **Resolved 2026-10-03** - **fixed here** - now 64 of 66 with both exceptions named and `no_pid_reason` cited.

- [x] **`rsx-targeting.md` — the peer-implementation paragraph describes code that does not exist** (`RunService:IsEdit()` appears nowhere in `node/src`) and names the wrong gap: the real one is Node's inability to resolve `studio_id → PID`, per `IDENTITY.md`.

  > **Resolved 2026-10-03** - **fixed here** - replaced with the real gap (`logid.py` unported, per `IDENTITY.md`).

- [x] **`rsx-targeting.md` — missing `action=list`**, including that it returns `processes` and `mesh` **deliberately unjoined**; `extended_list_studios` vs `action=list` undifferentiated; no error code named (so a caller branching on `PLACE_NOT_OPEN` writes a dead branch); registry expiry and what `registered: true` actually means; and the macOS `lsof` counterpart flagged as unproven.

  > **Resolved 2026-10-03** - **partly fixed** - the action, its deliberately unjoined `processes`/`mesh`, and the name-collision caveat are now documented. Still open: no error code named (`PLACE_NOT_OPEN`), registry expiry, and the unproven macOS `lsof` counterpart.

- [x] **`rsx-capture.md` — the two "fixed" performance facts are Python-only.** The skill's own "identical pixels, either is safe" is what would make an agent swap implementations for speed. Now true on both (see fixed above).

  > **Resolved 2026-10-03** - **fixed here** - the two measurement sets are now attributed separately; `capture.ts` carries its own.

- [x] **`rsx-capture.md` — missing:** `save_path` failure mode (and `TODO.md`'s description of it is wrong — see below); that `extended_capture` **reports the `studio_id` it captured**, the cheap post-hoc check for the hazard the file spends 17 lines on; that PrintWindow is **not implemented here**; and that the chunk size is **not a caller knob** (no such parameter; unknown parameters are refused).

- [x] **`rsx-breakpoints.md` — the `added` / `removed` return keys are undocumented**, which makes its own "if you are not sure, set it" advice wrong in exactly that case: if one is set, the call removes it and hits go to zero, which reads as "that line never ran".

  > **Resolved 2026-10-03** - **fixed here** - documented as mutually exclusive, which is what makes the old "set it and check for hits" advice wrong. Noted, not fixed: `hit_prefix` and `how_to_read_hits` are also undocumented.

- [x] **`rsx-breakpoints.md` — the registry can desync** (it mirrors, never reads engine state), so a Studio-side breakpoint is invisible; "no enum that can disagree with the actual state" overstates.

  > **Resolved 2026-10-03** - **fixed here** - the desync consequence is now stated where the mirroring is described.

- [x] **`rsx-breakpoints.md` — `log_expression` failing is advice, not enforcement** (`breakpoints.py` only defaults it; no validation), and `log_expression: ""` is silently replaced rather than honoured.

  > **Resolved 2026-10-03** - **fixed here** - heading retitled; the code's default-and-pass-through behaviour is stated. `log_expression: ""` being replaced rather than honoured is now covered by that same sentence.

- [x] **`rsx-breakpoints.md` repeated the unscoped one-line console claim** (scoped in `rsx-console.md`). **Already fixed** before this pass — re-measured 2026-10-05 at `rsx-breakpoints.md:121-128`, which now says the shape is consumer-dependent and names the agent caller path; the tracker was stale, not the file.

- [x] **`rsx-discovery.md` — `RunService.IsEdit()` is described backwards:** "a parse error, not a nil call" is wrong twice. It is valid Luau; the engine says `attempt to call a nil value (field 'IsEdit')`, which the project's own classifier maps to `LUA_ERROR` — so the distinction the skill draws is not one the codebase makes.

  > **Resolved 2026-10-03** - **fixed here** - `errors.py` maps `attempt to call` and the parse failures to one `LUA_ERROR`, so there is no distinction to act on.

- [x] **`rsx-discovery.md` — its own "RIGHT" snippet throws** on the case two sections later documents: `ipairs(GetMethodsOfClass("StudioService"))` where the function returns nil. Needs `or {}`, which is the guard the same file teaches later and never connects.

  > **Resolved 2026-10-03** - **fixed here** - the snippet now `pcall`s the call and iterates `ok and methods or {}`.

- [x] **DONE 2026-10-08 — evidence classes separated inline; sourceless member deleted.** The `StudioTestService` row now marks confirmed members vs `ExecuteMultiplayerTestAsync` (unconfirmed, with pointer to the note). `GetTestArgs` appeared nowhere else in the repo (verified by grep), so it was deleted per the delete-rather-than-correct precedent.

- [x] **DONE 2026-10-20 — `rsx-discovery.md` — the remainder is closed, and the title's "missing" was stale.** The file has existed since 2026-10-08; what was actually open was one sub-item: "`settings()` still sits under the reflection heading rather than in the capability story, so the no-process-id ruling is incomplete". It now sits in the capability story, with the reason it belongs there: `settings()` is one of the **probed-and-ruled-out** paths to a process id (`os.getpid`, `ProcessService`, `game.ProcessId`, `DiagnosticsService`, `settings()` — `docs/EVIDENCE.md:210`), and that list is what leaves `game:GetDebugId()` as the only in-band identifier. The mechanism is marked unverified (capability-gated or simply absent is not established) rather than asserted. The file also gained a "What is in the tree" section for `extended_tree_snapshot` — the bounded, diffable read, next to `rbx-scene-analysis` for "what is here" against `search_game_tree` for "where is X". Suite 923 passed.

- [x] **DONE 2026-10-08 — every sub-item closed.** Slice (done 10-05), ` 1->` warning, dead `REQUEST-luau-return-shapes.md` pointer, wait-for hung-poll abort section, second-content-block note. Nothing on the original list remains missing.

  > **Partly resolved 2026-10-03** - the tracker had marked the whole item done on the strength of the slice fix alone. Re-opened 2026-10-05 against the file.

- [x] **DONE 2026-10-08 — all three sites scoped.** `breakpoints.py:32-35`, `extended/skills.py:10`, and `python/README.md:194` (which also now notes `extended_capture` encodes host-side, verified at `capture.py:454`) all state both console shapes. The skill already scoped it, so the code caught up to the docs rather than the reverse.

- [x] **DONE 2026-10-08 — `test_dispatch_coverage.py` drives all 16 tools through `_handle_message`.** Bare calls must fail with the handler's own `INVALID_ARGUMENT`; the rest must answer with a result or declared-code error. Each dispatch is time-boxed at 20 s.

- [x] **RETRACTED 2026-10-03 - moot: the Python guard has its dispatch-path test and the Node side is gone.** ~~Two of my own test fakes were wrong in the same way on both sides** - bare objects where the code calls `.json()`. The guard reported "could not check" and the refusal test passed **for the wrong reason**. Mirrored suites caught it, which is the strongest argument yet for the habit.~~

- [x] ~~**`skills/` is untracked and the repo has no CI over it.**~~ **Withdrawn 2026-10-03 - false on both counts.** `git ls-files skills` returns 8 files, none ignored; `ci.yml:35` runs `python -m pytest tests` on a two-OS matrix and `test_skills.py` loads the real directory. The real gap is narrower and recorded separately.

- [x] **DONE 2026-10-08 — the cheap floor exists as `test_skill_refs.py`.** Every `file:line` pointer in `skills/*.md` must name a real file and in-range lines; mutation-proven by planting a bad pointer. It judges reachability, not truth, exactly as the item prescribes.

- [x] **`TODO.md`'s description of the `save_path` failure was wrong** - it said the message survived while the `INTERNAL_ERROR` item said it was discarded, and the two contradicted each other. **Both are now moot**: re-measured 2026-10-05, the code raises `INVALID_ARGUMENT` with the recovery message intact (`capture.py:415-439`), so this file and `skills/rsx-capture.md` agree again.

- [x] **DONE 2026-10-14 — Unsourced figures across the skills.** All six claims
  now carry terse `(unverified)` labels at the exact claim sites, via the blind
  A/B adjudication (P2 over P1 on placement and restraint) merged as `1b08f53`:
  0.002 px (`rsx-capture.md`), ReadPixels/ViewportFrame (`rsx-capture.md`),
  139-char sample (`rsx-console.md`), GetClass nil / 50 methods / ~640 classes
  (`rsx-discovery.md`). Nothing invented, no provenance claimed.

- [x] **`extended_capture`'s `save_path` failure raised an undeclared code.** **Fixed before this pass** — re-measured 2026-10-05 at `capture.py:415-439`: it raises `INVALID_ARGUMENT` (in `ALL_CODES`) and the `CAPTURE_OK_RECOVERY` message survives, with `capture.py:416-426` recording why. The tracker was stale on all three counts — the code, the discarded message, and the `UNKNOWN` the caller saw.

- [x] **CLOSED 2026-10-08 — premise does not survive reading, nothing to fix.** None of the unsourced-figures item's figures (`640`, `50 methods`, `GetClass`, `0.002`, ViewportFrame, `139`) appears in `rsx-playtest.md` (verified by grep: all zero), and every *confirmed* marker in the file carries adjacent evidence — the AddPlayers 1→2 transcript, the refusal output, the up-front evidence-status section separating confirmed from unverified. The file already meets the standard the item asks for.

- [x] **DONE 2026-10-08 — both keys are documented in the skill.** `hit_prefix` and `how_to_read_hits` (returned at `extended_server.py:1053-1054`) now appear in `rsx-breakpoints.md` with their literal values, so callers stop re-deriving them.

### Remaining

- [x] **DONE 2026-10-08 — `test_path_spelling_sweep.py` keeps the class closed.** It fails on any assert line naming a path by spelling, with a reason-bearing `spelling-ok` escape hatch (two legitimate cases carry one). The `954e07a` instances stay fixed; the sweep stops the fourth.

- [x] **RETRACTED 2026-10-03 — moot: the repo is Python-only and the Node client is gone, so there is no second implementation left to wire up.** ~~The one real difference: identity resolution — and the code is already written.** `logid.ts` (86 KB) and `locks.ts` are ported and tested; `logid.test.ts` has 60-odd references. What is missing is the **call site**: `instance.ts` never imports `logid.ts`, so `listStudioProcesses` derives role and place from the command line (`processRows`, `roleFromCommandLine`, `placeFromCommandLine`) and `stopProcess(pid)` has no PID to be given. With two Studios on one place — the current state on this machine, both named `Place1` — Node **cannot say which is which**, so `action=stop` refuses rather than terminating the wrong process. **Closing it is now a wiring change, not a port: import `logid.ts` where `processRows` supplies role and place, and decide what a log with no PID does — it must be an error, never a silent "no identity".** Corrected 2026-10-03; this item previously said the module was unported and put the figure at 1,012 lines, which was wrong.~~

- [x] **SUPERSEDED 2026-11-23 — description budget: 17 tools, 8 chars of headroom.** Re-measured 2026-11-11 after `extended_update_script` gained its anchoring parameters: **3,192 of 3,200** (live figures in `contract/tools.json`). *History: 2,897 when first written (drifted); 3,025 on 2026-10-05 (175 headroom); 3,104 on 2026-10-14 after the `extended_skill` rbx-relay note (96 headroom); 3,126 at `f9ec8b8`; 2,705 after the three longest descriptions were rewritten to steering-only (`b611d92`); 2,916 after the four missing steering notes were added back (`b090bf7`); 3,084 on 2026-10-20 after `extended_tree_snapshot` (168 chars) was added as the 17th tool; 3,192 on 2026-11-11.* **8 chars is not a word** - the next addition has to be funded by trimming, not by headroom, and a new tool remains a decision for the user, not an accident. **What ended it, 2026-11-23:** a deliberate raise, `TOTAL_CAP` 3,200 -> **4,200**, for three facts the descriptions could not carry - the skill namespace (`rsx-*` local, everything else relayed, roster on another tool), the PNG-vs-video split, and `started_but_unidentified` meaning do not relaunch. Usage went 3,509 at the raise, 3,747 after the `execute_luau` datamodel correction, leaving **453**. The trimming argument above is history, not policy: the number lives in `contract/build_contract.py`, and `AGENTS.md`'s budget section still forbids quoting a figure.

- [x] **DONE 2026-10-20 — `extended_tree_snapshot` built and verified live; the peer has its dependency.** A cross-session peer (Linux-side, scoping its own agent-facing server) asked on 2026-10-20 whether to plan around a bounded live-tree read here. It is built: `extended/snapshot.py`, advertised as `extended_tree_snapshot` (17th tool, 168 chars of description; total **3,084 of 3,200**), with `python/tests/test_tree_snapshot.py` (29 tests). Live against the user's scoped Studio: a subtree walk returned 200 nodes with `truncated`/`depth_limited` set, the whole tree at `max_nodes=1000` returned 1,000 nodes in 70,171 chars, a non-existent path returned `ERR NOT_FOUND`, and a deliberately over-cap walk **truncated the return channel and the guard caught it** (`SIZE_LIMIT`, not a half-read tree).
  *What it is:* a bounded read of the instance tree — nodes with className and child counts, plus flags for what was cut. **Not a diff**: the previous snapshot and the comparison belong to the consumer's store, because this server keeps no state and should not grow any. The seam is one-way by design.
  *The bounds are the point.* The `execute_luau` return channel truncates with no error, so a snapshot that lost its tail would read as a complete tree. The walk ends with a trailer line, and a missing trailer is a `SIZE_LIMIT` refusal — measured live, not assumed.
  *The path is spliced into code*, so it goes through the shared regex-only validator (`writer.validate_game_tree_path`); the bare root `game` is the one case it does not cover, handled in `snapshot.validate_root_path`. A path with a space cannot be addressed (a service called "Run Service" cannot be a root) — reported in the result, because the *output* paths carry the real names.
  *What it cost:* nothing was trimmed. 168 of 284 spare was enough, so the budget never bound.

- [ ] **Open Cloud release: one claim still unmeasured.** The 2026-11-04 announcement (DevForum topic 4975849) added `open_cloud_invoke`, a per-game MCP permission page, and three skills; the tool surface is in `contract/upstream_live_dump.json`. **Two of the three claims closed 2026-11-08** on place 115059942886966 with a Studio the agent launched: (1) the missing-scope error is the pre-flight `Could not acquire an Open Cloud access token: Scope 'X'…` string when `scopes` is passed, and a `403 INSUFFICIENT_SCOPE` when it is omitted; (2) `files` uploads behave as described — the gates fire extension-then-directory, and a real upload of `happy.png` from the approved directory returned asset `88700585882443` (`Approved`, `Active`), read back independently through the API-key path. Details in `docs/EVIDENCE.md`, *Upstream surface drifted 28 → 35*. **Still open:** the announced "each place gets a new Studio ID when you switch places". It would make the per-instance id rules in `rsx-targeting` incomplete, and it needs two places and a switch *inside one Studio*. Two launches of the same place gave different ids (`b9d0dbfb` → `22f54ada`), which re-confirms ids are not durable but does not test a switch.

- [ ] **`save_place`: every status is measured; what remains is the timeout on big places.** Local, measured 2026-11-11: `NotNeeded` (`location: LocalFile`) when clean; `Saved` (91,210 -> 91,474 bytes on a throwaway, 39 MB on `stress-city`); `Busy` during a playtest; `NeedsUserAction` (`location: Unsaved`) on a never-saved `Place1`; `Failed` from a cross-client file collision. Cloud, measured the same day: `Saved`, `location: TeamCreate`, `version: 76` on a published place. **Corrected:** the status was right and the `filePath` was wrong - it is the Windows path with `C:/Users/User` rewritten to `/home/ai`, so stat Studio's own path, not the reported string. **Size is the driver, measured:** on the 39 MB place a real save takes 4-7 s and 4 of 16 solo saves timed out with `Target is not reachable` while the write landed anyway (4 of 4 failures checked); on a 91 KB place the same loop returned 10 of 10 `Saved` in 0.3-2.3 s. **Still open:** it is not a fixed cutoff - successful 39 MB saves ran to 5.9 s while one timed out at 4.1 s - and `Busy` remains unreachable from any save at any client count. Detail in `AGENTS.md` rule 3 and `docs/EVIDENCE.md`.

- [ ] **The PrintWindow *implementation* is not in the repo - only its measurement is.** Worth being precise about, because the 48-205 ms figure reads as though the code exists. It does not: no `PrintWindow` call exists in `python/src`. The chain up to the PID is built (`logid.resolve`), but the window tail is not written, so shipping it is new code, not wiring.

- [ ] **Upstream text grows, and our cap does not cover it.** Measured 2026-10-20 on a live capture: `skill`'s description went 3,011 → 4,860 chars (**+1,849**) in nine days, and `generate_texture` gained an optional `model` parameter. Both are the grader's WARNINGs, and the warning says why: "the list is paid on every session". The description cap in this repo (3,200 then, **4,200 since 2026-11-23**) governs **our own extended tools** only — relayed text is outside it, so upstream can add a session's worth of tool list and this repo's budget says nothing. **Re-measured 2026-11-05 after the Open Cloud release:** `skill` 4,860 → 8,997 (**+4,137**, it embedded the then-enabled 15 of 17 entries) and the relayed total 26,809 → 34,933 chars (**+8,124, +30%**) across 28 → 35 tools. **Re-measured again 2026-11-08:** `skill` 10,013 chars embedding 17 of 17, total 35,807 - the embedded set follows the operator's roster, so its length moves with a settings change and not with the server. **2026-11-11:** the surface itself moved, 35 → 38 tools (`generate_animation`, `save_place`, `submit_feedback`), total 38,535 chars. See `docs/EVIDENCE.md`, *Upstream surface drifted 28 → 35*. Two consequences remain: the `generate_texture` case is a **deny-listed tool that gained capability while disabled**, so the deny-list's rationale needs a look rather than a silent keep; and the `capture_plugin_gui` entry in the operator deny-list is now moot (the tool is gone upstream). **2026-11-23:** `skill` is gone (replaced by `get_roblox_skill` / `list_roblox_skills`), so that rationale is moot - but `generate_texture` is **not** gone: the proxy still lists it and only this repo's deny-list hides it. That distinction was recorded wrongly here and is corrected above. Neither is a code change - both are operator decisions, and the config lives outside the repo. **Re-measured 2026-11-28: 41 tools, 33,695 chars - *down* 4,840 from the 38-tool capture**, because `skill` (9,948) became `get_roblox_skill` (345) plus `list_roblox_skills` (2,842). So this is a risk with a shape, not a trend: one tool can carry a quarter of a session's budget. The number is now **recorded rather than hand-measured** - `contract/upstream_tools.json` carries `description_chars_total` and the doctor prints it beside "no drift" - and no cap is added, because the 4,200 limit is this package's own extended text and this text is Studio's. Two corrections: `capture_plugin_gui` is not gone upstream, only absent from the *default* surface (present with overrides, gate `FFlagAssistantListPluginGuisTool`); and `generate_texture` still advertises its `model` parameter while deny-listed. What stays open is the operator decision alone: six of the seven deny-listed names are still on the default surface, hiding 2,734 of those 33,695 chars - keep, shrink or drop each entry. Detail and falsifiers: `docs/EVIDENCE.md`, *The relayed text shrank while the surface grew*.

- [ ] **`ExecuteMultiplayerTestAsync` still unverified**, and blocked behind a real constraint: a direct call blocks past the 120 s tool-call timeout, while `task.spawn` around it dies with the call's context and can wedge the test service. Those two are in tension, and resolving it needs either a way to hold a call open (a scratch instance acting as a mailbox) or a persistent host. The `-task StartServer` route sidesteps it for `AddPlayers`, but not for ending a test with a result value.

- [ ] **Chrrxs' 7-tool playtest surface still not built.** Their advantage is not `AddPlayers`, which we now have; it is ending a test with a *value* (an assertion result), per-client `LeaveTest`, and a stop path that separates "no test running" from "signal did not propagate". Take their granularity, keep our descriptions. Every call needs `studio_id`, since a play session belongs to one Studio.

- [ ] **`OnStopped` mode for breakpoints.** `rbx-debug` documents `OnStopped` + `GetVariables`/`Evaluate` and says to prefer it over logpoints for richer state. Ours is logpoints only, so capturing two locals means string concatenation and parsing. Constraints: `OnStopped` is per-DataModel and does **not** propagate edit -> play DMs, and a callback that throws **resumes by default**, so it must return an explicit `Enum.DebuggerResumeType`.

- [x] **CLOSED 2026-11-11 — not work: a capability gap with a shipped substitute.** `screen_capture` PNG** (request P0.2b) is **not possible** - it is a relayed Studio tool and we cannot add parameters to it. `extended_capture` supersedes the need.

- [ ] **Schema is now about half the footprint, by count — slightly over.** Re-measured 2026-11-11: **3,367 schema chars against 3,192 description chars — 51.3%**. The schema side grew 3,091 -> 3,367 when `extended_update_script` gained `strict` and the anchor report, so its old "unchanged since 2026-10-14" note no longer holds. *History: "7,141 of 9,502" (75%, overstated ~2.3x); 3,144 vs 3,025 (51%) on 2026-10-05; 3,091 vs 3,104 (49.9%) on 2026-10-14; 3,091 vs 2,916 (51.5%) on 2026-10-20. The conclusion survives; the numbers keep not.* Method, so the next reader can reproduce it rather than trust it: sum of `len(json.dumps(tool["schema"], sort_keys=True))` over the 17 rows of `contract/tools.json` (the *normalised* schema, not the full input schema — the full one measures 12,358 and would overstate ~4x), against the contract's `total_description_chars`. `replaceAll` costs none of it - it is an alias *inside* `edits[]`, which the normalised schema flattens to `items_type: object` - so that question is whether the alias is worth keeping at all, not what it costs.

### To do (recorded 2026-09-30, not yet built)

- [x] **DONE 2026-10-08 — shape faults fail fast with `INVALID_ARGUMENT`.** Non-`game.` `root_path` and non-integer/out-of-range `max_results` raise before any Studio call, matching `script_grep` strictness (`_bounded_int`). Residual, documented in the docstring: a *well-formed* path naming nothing that exists still returns `[]`, because non-existence needs the round trip whose error shape is unverified without live Studio.

- [x] **Capture `save_path` failure emitted an undeclared code (MEDIUM).** **Fixed before this pass** — re-measured 2026-10-05 at `capture.py:415-439`, it raises `INVALID_ARGUMENT`, which is in `ALL_CODES`. This item and the one under *Remaining* said the same thing twice; merged into the entry there. Kept rather than deleted, because the reasoning is what stopped it recurring.

- [x] **The closed-set gate had a reverse gap** (mine, found via the above). **Already closed** — re-measured 2026-10-05: `test_closed_sets.py::EveryRaisedCodeIsDeclared::test_no_raise_site_names_an_undeclared_code` scans every `ToolError("CODE"` literal across `src/` and asserts membership in `ALL_CODES`, which is the direction this item asked for. Its docstring names `INTERNAL_ERROR` as the defect that motivated it. The Node half is moot: the repo went Python-only on 2026-10-03.

- [ ] **Scope the console one-line claim (LOW-MEDIUM).** The fuzzer measured real newlines through the agent caller path, so `rsx-console.md`'s absolute prohibition ("match the pattern, do not parse lines") is consumer-dependent. Skill edit: state which path the one-line shape holds on instead of asserting it universally. No code.

- [x] **DONE 2026-10-20 — no delete tool, by user ruling: use `execute_luau`.** The maintainer ruled: "No delete_instance, just use execute_luau". The ruling is right on the merits, and not only because `:Destroy()` works. `execute_luau` runs arbitrary Luau **by design** — upstream's own description places no restriction on what the code does, and `:Destroy()` is ordinary Luau, not a workaround. Proven live 2026-10-15 on the user's scoped Studio: `game.PluginGuiService.RBXCapture:Destroy()` removed the capture scratch and a follow-up `FindFirstChild` returned true. A guardrailed delete tool would also have been **partial protection at best**: `execute_luau` stays available, so the same destructive call remains one line away, and a tool that removes a capability the caller can already exercise buys less than its description length costs. The cost that remains real: the *litter* (fuzz scratch, capture scratch) has no automatic cleanup, because nothing in this repo knows what is safe to remove. **This closes the "no delete tool" item and the framing behind it** — it was an interface gap, not a capability gap, and the interface gap is not worth a permanent slot.

- [x] **RETRACTED 2026-10-03 - moot: with one implementation there are no pairs to divide.** ~~Pin description raw-identity.** The three pairs just converged to byte-identical text, and nothing stops the next one-sided edit from re-dividing the budget asymmetrically. A test asserting raw equality across the 16 pairs costs nothing and fails symmetrically.~~


### macOS


- [ ] **`platform.parse_ps_row` and `platform.attached_pids` (lsof) are unproven on a Mac.** Both are unit-tested against captured macOS-shaped rows, but `lsof -iTCP:13469 -sTCP:ESTABLISHED -t` is inferred from the Windows equivalent's semantics, not observed.

- [ ] **The gating measurement is still not made, and I am not going to call it settled.** Four converging pieces of evidence that the `UIThreadNotifier ... for process 'N'` line is present on macOS: 1. FLog is one documented format across Player/RCC/Studio. 2. The filename format is byte-for-byte the same shape. 3. The channel is engine-level, emitted by shared C++. 4. **`Superwheat/renium` uses that exact marker on macOS** - its `studio_log_for_process` sits behind both the `#[cfg(windows)]` and `#[cfg(target_os = "macos")]` process enumeration, so its macOS branch would simply never work if the line were absent. (Correction 2026-10-11: the repo is real - github.com/Superwheat/renium, Rust sync tool, verified by direct fetch after a research subagent wrongly reported it nonexistent. But the marker claim itself is still unverified from their source; only existence was checked, not the function.)

- [ ] **FLog has four format types and this project only parses one.** Type 4 is `ISO8601Z,TimeSinceStarted,Thread,LogLevel [FLog::...]`; type 1 is `UnixTime,Identifier,LogLevel [FLog::...]`, type 3 is `TimeSinceStarted Thread: message`. The parser's negative lookahead for `\d{4}-` assumes type 4. That is a **Windows-side** robustness gap too, not just a macOS one: an older-format log would be read as having no PID.

- [ ] **No macOS equivalent for the fast capture path.** Win32 `PrintWindow` has no counterpart; `CGWindowListCreateImage` is deprecated and needs screen-recording permission. So macOS capture stays on the engine path at ~1.7 s, and the PrintWindow work does not port.

### Found by external review 2026-10-07, verified against source

Eight defects and two stale figures, every one reproduced at the line cited. Verdicts, refutations and provenance: [`docs/EVIDENCE.md`](EVIDENCE.md), *External review of 2026-10-07*. Ordered by severity, not by the reviewer's order.

- [x] **DONE 2026-10-08 — `stop` routes through `platform.terminate`; the false docstring is corrected.** `terminate_process` now delegates instead of hardcoding `powershell`; `platform.terminate` no longer claims exclusivity. Covered by `TerminateProcessRouting` (4 tests). Residual, unchanged: no Mac was available, so the `kill -9` branch is correct-by-construction — same standing as every other macOS path.

- [x] **DONE 2026-10-08 — see above; fixed together, not separately.**

- [x] **DONE 2026-10-08 — route 1 verifies the pid or says `verified: False`.** A lone arrival is checked against the launched pid's own log identity: match → `verified: True`; unreadable → row returned with `verified: False`; mismatch → falls through to routes 2/3. The `>1` refusal is untouched. Covered by 3 new route-1 tests.

- [x] **DONE 2026-10-08 — the listed call sites are off the loop.** All three `list_studio_processes` reads, the 2s poll sleep, and the universe fetch now yield via `to_thread`/`asyncio.sleep`. Residual, out of scope: `logid` file reads on the route-2/token-fallback paths are still sync (~0.1s each).

- [x] **DONE 2026-10-08 — the comment now describes the loop.** `allow_console_write` authorises one token per candidate *in this launch's set*, including unnamed Studios; outside that set it grants nothing. The behaviour is unchanged, the claim is now true.

- [x] **DONE 2026-10-08 — revalidation lands; schema-level confirmation deliberately does not.** `revalidate_pid_for_stop` runs between resolve and kill (liveness, then log/task identity) and refuses with `stopped: False` instead of terminating; covered by `test_stop_revalidation.py` (8 tests). No `dry_run`/`confirm` was added: that would break the tool surface for existing callers, so confirmation stays a caller-policy decision, recorded here rather than silently dropped.

- [x] **DONE 2026-10-08 — the ordering is fixed defensively.** The new-PID scan now precedes the `proc.poll()` exit check, and the exit report fires only when no new PID was seen. The handoff premise itself remains untested.

- [x] **DONE 2026-10-08 — explicit guarded cleanup exists; automatic cleanup deliberately cut.** `cleanup_throwaway_place` removes only `roblox-studio-*.rbxl` inside the platform temp dir and never raises; covered by guard tests. An age-based sweeper was built on the branch and **removed before merge** as speculative surface (arbitrary threshold, uncalled by anything). What remains: no caller invokes the cleanup yet, so accumulation persists until it is wired into a lifecycle — a follow-up, not a pretended fix.

- [x] **DONE 2026-10-08 — the §0 pooled-scratch proposal was analysed and REJECTED with measurements; nothing implemented.** One reusable scratch path with a ≤4 suffix pool is **not strictly better** than `mkstemp` per call, so the honest move was a non-change. Four measurements, all run here:

  * **Concurrency — the pool starves, and a lock does not save it.** A claim protocol (O_CREAT|O_EXCL per pool member, held while the Studio runs) under 12 concurrent claimers gave **296 of 300 requests no file at all**: 4 members, none released. So the design must either **refuse** (today every `make_place` succeeds — measured: 100 of 100) or **hand back a member a live Studio already has open**. `locks.py` offers no mutex — its seven functions all read Studio's own `.lock` files, nothing acquires one. An `asyncio.Lock` would be dead weight besides: `serve()` awaits `_handle_message` in a `while True` (`extended_server.py:1796-1807`), so two calls in one host cannot interleave, while the multi-host case that *does* race is measured real (8 `StudioMCP.exe` proxies for one attached Studio, same user, same `%TEMP%`). No lock exists that covers it.
  * **The reuse branch lands on a destructive path.** For a file launch the mesh name **is** the opened file's basename (`logid.match_mesh_name:1167-1189`, `instance.py:202-222`). Measured: two Studios on one path → `match_mesh_name` returns **2** candidates and `ambiguous_reason` says the name does not identify one process, so `resolve_pid_for_studio` sets `needs_console_write` — the authorisation-gated last resort becomes the *normal* path for `stop`. Two Studios on two unique paths → **1** candidate, exact. `_identify_launched` route 1 (the before/after mesh diff) is what copes with shared names on the *launch* side; `resolve_pid_for_studio` has no equivalent, and this repo has already killed the wrong Studio once. So the pool converts an exact resolution into an ambiguous one, in exchange for eliminating a class whose measured volume is **1 file**.
  * **The baseplate is still required, and reuse breaks the copy's contract.** With no discovered baseplate `make_throwaway_place` raises `FileNotFoundError` (measured). Re-copying over a member each call restores pristine content but collides with a Studio still holding that file open — the same sharing-violation class the existing docstring records for Windows deletes. Handing the member back uncopied silently changes "copy a discovered baseplate to a temp file" into "here is whatever the last session left in it".
  * **Backwards compatibility holds for the *old* names and fails for the *new* ones.** `cleanup_throwaway_place` still removes a legacy `mkstemp` name (measured True). But the exit criterion's second half — `tempdir | grep roblox-studio-` empty — **contradicts the proposal's own naming**: a pool file called `roblox-studio-scratch-0.rbxl` always matches (measured 1 hit), so only a rename away from the prefix satisfies it, and that renamed file is refused by the guard built from `THROWAWAY_PREFIX` (measured False). The criterion is unachievable as written without either weakening the guard or leaving the 4 pool files grep-visible.

  Residual, unchanged and now the only real gap: **no tool can delete a minted place** — that is the delete-tool item below, and `contract/tools.json` measures enough headroom today for a ~150-char one. Accumulation is bounded by the number of `make_place` calls the caller actually made, and `cleanup_throwaway_place` is ready for that tool. Do not re-derive this; re-open only with a measurement that refutes one of the four above.

- [x] **DONE 2026-10-08 — the rotted figure is gone.** The comment now says "unchanged pass count" with no number. Residual, needs a decision: `requires-python = ">=3.9"` is declared while CI pins 3.12, so the floor is never exercised — left alone as potentially breaking.

### Security audit 2026-10-08: fix in severity order, A1 first

External audit, PoC-confirmed where stated, verdicts in `docs/EVIDENCE.md`
(*External security audit*). Severity is the auditor's; the file:line pointers
were re-verified here for A1 and A3 before recording.

- [x] **DONE 2026-10-09 — `extended_capture`'s `save_path` confined and its read-only mark dropped.** `save_path` routes through the same `_confined()` as the other file tools; `extended_capture` is out of `_READONLY_TOOLS` and into the `writes` set in `test_readonly_hints.py`, so the gate sees the reclassification. A directory destination keeps its `INVALID_ARGUMENT` path on purpose — that is not an escape and must not report a capability fault — and `contract/errors.json`'s save_path site is `CAPABILITY_DENIED` now. Tests were retargeted to run inside the cwd, and `test_capture.py` proves an outside-root write is refused and never performed.
- [x] **DONE 2026-10-09 — confinement is operator policy; the model-set flag is gone.** `allow_outside` no longer exists on `_confined`, `insert_asset_from_file`, `execute_luau_from_file`, either tool schema, or either dispatcher: direct callers get `TypeError`, tool calls carrying it are refused before dispatch with `INVALID_ARGUMENT` naming the migration (`ROBLOX_STUDIO_MCP_FILE_ROOT` / `ROBLOX_STUDIO_MCP_ALLOW_OUTSIDE=1`) — never a silent default. The root is `file_root()` (`extensions.py`): the env override resolved, else the working directory at call time (today's behaviour, and read per call so a chdir is honoured honestly). Verified: the auditor's PoC (`_confined(secret, allow_outside=True)` + `file_type="script"` read-back) now fails at the gate with `CAPABILITY_DENIED` before any read, and both schemas no longer declare the flag. Surface change is exactly the two removed properties (`contract/tools.json` regenerated: 16 tools, 2,982/3,200); no error code changed, so `contract/errors.json` is untouched. Pinned by `test_path_confinement.py::RemovedToolArgumentIsRefused` (dispatch refusal + PoC first-call refusal + schema absence) and operator-switch/root-override tests in `Confinement`.
- [x] **DONE 2026-10-09 — one shared game-tree path validator (`writer.validate_game_tree_path`).** `^game(\.[A-Za-z_][A-Za-z0-9_]*)+$` applied to `target_path` (write + update, via `_split_target`), `parent_path` (insert) and `root_path` (`script_search_and_read`, which previously had only a prefix check, and `script_grep`, which had none) — unified, not duplicated. Anything with whitespace or a newline is refused with `INVALID_ARGUMENT` carrying the received value. Proven: the auditor's newline PoC (`game.Workspace\nprint("PWNED")\n--.Evil`, which executed `print("PWNED")` via `local parent = {container}` before the fix) is now refused before any Studio call. Pinned by `python/tests/test_game_tree_paths.py` (10 tests); `contract/errors.json` follows the unified wording on the three affected sites.
- [x] **DONE 2026-10-09 — A4 and A5 closed together, because neither is a guard alone.** Four changes, each with its own tests:

  **A4 (the pool).** The console-token fallback no longer widens. It used to be `pool = [{"pid": p} for p in candidates] if candidates else attached` on the named path and `pool = [...] or all_processes` on the unnamed path, and inside `_resolve_by_console_token` an empty `candidates` meant `allowed = None` — *any pid is acceptable*. A token printed into the one Studio the caller named could therefore be read out of any log and attribute an arbitrary, unrelated pid. Both call sites now refuse on an empty candidate set, and the empty-pool check moved **ahead of the token print**, so a refusal no longer costs the user a line in their console first.
- [x] **DONE 2026-10-09 (cont) — A4 graceful half.** `platform.request_exit(pid)` posts `WM_CLOSE` (`taskkill /PID`, no `/F`) on Windows and `SIGTERM` on POSIX, and `terminate_process` polls liveness for the grace window before `platform.terminate` forces. The docstring had promised this for years while the body killed immediately and used `grace_seconds` only to wait for the corpse afterwards. `Stop-Process` is deliberately *not* the gentle half — Microsoft's own reference says it terminates either way and `-Force` only suppresses the prompt.
- [x] **DONE 2026-10-09 (cont) — A5 the witness.** `revalidate_pid_for_stop` ends with `_independent_witness(target)`: the mesh attachment set and/or an AutoSaves `.lock` must confirm the pid, or the stop refuses. **No witness, no kill** — the strict direction, because a refusal costs a re-resolve and a wrong kill costs the user's unsaved work in an unrelated process. A raise from either witness read is a missing witness, never a contradiction. The dispatch raises `WITNESS_MISMATCH` (a new declared code) so the refusal is an error rather than a soft result; the ordinary "that pid has gone" case stays a result so callers that already branch on it keep working.
- [x] **DONE 2026-10-09 (cont) — A4 `dry_run`.** Added to the `stop` schema, backward compatible, no `default` (this project rejects a default on a non-required argument). It reports the pid that *would* be stopped, what resolved it, and whether an independent witness would confirm it — including the findings that would refuse a real stop, since a dry run must never raise for finding the problem it was called to find. It also withdraws the console-write grant: the token is the one side effect `stop` is otherwise permitted, and an inspection that leaves a mark on the user's console is not an inspection.

  **Two tests pinned the vulnerability, not just its absence.** `test_parent_edge.py::test_the_fallback_pool_is_every_process_when_nothing_anchors` asserted that an empty candidate set produced a pool of *every live process* — with a docstring arguing that refusing "would replace a resolvable case with an error". Both its body and its comment are now the corrected version, so the reversion is visible in the diff rather than a deleted line. Three `test_token_fallback.py::TokenPrint` tests were passing an empty pool to reach the print path; they now pass a candidate, because the print they pin is unchanged.

  **Every fix was reverted individually and the tests failed** before being restored: 5 witness tests, 1 token-gate test, 2 parent-edge tests, 6 graceful-escalation tests, 4 `dry_run` tests. Two `dry_run` tests (backward compatibility and the paired `WITNESS_MISMATCH` raise) correctly still pass with the flag forcibly `False` — that is what pins that they are not new behaviour.

  Contract regenerated (`dry_run` added to `tools.json`) and `errors.json`'s `accepted` list updated for the new argument. Linux suite: **816 passed, 3 skipped, 225 subtests**. The Windows gate was **not** re-run in this stretch — the interpreter was unreachable from this shell — so treat the platform-specific halves (`taskkill`, `Stop-Process`, the macOS routing tests) as unverified on Windows here. `stop` was never exercised live, by design.
- [x] **DONE 2026-10-09 — all six closed in one pass.** `disabled_tools` honoured on both proxies plus `serve()` propagation (non-set reads as empty); 64 MiB inbound line cap and 4 MiB `read_identity` ceiling with a `read_truncated` mark; absolute 600 s request ceiling with relay origin marks (a fixed extension *count* was tried and removed — it broke the pinned progress semantic, the ceiling bounds the threat alone); `list_instances` reuses the server's client; `wait_seconds` clamped to 90 s (`MAX_WAIT`, not 120 - 90 + 30 is what fits inside the 120 s client timeout); AGENTS.md states the relay exemption's true scope with a second relayed tool pinning it.

### Found by all-mcprevs verification 2026-10-08

Four verifiers (one per review source, model `step-5-preview-free`, live-Studio access under read-mostly rules) re-checked every claim in `mcprev1/`, `mcprev2/IMPROVEMENT.md`, `mcprev3/full.txt` and `mcprev3-new/`. Most of the reviews are stale where this week obsoleted them; what follows is only what survives re-derivation. Verdicts, evidence and refutations: the verifier reports are the record — this list is the actionable residue.

**Still open, worth doing:**

- [x] **§0 scratch place — ANALYSED AND REJECTED, see the DONE entry above (TODO:196).** `make_place` still mints one `roblox-studio-*.rbxl` per call, deliberately. The pooled-scratch proposal was designed out with four measurements: the pool starves 296/300 requests under concurrency with no lock available to fix it (`locks.py` has no mutex, `asyncio.Lock` cannot cross hosts), reuse hands two Studios one path and so turns `stop`'s exact resolution into the authorisation-gated console-token last resort, the baseplate copy's contract cannot survive reuse, and the exit criterion's `grep` half is unachievable under the pool's own prefix. Measured volume of the class being eliminated: **1 file**. What actually remains is the missing delete tool, not a missing pool.

- [ ] **Proxy count: N servers hold N proxies, by design — the "leak" needs re-scoping.** Measured 2026-10-09: **6 `StudioMCP.exe` proxies for 1 attached Studio**, but parent-chain inspection shows each proxy's parent is a live `cmd`, whose parent is a live `cmd`, and **6 live `python.exe -m roblox_studio_mcp.extended_server` processes** exist — a 1:1 match with the proxies. None are orphaned; the count measures live harness servers (opencode runs one MCP server per session), not leaked ones. What remains true: one proxy per server process with no sharing, so proxy count scales with sessions rather than Studios. The untested half is whether a proxy survives its *owner's* death — that experiment has not been run. Per-proxy memory **11.9-15.6 MB** by `tasklist`, not "~40 MB each" as an earlier entry under the macOS heading had it - that entry was a duplicate of this one and is merged here, removed 2026-11-11. Exit criterion needs restating: it is not "20 opens → 1 proxy" while every live server holds its own.

- [x] **DONE 2026-10-08 — the authorisation is named, not hidden in a literal.** `extended_server.py:1195` now calls `resolve_pid_for_studio(studio, studio_id, allow_console_write=True)` with a comment saying this is the authorisation point and what it permits: it lets the resolver print one `RBXPID` join token into the console of the Studio named by `studio_id` and read it back out of Studio's logs. Behaviour unchanged: the flag was already `True`. Pinned by `test_stop_revalidation.py::StopDispatchRevalidates::test_the_console_write_authorisation_is_named_at_the_call_site` — a bare positional `True` fails it, which is the point. Residual, unchanged and still open: no `dry_run`/`confirm` on the stop schema (deliberate non-break, recorded at TODO:191).

- [x] **RETRACTED 2026-10-14 — premise wrong, module is live.** `instance.py:1518` does `from . import locks` and calls `locks.live_locks` in the stop-witness path, so `locks.py` is imported by production code (lazily, at the call site — which is why a top-level import grep missed it). `platform.py:6` mentions it in a docstring only. The "cheaper join sitting unused" half was never evaluated and stays open only in that narrowed form: the non-log join (`studio_id → mesh name → <name>.lock → first field`) that would take pressure off `logid`'s log scraping. Decide: wire it into the resolver, or delete it. Note `stop` now depends on the log-resolution chain (`instance.py:1440-1456` revalidates between resolve and kill), so a log-format break sits under a destructive path, not only a convenience one.

- [x] **DONE 2026-10-11 — Upstream tool surface pinned.** `contract/upstream_tools.json` + `upstream_live_dump.json` (30 tools, fresh live capture, zero drift), graded by `compare_snapshot`, asserted in CI, `doctor --upstream` re-checks on demand. The `proxied_upstream` vs `extended` split from this item is exactly what shipped.

- [ ] **`wait_for` per-request queue, and the emitter audit.** Poll bounds landed (`POLL_TIMEOUT=30`, `MAX_HUNG_POLLS=3`, abort naming a Studio restart), so a single hang no longer wedges — but the serve loop is still sequential (`extended_server.py` `await _handle_message(...)`), so a sequence of hangs still aborts, and no host-side parse validation exists. Same blind spot un-audited for the chunked writer, breakpoint `log_expression` and capture encoder: all tested by asserting on text, none executed.

- [x] **DONE 2026-10-10 — real PyPI first release: 0.1.1** (wheel + sdist, independently verified same day: license expression + file, author, URLs, `>=3.9`, landing page renders with the AI disclosure first). 0.1.0 lives only on TestPyPI; its filenames were uploaded to real PyPI before and deleted, and PyPI forbids reuse, hence 0.1.1. Still open: `v0.1.1` tag, CHANGELOG, `doctor`. Unchanged: no tags, no CHANGELOG, no `doctor`. One verified denominator: a fresh-venv `pip install .` succeeds and imports — but `python -m examples.list_tools` **fails from outside `python/`** (`ModuleNotFoundError: No module named 'examples'`; `examples/` has no `__init__.py` and pyproject packages only `src/`). README's install section should either fix the path or state the `python/` cwd requirement.

- [x] **DONE 2026-10-13 — Operator runbook and error-code recovery.** `docs/RUNBOOK.md`: the six-step chain plus all 16 codes with sourced recovery. The "no runbook exists" premise is retired with it.

- [ ] **Upstream bug links + removal conditions.** Both kept workarounds ("never bulk-print", "JSONEncode at source") have reasoning shipped, but no "Studio bug, workaround pending upstream" label, no bug-report link, no removal condition — `rsx-transport` is the closest and names no report.

- [x] **DONE 2026-10-11 — Docs site drift.** `test_the_docs_catalog_covers_the_pinned_surface` reads `docs/catalog.js` and fails on any pinned tool missing from it (it has already fired once, catching two absent tools). Presence is asserted; wording stays the site's business.

**Doc defects our own wording caused (each misled a reviewer, verified):**

- [x] **DONE 2026-10-14 — identity note fixed.** The tool string now states the measured position (does not survive restart: 0_186696 before, 0_186502 after), matching `registry.py:30-33`.

- [x] **DONE 2026-10-14 — Breakpoint descriptions symmetric.** `extended_breakpoints` now carries the same "Needs a play session." precondition as `extended_clear_breakpoints` (contract regenerated: 3,126/3,200). The missing success-with-note remedy stays open, narrowed to that.

- [x] **DONE 2026-10-14 — premise gone.** README carries no `EnumWindows` (verified by grep); whatever edit removed it never closed this item.

- [x] **DONE 2026-10-14 — premise gone.** The "confined to one file" sentence no longer exists in README (verified by grep); whatever edit removed it never closed this item.

- [x] **CLOSED 2026-10-14 — premise gone, nothing to fix.** README carries no
  test-count figure at all (verified by grep: no `762`, no `781`, no `passed`
  anywhere in the file) — whatever edit removed the `762` already landed
  without closing this item, so the stale-claim hunt ends here.

- [x] **DONE 2026-10-14 — pointer gone.** Verified by grep: no `REQUEST-luau-return-shapes` in `extensions.py` or `test_array_escape.py`; both cite `rsx-transport` now. The gate widening (`5631a3e`) already guards the recurrence.

- [x] **DONE 2026-10-14 — docstring fixed.** `test_integration_studio.py` now states there is no CI job for this (single `python-test` job, no Studio) and points at the local `wait_for_studio` run instead.

- [x] **DONE 2026-10-20 — the delete-tool blocker is closed by the user's ruling, not by trimming.** Re-measured 2026-10-20: `contract/tools.json` showed **2,916 of 3,200** (284 spare) before the 17th tool landed, so a ~150-char `delete_instance` fitted the total again — the rewrites `b611d92` (3,126 → 2,705) and `b090bf7` (→ 2,916) had moved it after the 2026-10-14 measurement. The blocker was then closed a different way: the maintainer ruled that no delete tool is wanted and `execute_luau` is the way (TODO:167). The 284 chars were spent on `extended_tree_snapshot` instead, and the total was **3,084 of 3,200** with 17 tools at that point.

### `extended_wait_for`'s probe only works in Edit mode

- [ ] **Audit every emitted-code path for the same blind spot** — still open, and no longer about `datamodel_type`. The chunked writer, the breakpoint `log_expression`, and the capture encoder all emit Luau and are all tested by asserting on *text*, which cannot tell executing code from echoed text. The narrower question is the one worth asking: **does each remain correct in Client/Server, or does any of them assume Edit?** That is a runtime check, not a text assertion.

- [ ] **`AssistantCommand` is a symptom, not the disease.** A script this project did not write, and its use of `loadstring` is independently wrong — but the technique reached it from this repo, documented prominently as the fix for a hang. A confidently-documented wrong technique travels further than an undocumented one.

- [ ] **MEASURED 2026-09-30: an unparseable condition wedges the whole server, not just the call.** `extended_wait_for({condition: "this is not lua(((", timeout_seconds: 4})` never returned; the MCP required a reconnect to recover. A second probe with the capture half removed hung identically, so the capture is exonerated and the condition is the whole cause. Mechanism, from the code just re-read: `build_probe` raw-splices the condition, so a non-parsing condition means the entire command fails parse; the parse happens before any handler runs (`PROBE_CAVEAT`), the `await studio.call(...)` never resolves, and because requests are served sequentially the wedged call blocks every later one — which is why the fix was reconnecting, not waiting. `timeout_seconds: 4` was bypassed entirely: the hang is in the first poll's await, before any deadline logic runs. Do NOT re-probe this live without a mitigation in place; every repro costs a reconnect. Mitigation candidates, unmeasured: a host-side timeout around the poll await (un-wedges the loop even though it cannot cancel Studio-side execution), versus establishing whether Studio-side command execution itself is wedged (in which case even that only converts a dead server into failing polls until Studio restarts).

- [x] **CLOSED 2026-11-11 — a recorded decision, not open work.** `invalidate_process_cache` is the last dead symbol, and it is a judgement call rather than an oversight.** It has no caller in this repo, but it is public API on a module that is also importable as a library, and a consumer who starts a process out of band would want it. Left in place deliberately.

### Corrections to earlier notes in this file

- [ ] **The minimality of the URI is only half measured.** Four keys works. The key count and the value are settled, but whether `placeId` **alone** is enough was never established — a six-variant sweep would answer it, along with whether `universeId` can be dropped. *Re-measured 2026-10-05: the sweep script this named, `python/verify_uri_minimal.py`, is not in the repo and never was committed, so the measurement is unbuilt rather than pending — nothing is waiting on it.* The key is currently kept on the **user's authority**: they have worked with Studio launch arguments at length and confirmed `universeId` is required. That supersedes the earlier note here, which credited a local attempt that left `name: null` — retired as evidence, because a key that can be dropped fails in a way a process count cannot see.

- [ ] **NOT portable, and it is most of their repo.** Everything under `plugin/` is off limits: Roblox's `StudioMCP` is signed, so the hub, the `PluginConnection` star, the 8 ms `CooperativeJobRunner`, the `ChangeHistoryService` recording wrapper, and the `LogService.MessageOut` push journal all require owning the plugin. Their `docs/research-brief.md` reaches the same conclusion from the other side: `PluginConnectionService` has **zero third-party adoption** and its payload cap is undocumented. `bridge/src/sync/*` is a Rojo reimplementation and Rojo exists. `bridge/src/vision/*` is a product, not a technique.

### Launch routes fail at different layers (measured by renaming the exe)

- [ ] **`os.startfile`'s "Application not found" still conflates two causes.** *Protocol not registered* and *registered but pointing at a missing file* need opposite recoveries ("install Studio" vs "repair the handler"), and the second is checkable — resolve the registry command and test the path. Not fixed: it needs a registry read, which is Windows-only and not yet a platform primitive.

### Session operations

- [x] **CLOSED 2026-11-11 — lives in `AGENTS.md` rule 2, which loads before the task is known.** An edit to a `.py` file needs an MCP server restart** - the process holds the module in memory. The config change restarted it; the code fix did not. Same trap as the stale dist, and it cost a round of "still broken" measurements.

- [ ] **MEASURED 2026-10-21: an argument that only applies to one action is accepted for every action, and the result does not say it was ignored.** `extended_manage_instance`'s `dry_run` is documented as *"For action='stop' only"*, and the code reads it only in the `stop` branch (`extended_server.py:1290`) - but the schema lists it as an ordinary optional argument, so it is accepted for `action=launch` too and is then **inert**. A caller that passes `dry_run: true` with `action=launch` gets a real launch: measured, `launched: true`, `pid: 20520`, a second Studio attached to the mesh. The result was not false - it said `launched: true` and never claimed a dry run - so the *tool* told the truth and the *caller* was wrong; but the argument that was meant to make the call safe was silently dropped, and the call reported success. This is the project's own "a silently ignored parameter produces a plausible wrong answer" class, one level in: the parameter is not unknown, it is **inapplicable**, and nothing says so.
  Two ways to close it, and the second is cheaper: (a) refuse `dry_run` on an action it does not apply to, in the same place `_reject_unknown_arguments` refuses an unknown one; or (b) echo it back - `"dry_run": true, "dry_run_applied": false` - so the answer says the flag was inert. (a) is stronger (the caller learns before the side effect) and (b) is one line. The surface cost is a schema or description change, so it is the maintainer's call, not a free edit. **What is not in doubt: the argument must not be silently inert.**

### Housekeeping

- [x] **DONE 2026-10-20 — the throwaway-place lifecycle is exercised live, end to end.** `make_place` writes one `mkstemp` entry (`roblox-studio-*.rbxl`) into the platform temp dir, `action=launch` opens it with `--task EditFile --localPlaceFile`, and `cleanup_throwaway_place` removes it. The whole chain was run on 2026-10-20 to measure the per-instance id (the attached Studio was closed, so an instance of my own was launched for it): `make_place` → `C:\Users\User\AppData\Local\Temp\roblox-studio-0lccqtzr.rbxl`; `action=launch` → pid 20916, `verified: true`, mesh name `roblox-studio-0lccqtzr.rbxl`; `action=stop` with `dry_run: true` first (resolved by the mesh name against the process's own log command line, `would_stop: true`), then the real stop (`stopped: true`); `cleanup_throwaway_place` → **True**, and the file was confirmed gone. The scratch instances the probes left behind were removed in the same session, and `RobloxStudioBeta.exe` was confirmed to have no process left.
  **The standing obligation is unchanged and is now a stated rule, not a note:** a place made by `make_place` is a *file the caller owns*, and nothing deletes it automatically — the caller deletes it with `cleanup_throwaway_place`, which refuses to remove anything it did not make (not a `roblox-studio-*.rbxl` name, not in the platform temp dir, already gone, or still held open by Studio). The helper's guard is unit-tested (`test_throwaway_cleanup.py`); this entry records that the live path around it works.

### Active work plan (2026-10-11)

Ordered by value per effort. Items 1-3 need no live Studio; item 4 needs one
I launch myself (standing rule 1) or explicit user scope for the attached
instance.

- [x] **DONE 2026-10-11 — 1. Upstream tool surface snapshot + assert.** Fresh live
  capture (handshake + `tools/list` only, direct StudioMCP.exe launch — WSL has
  no `cmd.exe`; DataModel untouched): 30 tools, zero drift vs the salvaged
  snapshot. Ported the wt-upstream work onto current main as new files
  (`upstream.py`, `doctor.py`, `build_upstream.py`, both contract JSONs, both
  test files, `fake_proxy.py`) plus the two missing catalog entries
  (`capture_plugin_gui`, `list_plugin_guis` — a true positive from a
  previously-unrun test). Fixed three unfinished-work defects along the way:
  order-mismatched `[0]` indexing in two grading tests (snapshot is sorted,
  dump is wire order — one raised KeyError), tuple-vs-dict steer comparison,
  and the doctor tests launching the fake proxy via `cmd.exe` (now
  `sys.executable`, portable). Full suite: 877 passed.
  **Update 2026-10-20: the "WSL has no `cmd.exe`" premise in this entry was
  wrong** — `cmd.exe` runs from WSL by absolute path, and this project's own
  MCP config launches the extended server as a Windows binary from the Linux
  service, so the capture is *not* Windows-only; it was re-run from this WSL
  shell driving the Windows Python. The snapshot has since been **refreshed to
  28 tools**: the two plugin-GUI entries above were dropped by the 2026-10-15
  Studio update (measured, two captures, grader verdict FAIL), the catalog
  category and runbook row for them are removed, and `skill`'s description
  grew 1,849 chars while `generate_texture` gained a parameter. Full record in
  `docs/EVIDENCE.md`, "Upstream surface drifted 30 → 28".
- [x] **DONE 2026-10-13 — 2. Operator runbook (TODO:256).** `docs/RUNBOOK.md`:
  the six-step chain launch -> attach -> resolve -> capture -> play -> stop, and
  all 16 error codes with the recovery each one calls for, sourced from
  `extended/errors.py` (`_PATTERNS`, `_RECOVERY`) and the raise sites rather
  than invented. Records that `screen_capture` returns null when Studio is not
  visible, that `capture_plugin_gui` is not recommended (screen contents at the
  widget position, deny-listed here), and that macOS log-marker/PID attribution
  is inferred, never observed. Docs-only, no Studio needed. Suite: 883 passed.
- [x] **DONE 2026-10-13 — 3. `os.fdopen` fd-leak guard in capture `_write_atomic`.**
  `fdopen` failing left a bare fd with no file object to close it; the outer
  handler only unlinked the temp path, so the descriptor leaked alongside it.
  Closed in the failure path with a portable test (`fstat` on a closed fd
  raises on POSIX and Windows alike), pinned against the pre-fix code.
- [x] **DONE 2026-10-22 — the route-1 PID tie, measured live and closed by a downgrade.** Built the multi-Studio setup the item asked for: one throwaway place, launched twice, so two Studios shared a place name. The second launch answered with the **first** Studio's `studio_id` — a Studio it had not started — and no `verified` key, because the name route credited the pre-existing row before the new Studio had attached. The mechanism, and the fix, in `docs/EVIDENCE.md`, *Two Studios on one place, and the launch answered with the wrong one*.
  **The TODO's first option does not exist:** a mesh row is `{id, name}` and a Studio's log states `{pid, place_path, session_guid, started}`; the ids are unrelated and no log line records a mesh connection, so there is no read-only mesh-PID mapping. The tie is therefore at the *process* level, and `verified` now means what it can mean: every other live Studio claiming the same place name is already accounted for by a row attached before the launch, so it cannot have produced the new row. A claimant that started *during* the launch owns no such row, so that credit is provisional and says why (`provisional_because`). A row attached before the launch is never credited to it at all — that was the misattribution.
  Verified live after the fix: a second launch on a place another Studio already had open reported the **new** Studio's id (`c6c75942…`, pid 3132) rather than the pre-existing one (`8f20584e…`, pid 5896), `verified: true`, with both mesh rows present and distinct. The limit that remains — a mesh row with no live process behind it — is stated in the record rather than implied; the mesh is local, so every row has one.
- [x] **DONE 2026-10-13 — Research landed.** All three reports recorded in `docs/EVIDENCE.md` as sourced-but-unverified (`334a384`); the macOS log-marker claim stays explicitly open per the renium correction.

## Withdrawn — do not re-derive these

- > **Superseded 2026-10-01 on the "never run" part, not the rest.** There is still *(`macOS: researched and implemented, still never executed`)*
- ## The lock file, and a claim retracted *(`The lock file, and a claim retracted`)*
- - [x] **RETRACTED: the lock join does not separate concurrent URI launches.** `locks.py` claimed exactly that. Live, with two URI launches of one place: both reported the mesh name **`Place1`**, **neither held a lock**, and the only locks present were stale. It resolved **0 of 3** named rows. It wor *(`The lock file, and a claim retracted`)*
- retracted `os.path.basename` claim, and the retracted `locks.py` URI claim. *(`Housekeeping`)*
- ### RETRACTED: "the real universe id fails, so never fetch it" *(`The universe id is a function of the place id`)*
- **The claim is withdrawn; the measurement is not.** It is still the only recorded *(`The universe id is a function of the place id`)*


  > **Resolved 2026-10-03** - **fixed here** - all four: `save_path` failure mode (with the `CAPTURE_OK_RECOVERY` message and the arithmetic showing the base64 route is ~50x over the return ceiling), the reported `studio_id`, PrintWindow measured-not-built, and chunk size not a caller knob.
## Incomplete, salvaged but NOT merged: the upstream-surface feature (2026-10-09)

Lives uncommitted in the `wt-upstream` worktree (branch `fix/upstream-release`,
based on `9e3f7a0`). ~1,600 lines across `python/src/roblox_studio_mcp/doctor.py`,
`python/src/roblox_studio_mcp/upstream.py`, `contract/build_upstream.py`,
`python/tests/test_doctor.py`, `python/tests/test_upstream_surface.py`,
`python/tests/fake_proxy.py`. Written before the rate-limit die-off and never
completed or verified.

**What does work, measured.** `upstream.build_snapshot` normalised a **live**
`tools/list` captured here (handshake + one `tools/list`, no tool call, so the
DataModel is never reached) into a 30-tool snapshot with `tool_count: 30` and
`trust: proxied_upstream`. Both contract files were written from that capture and
committed to the worktree.

**What blocks it, in order:**

1. **4 of 20 surface tests fail against the real snapshot.**
   `test_a_flipped_read_only_hint_warns` and `test_a_changed_property_type_fails`
   look for the graded field at a shape the real snapshot does not have, and
   `test_every_steer_names_a_pinned_upstream_tool` /
   `test_the_docs_catalog_covers_the_pinned_surface` need the snapshot to agree
   with `docs/catalog.js` and the steers, which were never regenerated. The
   grader was written against an assumed capture, not a real one.
2. **`build_upstream.py --live` cannot run on Linux.** `roblox.platform_defaults`
   returns the Windows `cmd.exe /c ...mcp.bat` pair on every non-darwin platform,
   and `cmd.exe` is not on PATH here - so the capture fails with
   `MCPConnectionError: connection closed unexpectedly`. The proxy *is* reachable
   directly (`StudioMCP.exe` under `Versions/version-*/`), and driving
   `MCPClient(PROXY, [], shell=False)` works. The gap is the launch default, not
   the proxy.

3. **The doctor's tests fail on Linux** for the same reason: they default to
   `cmd.exe` to launch the fake proxy.

So the design is sound and the normaliser is real; the unverified half is the
grader and both launch paths. Do not re-derive this - start from the worktree.
