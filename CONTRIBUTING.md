# Contributing

A Python client for the Studio MCP protocol in `python/`, plus the evidence
that justifies its design.
`README.md` covers what the project is and how to drive it. This file covers
working *on* it.

## The one-paragraph version

Every path goes through a platform layer. Every design decision is supposed to
be traceable to a measurement. The tool surface is pinned by a generated
contract. Most of what looks like incidental complexity
here is load-bearing for one of those three facts, so read `TODO.md` before
"simplifying" anything.

## Setup

Commands must be run from `python/` — there is a single toolchain with a
single working directory.

```powershell
# Python (from python/)
pip install -e .[dev]
```

It is dependency-free at runtime: stdlib-only on 3.9+. The dev extras exist
only for tests.

## Run the gates

A gate that has not been run is not a gate. The suite runs without Roblox
Studio — the tests use fakes throughout.

| Gate | Command | From |
| --- | --- | --- |
| Python behaviour, types, contract | see the gates table in `AGENTS.md` | repo root |

That table is canonical: this file carried the commands with a wrong path
(`tests` does not exist at the root), which is what a second copy guarantees.

**`python -m unittest discover -s tests` is not the gate.** Several tests are
`pytest-asyncio`, and `unittest discover` does not drive them — it can report
green while skipping the async coverage. Use `pytest`.

### The contract is enforced, not aspirational

`contract/tools.json` is generated from the Python server by
`contract/build_contract.py` and asserted by the suite. A tool, a parameter
or a required argument cannot change unnoticed. After a deliberate
surface change, regenerate it - the diff *is* the contract report:

```
python contract/build_contract.py
```

This also charges a **description budget**: a per-tool cap and a total cap, both
in the generated contract. The total list is paid on every call of every
session, so new surface is funded by trimming descriptions rather than raising
the cap. Read the live figures from `contract/tools.json` rather than from prose —
prose figures here have drifted before, and `test_contract.py` derives its own cap
from the contract so the gate cannot.

## Evidence discipline

`TODO.md` is the project's institutional memory: what was measured, what is
inferred, what was retracted, what is open. Its central claim is that design
decisions are traceable to evidence rather than plausibility.

- **Tag provenance.** `MEASURED` / `DOCUMENTED` means it was executed or read
  here and the output is quoted. `INFERRED` is reasoning from a source that was
  not read. `UNVERIFIED` is a known unknown.
- **A grep that returns nothing is evidence about the grep, not the system.**
  This has bitten this file repeatedly, and twice produced a confident mechanism
  asserted from a nearby observation.
- **Record retractions rather than deleting them.** The file's own warning is
  that several plausible-sounding entries are already retracted. One such note
  (`TODO.md`, wrong-Studio capture) sat *beside* its own correction in a single
  commit and was left telling a contributor to revert a correct fix.
- **Do not let a rule live in two files without a check.** `AGENTS.md` and
  `TODO.md` both carry the Studio-instance constraint; a rule corrected in one
  and not the other is a rule that lies in the other.

## Tests that need judgement, not just coverage

Several gates exist specifically to catch **silent** wrong answers, which is the
failure class this project keeps paying for:

- **Unknown parameters are refused before dispatch**. A silently
  ignored argument produces a plausible wrong answer *and reports success* —
  three separate incidents here did exactly that. Relayed Studio tools are
  deliberately exempt, because this project cannot add parameters to them.
- **`test_closed_sets.py`** checks exhaustiveness over the closed sets: every
  error code is producible, every advertised `action` is handled rather than
  merely accepted. This is what found an error code that was unreachable, which
  no type checker would have caught.

## Platform support

**Windows is the tested platform. macOS is supported but unproven. Linux is not
supported** — there is no POSIX branch, and that is a missing layer rather than
a bug. All platform differences are confined to
`python/src/roblox_studio_mcp/extended/platform.py`.

The macOS branch has never been run against a real macOS Studio. Treat a macOS
bug report as a genuine unknown, and check `TODO.md` before concluding anything
about macOS is broken.

## Versioning

`major.minor.fixes`, in the maintainer's words: **major is a "proud update",
minor can change things, fixes are fixes.** A minor may move surface and
behaviour - the regenerated contract diff is the record of what moved - while
a fix changes no surface at all. The version lives in two files,
`python/pyproject.toml` and `python/src/roblox_studio_mcp/_version.py`, and
`test_packaging.py` pins them together, so bump both or the gate fails.
Current: `0.3.0`.

**Release is a tag.** Push `v<version>` matching `pyproject.toml`;
`.github/workflows/release.yml` builds and publishes through PyPI Trusted
Publishing (OIDC, no tokens, no `.env`), behind the `release` environment's
approval. The job's first step refuses a tag that does not equal the version, so
a mismatch fails before anything is built. There is no cross-workflow gate - a
tag on a red tree still publishes - so tag only a green tree.

## Commit messages

**Subject: what changed, imperative, ~60 characters.** The measure is whether you
would scan it in a `git log --oneline`.

**Body: why, and only what the diff cannot show. ~700 characters — but go longer
when the detail genuinely is nowhere else.** That is a target, not a quota: a
finding recorded only in the commit body must stay there, and padding it down to
hit a number would delete the only copy. What is not acceptable is restating what
the repo already holds.

The line that decides:

> **If the reasoning survives only in the commit, it stays.**
> **If the repo already records it, point at it and stop.**

Both occur here. The pyright-in-CI finding is in `AGENTS.md` and
`docs/EVIDENCE.md`. The fourteen-drifted-`studio_id`-descriptions finding was in
**no** file — `git grep` finds "14 times" nowhere in the tree — so trimming that
body would have deleted the only record of why the constant exists.

Load-bearing detail takes **conclusion plus pointer**, not the whole
investigation: one sentence of cause, one of evidence, then where it is written
down. Findings go to `docs/EVIDENCE.md`, open work to `TODO.md`. A commit that
leaves a finding nowhere in the tree has moved the record where nobody greps.

The two habits that produced the long bodies, both subtraction failures:
restating a measurement that takes one sentence, and carrying an investigation
that belongs in `EVIDENCE.md`.

## Drive it from Python, not from a configured client

When the thing you are changing is this server, exercise it directly instead of
through whichever MCP client the machine happens to have configured. A client
configuration can hide tools, point at a different build, or sit behind a proxy,
so the surface you observe is that machine's rather than the code's - and a
result that depends on configuration is not a measurement of a change.

Both direct shapes need no client at all: import the package
(`PYTHONPATH=python/src python3 -c "from roblox_studio_mcp.extended_server import
_EXTENDED_TOOLS"`) for the catalog and handlers, or run the real transport with
`PYTHONPATH=python/src python3 -m roblox_studio_mcp.extended_server`, which speaks
JSON-RPC over stdin/stdout. The suite already works this way; a live check should
too, so that two people running the same commit see the same surface.
## Working with a live Studio

Any Studio instance you did not launch yourself is off limits unless a user puts
it in scope explicitly. This is a standing constraint, not a style preference —
the full rule and its reasoning are at the top of `TODO.md` and in `AGENTS.md`
rule 1. It governs reads as well as writes.

**A `.py` edit does not reach a running server.** The process holds the module in
memory: a config change restarts it, a code fix does not. Until you restart, the
next live call measures the old code, which looks exactly like "the fix did
nothing" — a plausible wrong answer, not an error. Restart after editing and
before measuring anything live, in whatever way your setup starts the server: a
terminal running `python -m roblox_studio_mcp.extended_server` is stopped and
started again, and a client-managed process is restarted the way that client
restarts its servers. Two things follow from a restart:

- the `studio_id` is re-minted, so re-resolve it instead of reusing the one you
  had;
- the tool namespace is rebuilt, so re-read the catalog rather than assuming a
  tool disappeared.

The same trap exists one level down: a stale `dist/` or an editable install that
points at a moved `src/` runs old code with no error at all.