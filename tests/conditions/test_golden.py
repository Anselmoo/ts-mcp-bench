"""The golden MCP tool list of tanabesugano 2.1.0 (`data/conditions/ts-tools-2.1.0.json`) and the two checks that use
it: `conditions.compare_listing` (the doctor: server name, version and every recorded tool field) and the C branch of
`conditions.check_init` (every run: the init tool names equal the golden names minus the disallowed tools).

The golden file and the 2.0.0 fixture are written by tools/golden_tools.py from a 2.1.0 and a 2.0.0 server (the same
bytes from the repository's server and from a fresh install). Per tool they record the input property names, the full
input schema, the output property names and the full output schema. `ts-tools-2.1.0.evidence.json` is the first
listing (sha256 5aeeb9d9..., input property names only); the golden file must agree with it on every field it recorded.
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from tsbench import conditions
from tsbench.core import resource

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
GOLDEN_SHA256 = "864b884b5bd680662acb12fa7984159979b51161f0b38afb1047bd3f2ffc941c"  # tools/golden_tools.py, 2.1.0
V200_SHA256 = "ec301f5944ca62f51b7b7cf902039d73892ad123590de7d0c1ad1e6e8d113663"  # the same script, 2.0.0


def _listing(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _init_c(tools: list[str]) -> dict:
    return {"type": "system", "subtype": "init", "model": "m", "tools": [*tools, conditions.STRUCTURED_TOOL],
            "mcp_servers": [{"name": "tanabesugano", "status": "connected"}]}


def test_the_golden_file_has_the_pinned_sha256():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'GOLDEN_TOOLS_SHA256'."""
    data = resource("conditions/ts-tools-2.1.0.json").read_bytes()
    assert hashlib.sha256(data).hexdigest() == GOLDEN_SHA256
    assert conditions.GOLDEN_TOOLS_SHA256 == GOLDEN_SHA256


def test_the_2_0_0_fixture_has_its_sha256():
    assert hashlib.sha256((FIXTURES / "ts-tools-2.0.0.json").read_bytes()).hexdigest() == V200_SHA256


def test_load_golden_tools_refuses_a_file_with_another_hash(tmp_path):
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    other = tmp_path / "ts-tools.json"
    other.write_text(json.dumps({"server": "tanabesugano", "version": "2.1.0", "tools": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="sha256"):
        conditions.load_golden_tools(other)


def test_the_golden_listing_matches_itself():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    golden = conditions.load_golden_tools()
    assert golden["server"] == "tanabesugano" and golden["version"] == "2.1.0" and len(golden["tools"]) == 22
    assert conditions.compare_listing(golden) == []


def test_a_2_0_0_listing_fails_the_golden_comparison():
    """The tool names of 2.0.0 and 2.1.0 are identical, so a names-only check cannot tell them apart; the version and
    the recorded schemas can. Observed red against v0.1.0 (with only the golden data file added): AttributeError:
    module 'tsbench.conditions' has no attribute 'load_golden_tools'."""
    old = _listing("ts-tools-2.0.0.json")
    golden = conditions.load_golden_tools()
    assert sorted(old["tools"]) == sorted(golden["tools"])  # the reason a name check alone is not enough
    problems = conditions.compare_listing(old)
    assert any("version 2.0.0" in p and "2.1.0" in p for p in problems)
    assert any("schema sha256" in p for p in problems)
    changed = {p.split()[1]: p for p in problems if p.startswith("tool ")}
    # the five tools whose input names changed, and 12 more whose input schemas differ (descriptions, defaults)
    assert {"ts_fit_plot_app", "ts_fit_script", "ts_fit_spectrum", "ts_ratio_fit_app",
            "ts_reverse_fit_app"} <= set(changed) and len(changed) == 17
    assert all("input_schema" in p for p in changed.values())


def test_compare_listing_names_a_missing_and_an_extra_tool():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    golden = conditions.load_golden_tools()
    tools = dict(golden["tools"])
    tools.pop("ts_explain")
    tools["ts_new_tool"] = {"props": [], "out_props": [], "out_schema": None}
    problems = conditions.compare_listing({**golden, "tools": tools})
    assert "tools missing from the server: ts_explain" in problems
    assert "tools the golden file does not have: ts_new_tool" in problems


def test_compare_listing_flags_another_server_name():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    golden = conditions.load_golden_tools()
    assert any("server name 'other'" in p for p in conditions.compare_listing({**golden, "server": "other"}))


def test_listing_sha256_does_not_depend_on_the_order_of_the_tools():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    golden = conditions.load_golden_tools()
    reordered = {**golden, "tools": dict(reversed(list(golden["tools"].items())))}
    assert conditions.listing_sha256(reordered) == conditions.listing_sha256(golden)


def test_golden_tool_names_are_the_prefixed_golden_names():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'golden_tool_names'."""
    names = conditions.golden_tool_names()
    assert len(names) == 22 and all(n.startswith(conditions.MCP_TOOL_PREFIX) for n in names)
    assert f"{conditions.MCP_TOOL_PREFIX}ts_fit_spectrum" in names


def test_check_init_c_passes_with_exactly_the_golden_names():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'golden_tool_names'."""
    assert conditions.check_init(conditions.get("C"), _init_c(conditions.golden_tool_names()), "m") == []


def test_check_init_c_fails_when_a_golden_tool_is_missing():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'golden_tool_names'."""
    names = [n for n in conditions.golden_tool_names() if not n.endswith("__ts_explain")]
    problems = conditions.check_init(conditions.get("C"), _init_c(names), "m")
    assert problems == [f"C: golden tools missing from init: ['{conditions.MCP_TOOL_PREFIX}ts_explain']"]


def test_check_init_c_fails_on_a_tool_the_golden_file_does_not_have():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'golden_tool_names'."""
    extra = f"{conditions.MCP_TOOL_PREFIX}ts_new_tool"
    problems = conditions.check_init(conditions.get("C"), _init_c([*conditions.golden_tool_names(), extra]), "m")
    assert problems == [f"C: init tools not in the golden list: ['{extra}']"]


def test_check_init_c_accepts_the_golden_names_minus_the_disallowed_tools():
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'golden_tool_names'."""
    blocked = list(conditions.IMAGE_TOOLS)
    names = [n for n in conditions.golden_tool_names() if n not in blocked]
    assert conditions.check_init(conditions.get("C"), _init_c(names), "m", blocked) == []


def test_tools_expected_for_c_names_the_golden_file():
    """Observed red against v0.1.0 (with only the golden data file added): KeyError: 'mcp_tools'."""
    exp = conditions.tools_expected("C")
    assert exp["mcp_tools"] == conditions.golden_tool_names()
    assert exp["golden_sha256"] == GOLDEN_SHA256


# ------------------------------------------------------------------ the full input schema of every tool
EVIDENCE_210 = FIXTURES / "ts-tools-2.1.0.evidence.json"  # the first listing (input property names only), 5aeeb9d9...


def test_the_golden_file_records_the_full_input_schema_of_every_tool():
    """Types, defaults, enums and required inputs are part of the comparison. Observed red against b5962c9:
    AssertionError: assert 'input_schema' in ('props', 'out_props', 'out_schema')."""
    golden = conditions.load_golden_tools()
    assert "input_schema" in conditions.LISTING_FIELDS
    for name, spec in golden["tools"].items():
        schema = spec["input_schema"]
        assert schema["type"] == "object" and sorted(schema.get("properties", {})) == spec["props"], name
    fit = golden["tools"]["ts_fit_spectrum"]["input_schema"]
    assert fit["properties"]["d_count"]["type"] == "integer" and "observed_peaks_cm1" in fit["required"]
    assert any("enum" in str(v) for v in fit["properties"].values())  # e.g. spin_state, geometry


def test_the_golden_file_agrees_with_the_first_listing_on_every_field_that_one_recorded():
    """The regenerated file differs from the evidence file only by the added `input_schema`."""
    first = json.loads(EVIDENCE_210.read_text(encoding="utf-8"))
    golden = conditions.load_golden_tools()
    assert {k: first[k] for k in ("server", "version")} == {k: golden[k] for k in ("server", "version")}
    assert sorted(first["tools"]) == sorted(golden["tools"])
    for name, spec in first["tools"].items():
        assert {f: golden["tools"][name][f] for f in ("props", "out_props", "out_schema")} == spec, name


def test_a_changed_default_of_an_existing_input_is_caught():
    """What the first golden file could not see: an existing input with another default. Observed red against
    b5962c9: KeyError: 'input_schema'."""
    golden = conditions.load_golden_tools()
    changed = json.loads(json.dumps(golden))
    props = changed["tools"]["ts_fit_spectrum"]["input_schema"]["properties"]
    key = next(k for k, v in props.items() if "default" in v)
    props[key]["default"] = "changed"
    assert "tool ts_fit_spectrum differs in input_schema" in conditions.compare_listing(changed)
