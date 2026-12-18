# roblox-studio-mcp

> **This project is AI-written.**
> The code, the tests, the documentation and the commit history were produced by
> AI coding agents working with a human maintainer and tested by other agents. No line here was typed by hand
> by a person.

---

A **dependency-free** Python client for
[MCP (Model Context Protocol)](https://modelcontextprotocol.io) servers, with
built-in convenience for the **Roblox Studio MCP**
(stdlib only, Python 3.9+).
Full guide: `python/README.md`.

It speaks the protocol to the Studio MCP proxy, exposes the tool catalog,
and ships the extended helpers.

Working *on* this rather than using it? Start at
[CONTRIBUTING.md](CONTRIBUTING.md) — setup, the gates, and the conventions
worth knowing before you touch the tree.

**Calling it from your own code?** See
[Using it from your own code](#using-it-from-your-own-code) — runnable
examples, and the two mistakes that catch everyone.

The tool surface is pinned by a generated contract (`contract/tools.json`,
asserted by the test suite) that fails the build if a tool, parameter, or
required argument drifts, so the surface cannot change unnoticed. The suite
covers the same ground without needing Studio.

## How it works

Roblox Studio exposes its MCP server through a local proxy process: on
Windows it is launched as
`cmd.exe /c "cd /d %LOCALAPPDATA%\Roblox && .\mcp.bat"`, on macOS it is the
`StudioMCP` binary inside the Studio app bundle (run directly, no shell).
Either way it speaks newline-delimited JSON-RPC 2.0 over stdio: one JSON
object per line, with an `initialize` handshake followed by `tools/list` and
`tools/call`.

The client follows this shape around that protocol:

- `MCPClient` — a generic stdio MCP client (works with any MCP server):
  connect + handshake, list tools, call tools.
- `RobloxStudio` — a convenience wrapper that resolves `studio_id` via
  `list_roblox_studios` and injects it into every tool call whose schema
  declares it. An implicit id is accepted **only when exactly one Studio is
  connected**; with more than one, the call raises and names the candidates
  rather than guessing, because list order is the proxy mesh's and carries no
  intent. Pass `studio_id=` to pin one.
- Singleton connection — `connect()` returns a process-wide shared
  connection by default; close it explicitly (`close_singleton()`).
- Readiness retry — a fresh proxy answers `list_roblox_studios` with
  "Unable to reach Roblox Studio" for a beat after its handshake; the
  client rides through exactly that transient symptom (up to ~10 s) and lets
  every other error throw immediately.
- Extended helpers — full-file writes (`write_script`), batch
  search, search-and-read, insert-from-file, lossless viewport capture,
  non-halting breakpoints, console watch, host-side waiting, play-test
  summaries, execute-from-file, Studio identity, and instance control. Also
  served as `extended_*` tools by the extended stdio proxy. See
  [The extended tools](#the-extended-tools) below.
- Stable Studio identity — `studio_id` is minted by the proxy and changes on
  every Studio restart, so it is a transport token rather than an identity.
  `game.UniqueId` is unreadable from this context (it needs the `RobloxScript`
  capability), but `game:GetDebugId()` is not, so instances are paired with
  that and kept in a registry in this machine's state directory — host-side
  only, never written into the DataModel, so it cannot reach the place file, a
  published place, or a team create. Read in Edit mode: a play session reports a
  different value for the same Studio.
- Wire format (`studio_id`, `datamodel_type`,
  `target_path`, …); local naming is Python `snake_case`.
- File root — read/write paths are confined to a root that defaults to the
  server's working directory at call time. Launched from a broad directory
  (a home folder, a drive root), the model can read anything under it, so set
  `ROBLOX_STUDIO_MCP_FILE_ROOT` to the narrowest directory the work needs.

## Layout

```text
python/                 Python client
  src/roblox_studio_mcp/  MCPClient, RobloxStudio, servers, extended/
    skills/              rsx-* transport skills, served by extended_skill
  tests/                  unittest suites (no Studio needed)
  examples/               runnable Python examples (python -m examples.<name>)
docs/                   docs site, opens from disk (docs/index.html)
  EVIDENCE.md             closed research, moved out of TODO.md — look a "why" up here
contract/               generated tool contract (tools.json) the suite asserts
CONTRIBUTING.md         how to work on this: setup, gates, conventions, evidence rules
AGENTS.md               standing rules and gates
TODO.md                 open work and withdrawn claims — and nothing else
README.md               this overview
LICENSE                 MIT
```

### Inside `python/src/roblox_studio_mcp/`

```text
client.py           generic MCP JSON-RPC client
roblox.py           RobloxStudio convenience wrapper
server.py           stdio MCP server (base, passes through to Studio MCP)
extended_server.py  stdio MCP server with the 16 extended tools
types.py
errors.py           error codes
extended/
  writer.py         write_script + chunked _chunked_write
  updater.py        update_script + UpdateResult
  extensions.py     search_and_read, insert_asset, watch_output,
                    run_tests, execute_luau_from_file, WatchResult
  errors.py         ToolError, classify, the 15 codes
  waiting.py        extended_wait_for: host-side polling + probe wrapper
  platform.py       every platform difference (PowerShell, paths, ps)
  instance.py       launch / list / stop Studio
  logid.py          studio_id -> PID, from the Studio's own log
  locks.py          .lock file PID join
  capture.py        lossless RGBA -> PNG
  breakpoints.py    non-halting logpoints
  grep.py
  registry.py       host-side identity state (never in the place)
  skills.py         loads the rsx-* transport skills
skills/             those skills, packaged into the wheel as data
```

## Install

**On PyPI as [`roblox-studio-mcp`](https://pypi.org/project/roblox-studio-mcp/) `0.3.0`.** Install it directly:

```powershell
pip install roblox-studio-mcp
```

That makes the package importable everywhere, so the server command below works
from any directory. To hack on it, install from a clone instead:

```powershell
git clone https://github.com/bdidk235/RobloxStudioMCP.git
cd RobloxStudioMCP/python
pip install -e .
```

Contributors want `.[dev]` instead (pytest, pyright); see
[Development](#development).

### Connect your coding agent

Any agent that speaks MCP over stdio can drive Studio through this. The command
is the same everywhere — the **extended** server, with the 16 extra tools:

```powershell
python -m roblox_studio_mcp.extended_server
```

(Use `roblox_studio_mcp.server` instead for the plain passthrough with no
extended tools.) Studio itself must be open with a place loaded and its MCP
server enabled; see [Prerequisites](#prerequisites).

| Agent | How |
|---|---|
| **Claude Code** | `claude mcp add roblox-studio -- python -m roblox_studio_mcp.extended_server`, or a `.mcp.json` with that command under `mcpServers` |
| **Codex** | in `~/.codex/config.toml`: `[mcp_servers.roblox-studio]` with `command = "python"` and `args = ["-m", "roblox_studio_mcp.extended_server"]` |
| **OpenCode** | in `opencode.json`: `"mcp": {"roblox-studio": {"type": "local", "command": ["python", "-m", "roblox_studio_mcp.extended_server"], "enabled": true}}` |
| **Anything else** | any MCP client with stdio support, pointed at the same command |

These follow each agent's documented stdio-server format; they have not been
run end-to-end here, so if one rejects the config, its own `mcp` docs win over
this table.

### Or ask your agent to do it for you

Paste this at your agent:

> Install the `roblox-studio-mcp` package with `pip install roblox-studio-mcp`,
> add `python -m roblox_studio_mcp.extended_server` as an MCP server.
> 
> Confirm it is reachable by listing tools.

Once connected, point it at the skills: `extended_skill` with no arguments
returns the index (`rsx-transport` first — the truncation and bulk-write traps
bite every new caller once).

## Using it from your own code

Everything the MCP exposes is callable directly from Python — no
MCP client, no subprocess, no JSON on a pipe. **Start from a runnable example
rather than a snippet** — they are the same code with the error handling already
in place.

All of them need Roblox Studio open with a place loaded and its MCP server
enabled; see [Prerequisites](#prerequisites).

### Run an example

```powershell
cd python
python -m examples.list_tools          # every tool the server exposes
```

| example | shows |
|---|---|
| `list_tools` | listing every tool and its required arguments |
| `run_luau` | running a Luau snippet in Studio and printing the result |
| `write_script` | writing a script, through a wrapper over `multi_edit` |
| `singleton_usage` | one shared connection to one Studio, tools disabled |
| `wait_for_studio` | waiting for a Studio to appear over MCP, then exiting |
| `walk_jump` | starting play mode, driving the character, then leaving |

Two take arguments:

```powershell
python -m examples.write_script game.ServerScriptService.MyScript --create
python -m examples.wait_for_studio 600
```

`list_tools` and `singleton_usage` are the safe first two — the other four drive
or read the open place. The language guide lists the same scripts with their
arguments: [`python/README.md`](python/README.md#examples).

### Or write your own

```python
import asyncio
from roblox_studio_mcp import RobloxStudio

async def main():
    async with await RobloxStudio.connect(singleton=False) as studio:
        result = await studio.execute_luau("return 1 + 1")
        print(result.text())

asyncio.run(main())
```

Two things worth knowing before you build on it:

- **`connect()` needs `await`.** It is `async with await RobloxStudio.connect()`,
  not `async with RobloxStudio.connect()` — the connect is itself a round trip.
  This is the most common mistake, and the error names it.
- **Close what you open — or let shutdown do it.** `singleton=False` (as above)
  closes the proxy on `async with` exit. The default shared connection does
  *not* close on exit by design, but interpreter shutdown now reaps its proxy
  child, so a plain `async with await RobloxStudio.connect()` script also ends
  clean: no orphan process, no `RuntimeError: Event loop is closed` on Windows.
  Either form works; the shared one exists so long-lived hosts don't pay a
  fresh proxy per call.
- **One Studio means no `studio_id`.** With a single Studio attached the id is
  resolved on every call. With two or more, `connect(studio_id=...)` is required
  and omitting it raises `AMBIGUOUS_STUDIO` rather than picking one — a silently
  chosen Studio is how a probe ends up reading the wrong place.

The extended helpers are importable from `roblox_studio_mcp.extended`:

```python
from roblox_studio_mcp.extended import write_script

status = await write_script(
    studio, "game.ServerScriptService.MyScript", "print('hello')",
    create_if_missing=True,
)
# status is "created", "wrote", or "unchanged"
```

Each extended tool maps to one function there, and the tool descriptions name
which.

## Prerequisites

Roblox Studio open with a place loaded, and its MCP server enabled
(Assistant → Manage MCP Servers → *Enable Studio as MCP server*).

**Windows is the tested platform; macOS is supported but unproven; Linux is not
supported.** This matters more than a version range, so it is worth being
specific about why.

- **Windows** — everything here was measured against it.
- **macOS** — the paths, process enumeration and log discovery are written from
  Roblox's own documentation and exercised against macOS-shaped fixtures, but
  **the macOS branch has never been run against a real macOS Studio**. See
  `TODO.md` for which parts are measured and which are inferred, and treat a
  macOS bug report as a genuine unknown rather than a regression.
- **Linux** — **not supported, and not a missing feature.** There is no POSIX
  branch: the transport launches the proxy as
  `cmd.exe /c … %LOCALAPPDATA%\Roblox\mcp.bat` on Windows and as the
  `StudioMCP` binary inside the app bundle on macOS, and process enumeration
  and log discovery are built on `Get-CimInstance`, `lsof` and
  `os.startfile`. A Linux port means writing that layer, not fixing a bug.

Platform differences live in three places: launch defaults
(`roblox.py:platform_defaults`), the `is_windows()` branches and process
queries (`extended/platform.py`), and the registry paths
(`extended/registry.py`).

## The extended tools (for agents)

This section and the traps below are for driving the tools; everything above is
for deciding how to install the client. If you are an agent, start at
`extended_skill` rather than here.

There is no tool count quoted in this file — it is a generated contract, and a
number in prose drifts. The live list is whatever `tools/list` returns; the
enforced copy is `contract/tools.json`. Grouped by what you are trying to do,
with the one to reach for first.

### Find things

| Tool | Use it for |
| --- | --- |
| `extended_skill` | **Start here.** Fetches a transport skill (`rsx-*`), or lists them. |
| `extended_script_grep` | Search script *contents* with surrounding context, in file order. Substring by default, regex with `regex:true`. |
| `extended_script_search_and_read` | Find scripts by name under a path and batch-read their sources. |

### Change things

| Tool | Use it for |
| --- | --- |
| `extended_write_script` | Replace a whole script body. Atomic; reports `wrote` / `unchanged` / `created`. |
| `extended_update_script` | Batch exact replacements. One bad edit skips with a warning instead of sinking the rest. |
| `extended_insert_asset_from_file` | Put a local script, model, or image into the game tree. |

### Look at it

| Tool | Use it for |
| --- | --- |
| `extended_capture` | Lossless PNG of the viewport. Use when the pixels *are* the measurement. |
| `extended_watch_output` | Console lines since your last poll, filtered and capped. Use instead of `get_console_output` in a loop. |
| `extended_studio_identity` | This Studio's `game:GetDebugId()`. Session-scoped — see the traps below. |
| `extended_list_studios` | Every attached Studio with its id and debug id paired. |
| `extended_tree_snapshot` | The instance tree under a path, bounded: nodes, class names, child counts, a per-instance `debugId`, and flags for what was cut. A snapshot, not a diff. |

### Run and wait

| Tool | Use it for |
| --- | --- |
| `extended_execute_luau_from_file` | Run Luau read from a `.luau` file on disk, for anything too long to inline. |
| `extended_wait_for` | Poll a condition host-side until true. The only way to wait — you cannot sleep between calls. |
| `extended_run_tests` | Play test, then a `{passed, console_lines, errors}` summary. Green-check only. |
| `extended_playtest_report` | Same run as a verdict report: verdict + reason, per-attempt outcomes, config, console/protocol signals, failures, and explicit limitations. Console/protocol evidence only, not gameplay correctness. Wraps the tool above. |
| `extended_breakpoints` | Non-halting logpoint on a running server script; each hit prints one console line. |
| `extended_clear_breakpoints` | Remove every breakpoint. Needs a play session. |

### Control Studios

| Tool | Use it for |
| --- | --- |
| `extended_manage_instance` | `list`, `places` (cached places), `make_place` (downloads/caches a place; default 95206881), `launch` (local `place_path`; `headless=true` takes `place_path`, `place_id`, or neither), `launch_uri` (`place_id` via protocol handler), `stop`. `stop` terminates a process and is irreversible. |

**Headless Studio (Early Access, 2026-12-17).** Requires Studio from the
`ZHeadlessDaemon` channel, build `0.752.400.7521754` or later, and a signed-in
Studio user. `launch` with `headless=true` runs
`-localPlaceFile <path> --headless`, `-placeId <id> --headless`, or
`--headless` alone (exactly those arguments). A no-place launch appears in
`list_roblox_studios`/`extended_list_studios` with `headless: true`, `mode:
Unavailable` and `state: Place is not open`; open a place with the relayed
`list_place`/`open_place` tools, noting `open_place` returns a new
`studio_id`. One place per process; each process can run in parallel. No undo
(`ChangeHistoryService` disabled), no `StudioTestService` or
`HttpService:GetSecret`, screen fixed at 1920x1080, recordings stop at 30s,
and only changes to the `DataModel` (not attributes alone) are saved. Finish
with `save_place` then `close_place`; headless Studio exits by itself and
should not be stopped or killed.

**Full detail for every tool** — inputs, outputs, and exact failure modes:
`docs/index.html` has a catalog, `contract/tools.json` is the generated contract,
and `extended_skill` serves the seven `rsx-*` skills covering this transport's
traps. Roblox ships its own `rbx-*` skills through the relayed
`get_roblox_skill` / `list_roblox_skills` tools for **engine** questions (it was
a single `skill` tool until the 2026-11-23 catalog); `src/roblox_studio_mcp/skills/README.md`
has the routing table for which wire a question is actually on.

## Traps

These produce plausible wrong answers rather than errors, which is the failure
mode this project exists to prevent. The rest live in the `rsx-*` skills.

- **Never print bulk data.** A multi-megabyte `print` permanently wedges that
  Studio's console output until it is restarted. Report measurements through
  instance attributes instead.
- **`screen_capture` requires a `studio_id`** — the schema refuses the call
  without one. It is JPEG, so it smears 1px edges; `extended_capture` is
  lossless PNG, names the `studio_id` it captured, and can save to a file
  instead of returning megabytes.
- **`return` loses array-ness.** A Luau array comes back as an object with
  `"1"`, `"2"` keys, and `Vector2` as the single string `"3, 4"`. To return
  data, serialise at the source (`HttpService:JSONEncode`) — that survives
  intact. See `rsx-transport`.
- **`studio_id` is not an identity.** The proxy mints it and it changes on every
  restart; `GetDebugId` also changes on restart. Re-resolve each session, never
  write one into a file, and pass it explicitly whenever more than one Studio is
  attached.

## Examples

Run from `python/` — `python -m examples.<name>` needs that directory on
`sys.path`, and from the repository root it fails with
`No module named 'examples'`.

| What it shows | Python |
| --- | --- |
| List every tool | `python -m examples.list_tools` |
| Run Luau, print result | `python -m examples.run_luau` |
| Shared connection + disabled tools | `python -m examples.singleton_usage` |
| Play, walk, jump, leave | `python -m examples.walk_jump` |
| Full-file write helper | `python -m examples.write_script <target> [--create]` |
| Wait for Studio over MCP | `python -m examples.wait_for_studio [timeout_seconds]` |

(Python commands run from `python/`.)

## Place ids and universe ids

A **place** is one file. A **universe** is the published game that owns a set of
places. Almost every Roblox web API is keyed on the **universe**, not the place —
badges, game passes, Marketplace, `/v1/games` — so if you are doing anything with
a published game's services, the universe id is the id you need, and it is not
something you can read off the `.rbxl` file.

The useful property is the direction of the mapping:

```
place id  ──►  universe id      one place belongs to exactly one universe
universe id ──►  place id      one universe owns MANY places - not invertible
```

So **derive the universe from the place, never the reverse.** The client does
this, and never asks you for a universe id you would have to look up anyway:

```python
from roblox_studio_mcp.extended.instance import resolve_universe_id

universe = await resolve_universe_id(95206881)   # -> 28220420
```

The endpoint is `GET https://apis.roblox.com/universes/v1/places/{place_id}/universe`
and needs no authentication. It retries **3 times** by default, with a doubling
delay: it sits on a launch path, where one fast call turns a network blip into
"could not open the place" and sends you looking at the URI instead of at the
network.

`build_launch_uri(place_id)` uses the same lookup, so a URI launch carries the
right universe without you passing one. Pass `universe_id` explicitly only when
you want a *different* one — and **`0` is a real value, not a stand-in**: it
means "this place, no universe context", which is what a template is and what
Studio's own *File > New* emits.

Both values are measured to open the place (8 of 8 launches on the real id, 6 of
6 on `0`; see `TODO.md` for a claim about this that was withdrawn after being
re-tested).

## Naming map

| Concept | Python |
| --- | --- |
| Connect | `RobloxStudio.connect(studio_id=…)` |
| List tools | `studio.list_tools()` |
| Call a tool | `studio.call(name, args)` |
| Run Luau | `studio.execute_luau(code)` |
| Shared connection | `get_singleton()` / `close_singleton()` |
| Full-file write | `write_script(…, create_if_missing=…)` |
| Batch edits | `update_script(…, skip_missing=…)` |

## Stdio servers

The client ships a transparent proxy (same tools as StudioMCP) and an
extended proxy (adds the `extended_*` tools):

```powershell
# Python (run from python/)
python -m roblox_studio_mcp.server
python -m roblox_studio_mcp.extended_server
```

## Development

```powershell
# Python (run from python/)
pip install -e .[dev]
python -m pytest tests
```

`python -m unittest discover -s tests` also runs, but `pytest` is the gate:
several tests are `pytest-asyncio` and `unittest discover` does not drive them,
so it can report green while skipping the async coverage.

### The gates, and what each one catches

The gates table lives in `AGENTS.md` alone - this file carried its own copy
with a wrong path and a wrong backend, which is the drift a second copy
guarantees. **The contract gate is the one that is easy to miss**, because
nothing fails until a tool is added or renamed. `contract/tools.json` is
generated from the Python server by `contract/build_contract.py` and asserted
by the suite, so a tool, a parameter or a required argument cannot change
unnoticed. Regenerate it after a deliberate surface change —
`python contract/build_contract.py` — and the diff *is* the contract
report.

Two of these gates catch **silent** wrong answers, which is the failure class
this project keeps paying for. Unknown parameters are refused before dispatch,
because a silently-ignored argument produces a plausible wrong
answer *and reports success* — three separate incidents here did exactly that.
And `tests/test_closed_sets.py` checks exhaustiveness: every error code is
producible and every advertised `action` is handled rather than merely accepted.

## Docs site

`docs/index.html` opens straight from disk (no server or build step) and
explains the architecture, the full tool catalog with inputs and outputs,
and measured performance numbers.

## Continuous integration

`.github/workflows/ci.yml` runs the Python unit tests on Windows and
Linux — no Studio needed anywhere (fakes throughout):

| Job | What it runs |
| --- | --- |
| `python-test` | `pytest` in `python/` |

Linux is not a supported *runtime* (see Prerequisites), but the suite is
platform-neutral and runs there on purpose: the defect that reddened this
workflow twice was a test asserting a Linux host, which only a non-Linux runner
catches.

macOS is out of the matrix for a measured reason. On 2026-12-02, three
consecutive runs on `macos-latest` (arm64) failed with no test failing — the
jobs never received a runner and were cancelled after queueing for fifteen
minutes. A gate that goes red when nothing is wrong is worse than no gate. The
macOS code itself is still covered by fixture tests that run on every platform,
and `studio-bundle-probe.yml` remains the manual probe for the bundle facts
that need a Mac.

`.github/workflows/studio-bundle-probe.yml` is separate and manual
(`workflow_dispatch` only). It is read-only, takes no secret, and finishes in
about twenty seconds: it checks the macOS Studio bundle for the properties that
would decide whether macOS CI is even possible. It is retained because the
conclusions it supports are recorded as *inferred*, and this keeps them
reproducible rather than remembered.

The live-Studio integration suite (`test_integration_studio`)
runs locally with `ROBLOX_STUDIO_MCP_INTEGRATION=1`
once Studio is open with a place loaded and the MCP server enabled
(Assistant → Manage MCP Servers):

```powershell
# Python (run from python/)
python -m examples.wait_for_studio 600
$env:ROBLOX_STUDIO_MCP_INTEGRATION = "1"
python -m pytest tests/test_integration_studio.py
```

## License

MIT — see [LICENSE](LICENSE).

## Security audit

An external security audit of this repository was commissioned, and its findings
have been worked through. **A1 to A11 are fixed, merged and gate-verified**; the
verdicts, measurements and the review's counter-evidence are recorded in
`docs/EVIDENCE.md` (*External security audit*), and each fix carries the
negative controls that prove the gate fails without it:

| | finding | where |
|---|---|---|
| A1 | `extended_capture`'s `save_path` unconfined, marked read-only | `9e3f7a0` |
| A2 | `allow_outside` made confinement a disclosure primitive | `80749d8` |
| A3 | game-tree paths spliced raw into Luau | `82acaaf` |
| A4 | `stop`: no dry-run, force-only kill, token pool widening | `d859078` |
| A5 | kill target from user-writable logs alone | `d859078` |
| A6–A11 | disabled_tools, unbounded reads, unbounded deadline, second proxy per call, `wait_seconds`, relay exemption scope | `6eac1f8` |

A12 (supply chain clean) and A13 (no network surface of its own) found nothing to
do. **The honest limit is that a human has not reviewed the audit or these
responses.** Everything above was done by AI coding agents with the gates as the
only referee, so the claims are verifiable and the verification is reproducible,
but "a person read the report" is not a claim this repository makes.

Still open from the same review: the `wt-upstream` worktree holds ~1,600 lines of
unfinished feature work whose blockers are written out in `TODO.md`.
