"""The pinned upstream tool surface: snapshot, refresh and drift grading.

Why this module exists
----------------------
`contract/tools.json` pins the ``extended_*`` tools this package owns. The
**upstream** tools - the ones the Roblox Studio MCP proxy relays - were pinned
nowhere: a live ``tools/list`` returns them, `docs/catalog.js` hand-carries
them for the docs site, and nothing asserts either against anything. A Studio
update that renames or drops one surfaces as a runtime failure in a user's
session, never as CI red.

So the upstream surface now lives in `contract/upstream_tools.json`, and this
module holds the *one* implementation of the two things both the snapshot and
every consumer need: normalising a ``tools/list`` payload into the snapshot
shape, and grading a live list against the snapshot. The doctor, the refresh
script and the tests all call these functions, so they cannot disagree about
what "drift" means.

Two trust labels, deliberately not one
--------------------------------------
The two surfaces carry different stability guarantees and are graded apart:

``extended``
    Owned by this repository. Every change is deliberate, so any drift is a
    defect: `contract/tools.json` is generated from the code and asserted
    byte-for-byte (`test_contract.py`).

``proxied_upstream``
    Owned by Roblox Studio. It can change at any Studio update, including
    additively, and a fresh proxy can also fail to *enumerate* - a flaky
    uplink reports an empty or partial list. Hence grading rather than
    equality: see :func:`compare_snapshot` for which differences fail and
    which only warn, and why.

What the snapshot records, and what it deliberately does not
------------------------------------------------------------
Per tool: the name, description **length**, required parameters, and each
property's JSON type (plus ``items_type``/``enum``/``has_default`` markers).
That mirrors `contract/build_contract.py::_normalise_schema` so the two
snapshots read the same way.

Description *wording* is not compared: it is Studio's prose and churns on doc
updates with no behavioural change - a comparison over wording would redden
on a typo fix and teach people to ignore the check. The length is recorded
because the tool list is paid on every call of every session.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

#: The trust label of the tools the Studio MCP proxy relays. Its opposite is
#: ``extended`` (this repository's own tools, pinned by `contract/tools.json`).
TRUST_UPSTREAM = "proxied_upstream"

#: The size at which a live list is read as "the proxy could not enumerate"
#: rather than "Studio dropped tools". An answer with nothing in it always
#: counts; an answer with at most this many tools counts only when the pin is
#: larger than this, because on a small pin "nearly empty" is just "dropped".
#: A populated list missing a few is a surface change, however many "a few" is:
#: the old rule (three or more missing) graded every drop as a proxy fault, so a
#: build that genuinely shed five tools would have exited 0.
TRANSIENT_MISSING_LIMIT = 3

FAIL = "FAIL"
WARNING = "WARNING"


def normalise_tool(tool: Mapping[str, Any]) -> Dict[str, Any]:
    """Reduce one ``tools/list`` entry to the snapshot shape.

    Accepts a raw wire dict (``{"name", "description", "inputSchema",
    "annotations"}``) or the output of :meth:`roblox_studio_mcp.types.Tool.to_dict`,
    which is the same shape with ``annotations`` present only when the tool is
    marked read-only - so "absent" and "false" normalise identically.
    """
    if not isinstance(tool, Mapping):
        tool = {"name": str(tool)}
    schema = tool.get("inputSchema") or tool.get("input_schema") or {}
    if not isinstance(schema, Mapping):
        schema = {}
    properties: Dict[str, Any] = {}
    raw_props = schema.get("properties") or {}
    if not isinstance(raw_props, Mapping):
        raw_props = {}
    for name, spec in raw_props.items():
        if not isinstance(spec, Mapping):
            # A malformed entry is kept as a type-only entry rather than
            # dropped: a property whose shape cannot be read is itself drift,
            # and silently omitting it would compare as "unchanged".
            properties[str(name)] = {"type": None}
            continue
        entry: Dict[str, Any] = {"type": spec.get("type")}
        items = spec.get("items")
        if isinstance(items, Mapping):
            entry["items_type"] = items.get("type")
        if "default" in spec:
            entry["has_default"] = True
        if spec.get("enum"):
            entry["enum"] = list(spec["enum"])
        properties[str(name)] = entry
    out: Dict[str, Any] = {
        "name": str(tool.get("name", "")),
        "description_chars": len(str(tool.get("description") or "")),
        "required": sorted(str(r) for r in (schema.get("required") or [])),
        "properties": properties,
    }
    annotations = tool.get("annotations") or {}
    if annotations.get("readOnlyHint"):
        out["read_only"] = True
    return out


def build_snapshot(dump: Mapping[str, Any]) -> Dict[str, Any]:
    """Build the snapshot document from a captured ``tools/list`` dump.

    A *dump* is the raw capture written by `contract/build_upstream.py --live`:
    ``{"captured", "source", "server_info", "tools"}``. The function is pure, so
    the suite can pin it the same way `test_contract.py` pins
    ``build_contract.build()``: regenerate from the checked-in dump and compare
    against the committed snapshot. A hand-edited snapshot then fails a test,
    and so does an edit to this function that the snapshot was not regenerated
    for.
    """
    tools = [normalise_tool(t) for t in (dump.get("tools") or [])]
    tools.sort(key=lambda t: t["name"])
    server_info = dump.get("server_info") or {}
    proxy: Dict[str, Any] = {}
    if server_info.get("name"):
        proxy["name"] = str(server_info["name"])
    if server_info.get("version"):
        proxy["version"] = str(server_info["version"])
    # The handshake carries no build id; `mcp.bat -V` does. Recorded when the
    # capture could read it, so a pin says which proxy answered - and omitted
    # entirely otherwise, which keeps older dumps reproducible unchanged.
    if dump.get("proxy_version"):
        proxy["build"] = str(dump["proxy_version"])
    snapshot: Dict[str, Any] = {
        "_comment": (
            "The upstream (relayed) tool surface, captured from a live "
            "tools/list through the StudioMCP proxy. Trust label: "
            "proxied_upstream - owned by Roblox Studio, not this repo, so it "
            "is graded, not asserted byte-for-byte. Refresh after a Studio "
            "update with `python contract/build_upstream.py --live` (writes "
            "this file and contract/upstream_live_dump.json together), and "
            "check any time with `python -m roblox_studio_mcp.doctor` - step 4 "
            "grades this file against the live list. Generated file; do not "
            "hand-edit."
            + (
                " CAPTURED WITH THIS MACHINE'S ClientAppSettings.json ACTIVE:"
                " this is one machine's surface, not the default one, and the"
                " doctor does not grade it."
                if dump.get("overrides") == "present"
                else ""
            )
        ),
        "trust": TRUST_UPSTREAM,
        "captured": str(dump.get("captured", "")),
        "source": str(dump.get("source", "")),
        "overrides": str(dump.get("overrides") or "unknown"),
        **({"profile": str(dump["profile"])} if dump.get("profile") else {}),
        "tool_count": len(tools),
        # Summed, because the cap in this repo governs *our own* extended tool
        # descriptions and this surface is Studio's. Nothing enforces a ceiling
        # here; recording the number is what makes the growth a reading rather
        # than a recollection - `skill` alone was 9,948 chars before it was
        # replaced (2026-11-11), and one tool can carry a session's budget.
        "description_chars_total": sum(t["description_chars"] for t in tools),
        "tools": tools,
    }
    if proxy:
        snapshot["proxy"] = proxy
    return snapshot


def classify_names(
    names: Iterable[str], extended_names: Iterable[str]
) -> Dict[str, List[str]]:
    """Split tool names into the two trust labels, sorted.

    Used by the doctor to keep the surfaces visibly separate in its output,
    which is the point of the exercise: one number covering both would be the
    shared trust label this module exists to avoid.
    """
    extended = set(extended_names)
    out: Dict[str, List[str]] = {"extended": [], "upstream": []}
    for name in names:
        bucket = "extended" if name in extended else "upstream"
        out[bucket].append(str(name))
    out["extended"].sort()
    out["upstream"].sort()
    return out


# --------------------------------------------------------------------------- #
# Drift grading
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Finding:
    """One graded difference between the snapshot and a live list."""

    level: str  # FAIL or WARNING
    kind: str   # missing | new | property-removed | required-changed | ...
    name: str
    detail: str

    def render(self) -> str:
        return "%s [%s] %s: %s" % (self.level, self.kind, self.name, self.detail)


@dataclass
class UpstreamReport:
    """The verdict of one comparison, plus the reasoning behind each line."""

    findings: List[Finding] = field(default_factory=list)
    checked: int = 0
    live_count: int = 0
    #: Total description characters the *live* surface carried, so a caller can
    #: put it beside the snapshot's total. Reported, never graded: the cap in
    #: this repo covers its own extended tools, and this text is Studio's.
    live_chars: int = 0

    @property
    def failures(self) -> List[Finding]:
        return [f for f in self.findings if f.level == FAIL]

    @property
    def warnings(self) -> List[Finding]:
        return [f for f in self.findings if f.level == WARNING]

    @property
    def ok(self) -> bool:
        return not self.findings

    @property
    def exit_code(self) -> int:
        return 1 if self.failures else 0

    def verdict(self) -> str:
        if self.ok:
            return "no drift"
        parts = []
        if self.failures:
            parts.append("%d failure(s)" % len(self.failures))
        if self.warnings:
            parts.append("%d warning(s)" % len(self.warnings))
        return ", ".join(parts)

    def render(self) -> List[str]:
        return [f.render() for f in self.findings]


def compare_snapshot(
    snapshot: Mapping[str, Any],
    live_tools: Sequence[Mapping[str, Any]],
    studio_attached: bool = True,
) -> UpstreamReport:
    """Grade a live ``tools/list`` against the pinned snapshot.

    The policy, and why each way
    ----------------------------
    * **missing** (in the snapshot, absent from the live list) is a **failure**.
      That is the silent risk this whole mechanism exists for: a renamed or
      dropped upstream tool breaks every caller that invokes it, at runtime,
      in someone's session, with nothing upstream of the call reporting it.
      *Unless* the list looks unenumerated - empty, or carrying at most
      ``TRANSIENT_MISSING_LIMIT`` tools when the pin holds more than that. That
      is the shape a proxy whose Studio uplink never warmed produces, not a
      Studio that dropped tools, and failing on it would redden CI for a state
      the next run fixes. Those absences are warnings, and the report says
      which pattern it saw. A populated list that lost some tools is a surface
      change, however many "some" is.
    * **new** (live, absent from the snapshot) is a **warning**. Roblox may add
      tools at any update; nothing in this repo breaks. It is a prompt to
      refresh the snapshot, not a defect. *Unless* no Studio is attached: the
      proxy then relays its whole catalog, so an extra tool may be one this
      machine's flags hide rather than an upstream addition. Measured
      2026-11-24 - a fresh proxy with no Studio connected answered with all 49
      catalog tools, against the 41 a default-flag Studio relays. Those extras
      are reported once, as ungraded, because the only safe refresh is from a
      capture that had a Studio attached.
    * **a removed property, or a changed required set** is a **failure**. A
      caller built against the snapshot passes a parameter that no longer
      exists (silently ignored or refused, depending on the side), or omits one
      that is now required. This is the same silent-failure class as a missing
      tool, so it grades the same way.
    * **an added property** is a **warning**: additive, and the snapshot is
      meant to lag exactly this.
    * **description length** changed is a **warning**: the list is paid every
      session, and a large jump is worth noticing, but wording churn is not a
      break.
    * **read_only** flipped is a **warning**: it is Studio's parallel-execution
      hint. Failing on it would redden on annotation churn this repo does not
      control; the warning keeps it visible.

    Everything the grader does not know how to compare, it ignores: the point
    is a stable caller-visible surface, not matching Studio's internals.
    """
    pinned = {str(t["name"]): t for t in (snapshot.get("tools") or [])}
    live = {}
    for t in live_tools:
        norm = normalise_tool(t)
        live[str(norm["name"])] = norm
    report = UpstreamReport(
        checked=len(pinned),
        live_count=len(live),
        live_chars=sum(int(t.get("description_chars") or 0) for t in live.values()),
    )

    missing = sorted(set(pinned) - set(live))
    # An empty answer is always "the proxy never warmed", whatever the pin's
    # size. A *nearly* empty one only means that when the pin is bigger than the
    # tolerance itself: with two tools pinned, one live is a genuine drop and
    # keying on the live count alone graded it as a proxy fault and exited 0.
    # Found by review on 2026-11-24 and proven with a two-tool pin.
    looks_unenumerated = not live or (
        len(live) <= TRANSIENT_MISSING_LIMIT and len(pinned) > TRANSIENT_MISSING_LIMIT
    )
    for name in missing:
        if looks_unenumerated:
            report.findings.append(
                Finding(
                    WARNING,
                    "missing",
                    name,
                    "absent from a live list that looks unenumerated (%d live, "
                    "%d pinned) - that pattern is a proxy that failed to "
                    "enumerate, not a drop. Re-run once Studio is settled; a "
                    "populated list still missing this tool is a failure."
                    % (len(live), len(pinned)),
                )
            )
        else:
            report.findings.append(
                Finding(
                    FAIL,
                    "missing",
                    name,
                    "pinned in the snapshot but absent from the live "
                    "tools/list. A rename or drop upstream breaks every "
                    "caller of this tool at runtime. Refresh the snapshot "
                    "(python contract/build_upstream.py --live) if the "
                    "change is real; investigate the Studio update if it is "
                    "not.",
                )
            )

    extra = sorted(set(live) - set(pinned))
    if extra and studio_attached:
        for name in extra:
            report.findings.append(
                Finding(
                    WARNING,
                    "new",
                    name,
                    "live but not pinned - upstream added a tool, or this "
                    "machine's ClientAppSettings.json is active. Nothing here "
                    "breaks; refresh the snapshot only from a default-flag "
                    "Studio.",
                )
            )
    elif extra:
        # One line, not one per tool: they share a cause, and the cause is not
        # an upstream change. Measured 2026-11-24 - with no Studio attached a
        # fresh proxy answers with its whole 49-tool catalog, so these are the
        # tools a default-flag Studio hides. Refreshing here would pin the
        # unfiltered surface as if it were the default one.
        report.findings.append(
            Finding(
                WARNING,
                "ungraded",
                "%d tool(s)" % len(extra),
                "live but not pinned, and not gradable without a Studio: an "
                "unattached proxy relays its whole catalog, so an extra tool "
                "may be one this machine's flags hide rather than an upstream "
                "addition (%s). Open a Studio and capture before refreshing."
                % ", ".join(extra),
            )
        )

    for name in sorted(set(pinned) & set(live)):
        want, got = pinned[name], live[name]
        want_props = want.get("properties") or {}
        got_props = got.get("properties") or {}
        for prop in sorted(set(want_props) - set(got_props)):
            report.findings.append(
                Finding(
                    FAIL,
                    "property-removed",
                    name,
                    "parameter %r is pinned but no longer advertised; callers "
                    "built against the snapshot pass it. Refresh the snapshot "
                    "if the change is real." % prop,
                )
            )
        for prop in sorted(set(got_props) - set(want_props)):
            report.findings.append(
                Finding(
                    WARNING,
                    "property-added",
                    name,
                    "new optional parameter %r advertised upstream; additive, "
                    "so only the snapshot is stale." % prop,
                )
            )
        for prop in sorted(set(want_props) & set(got_props)):
            want_entry = want_props[prop]
            got_entry = got_props[prop]
            if want_entry != got_entry:
                report.findings.append(
                    Finding(
                        FAIL,
                        "property-changed",
                        name,
                        "parameter %r changed shape: pinned %r, live %r. A "
                        "type or enum change breaks callers that pass the old "
                        "value." % (prop, want_entry, got_entry),
                    )
                )
        if list(want.get("required") or []) != list(got.get("required") or []):
            report.findings.append(
                Finding(
                    FAIL,
                    "required-changed",
                    name,
                    "required set changed: pinned %r, live %r."
                    % (list(want.get("required") or []), list(got.get("required") or [])),
                )
            )
        if want.get("description_chars") != got.get("description_chars"):
            report.findings.append(
                Finding(
                    WARNING,
                    "description-length",
                    name,
                    "description length changed: pinned %s chars, live %s. "
                    "Wording is Studio's and churns; the list is paid every "
                    "session, so a large jump is worth a look."
                    % (want.get("description_chars"), got.get("description_chars")),
                )
            )
        if bool(want.get("read_only", False)) != bool(got.get("read_only", False)):
            report.findings.append(
                Finding(
                    WARNING,
                    "read-only-flipped",
                    name,
                    "the parallel-execution hint changed: pinned read_only=%s, "
                    "live read_only=%s. Studio's annotation, not ours."
                    % (
                        bool(want.get("read_only", False)),
                        bool(got.get("read_only", False)),
                    ),
                )
            )
    return report


def load_snapshot(path: str) -> Dict[str, Any]:
    """Read a snapshot document from disk (thin wrapper, for the doctor)."""
    import json

    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def snapshot_names(snapshot: Mapping[str, Any]) -> List[str]:
    """The tool names a snapshot pins, sorted."""
    return sorted(str(t["name"]) for t in (snapshot.get("tools") or []))
