"""`tsbench doctor` against the golden tool list (H-C1, H-C2, H-C3 of the Study 2 harness contract).

The doctor starts the local MCP server once, reads `initialize.serverInfo`, lists the tools in the form of the golden
file and makes one `ts_fit_spectrum` call on a fixed d3 input (17400 / 24600 cm-1). Drift of any of these is a FAIL.
The unit tests replace the server by `inspect_server` stand-ins; the last test talks to the real local server (2.1.0,
pinned) and is skipped if its binary is not installed.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from tsbench import conditions
from tsbench.run import doctor, runner

FIXTURES = pathlib.Path(__file__).parents[1] / "conditions" / "fixtures"

# the fields of a 2.1.0 ts_fit_spectrum result that H-C3 asks for (taken from a live call, 27 Nov 2026)
FIT_210 = {
    "fitted_Dq": 1739.9995, "fitted_B": 728.5745, "fitted_C": 4133.0, "Dq_source": "fitted", "B_source": "fitted",
    "C_source": "default", "Dq_estimator": "least_squares", "Dq_nu1": 1740.0,
    "assumptions": ["all bands are treated as spin-allowed"], "warnings": ["degrees of freedom = 0"],
    "minima": [{"Dq": 1740.0, "B": 728.57, "C": 4133.0, "lowest_rmse": True, "ambiguous": False}],
    "band_assignments": [{"observed_cm1": 17400.0, "level_uid": "4_T_2#0"}],
}
# what 2.0.0 returns for the same call: no provenance field at all
FIT_200 = {"fitted_Dq": 1739.9988, "fitted_B": 728.57, "fitted_C": 4133.0, "warnings": []}


def by_check(rows):
    return {check: (status, detail) for status, check, detail in rows}


def _server(monkeypatch, listing: dict, fit: dict | None, fit_error: str | None = None):
    monkeypatch.setattr(doctor.runner, "find_mcp_command", lambda repo=None: "/bin/tsmcp")
    monkeypatch.setattr(doctor.runner, "render_ts_json",
                        lambda command, stderr_log=None: {
                            "mcpServers": {"tanabesugano": {"command": "/bin/tsmcp", "args": []}}})
    seen = {}

    def inspect(command, args, timeout_s, fit_args=None):
        seen.update(command=command, args=args, fit_args=fit_args)
        return {**listing, "fit": fit, "fit_error": fit_error}

    monkeypatch.setattr(doctor, "inspect_server", inspect)
    return seen


def test_check_mcp_passes_on_the_golden_listing_and_a_2_1_0_fit(monkeypatch):
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    seen = _server(monkeypatch, conditions.load_golden_tools(), FIT_210)
    rows = by_check(doctor.check_mcp())
    assert rows["MCP serverInfo"] == ("OK", "tanabesugano 2.1.0")
    assert rows["MCP tools"][0] == "OK" and "22 tools" in rows["MCP tools"][1]
    assert rows["MCP schema"][0] == "OK" and conditions.GOLDEN_TOOLS_SHA256[:12] in rows["MCP schema"][1]
    assert rows["MCP fit provenance"][0] == "OK", rows["MCP fit provenance"]
    assert seen["fit_args"] == doctor.FIT_PROBE_ARGS


def test_check_mcp_fails_on_a_2_0_0_server(monkeypatch):
    """The acceptance criterion "doctor fails on 2.0.0", with the 2.0.0 listing and the 2.0.0 fit result. Observed red
    against v0.1.0 (with only the golden data file added): AttributeError: <module 'tsbench.run.doctor'> has no
    attribute 'inspect_server' (the v0.1.0 doctor checked three tool names only, which 2.0.0 has)."""
    _server(monkeypatch, json.loads((FIXTURES / "ts-tools-2.0.0.json").read_text(encoding="utf-8")), FIT_200)
    rows = by_check(doctor.check_mcp())
    assert rows["MCP serverInfo"] == ("FAIL", "tanabesugano 2.0.0, required 2.1.0")
    assert rows["MCP tools"][0] == "OK"  # the names are the same in 2.0.0
    assert rows["MCP schema"][0] == "FAIL" and "ts_fit_spectrum" in rows["MCP schema"][1]
    status, detail = rows["MCP fit provenance"]
    assert status == "FAIL"
    for field in ("Dq_source", "B_source", "C_source", "Dq_estimator", "Dq_nu1", "assumptions", "minima",
                  "band_assignments"):
        assert field in detail


def test_check_mcp_fails_when_c_source_is_not_default(monkeypatch):
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    _server(monkeypatch, conditions.load_golden_tools(), {**FIT_210, "C_source": "fitted"})
    status, detail = by_check(doctor.check_mcp())["MCP fit provenance"]
    assert status == "FAIL" and "C_source 'fitted', expected 'default'" in detail


def test_check_mcp_fails_when_a_minimum_has_no_lowest_rmse(monkeypatch):
    """`lowest_rmse` is a field of each entry of `minima`, not of the result itself (live 2.1.0 call). Observed red
    against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions' has no
    attribute 'load_golden_tools'."""
    _server(monkeypatch, conditions.load_golden_tools(), {**FIT_210, "minima": [{"Dq": 1740.0, "B": 728.57}]})
    status, detail = by_check(doctor.check_mcp())["MCP fit provenance"]
    assert status == "FAIL" and "lowest_rmse" in detail


def test_check_mcp_fails_when_the_fit_call_errors(monkeypatch):
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    _server(monkeypatch, conditions.load_golden_tools(), None, "the tool returned isError")
    assert by_check(doctor.check_mcp())["MCP fit provenance"] == (
        "FAIL", "ts_fit_spectrum call failed: the tool returned isError")


def test_check_mcp_names_a_missing_tool(monkeypatch):
    """Observed red against v0.1.0 (with only the golden data file added): AttributeError: module 'tsbench.conditions'
    has no attribute 'load_golden_tools'."""
    golden = conditions.load_golden_tools()
    tools = {k: v for k, v in golden["tools"].items() if k != "ts_explain"}
    _server(monkeypatch, {**golden, "tools": tools}, FIT_210)
    assert by_check(doctor.check_mcp())["MCP tools"] == ("FAIL", "21 tools; tools missing from the server: ts_explain")


def test_check_versions_fails_on_claude_drift(monkeypatch):
    """H-0b: drift from tools/expected-versions.txt is a FAIL. Observed red against v0.1.0 (with only the golden data
    file added): AssertionError: assert ('WARN' == 'FAIL'."""
    monkeypatch.setattr(doctor, "claude_version_string", lambda env=None: "2.1.999 (Claude Code)")
    monkeypatch.setattr(doctor.importlib.metadata, "version", lambda name: "2.1.0")
    rows = by_check(doctor.check_versions({}, {"claude": "2.1.332", "tanabesugano": "2.1.0"}))
    assert rows["claude CLI"][0] == "FAIL" and "2.1.332" in rows["claude CLI"][1]


def test_the_expected_versions_file_pins_2_1_0_and_the_claude_version():
    """Observed red against v0.1.0 (with only the golden data file added): AssertionError: assert '2.0.0' == '2.1.0'."""
    expected = doctor.load_expected()
    assert expected["tanabesugano"] == "2.1.0" == runner.REQUIRED_TANABESUGANO
    assert expected["claude"] == "2.1.332"


@pytest.mark.skipif(runner.find_mcp_command(runner.REPO_ROOT) is None, reason="tanabesugano-mcp not installed")
def test_check_mcp_passes_against_the_installed_server():
    """The real local server of the pinned 2.1.0 (no model, no network). Observed red against v0.1.0 (with only the
    golden data file added): KeyError: 'MCP serverInfo'."""
    rows = by_check(doctor.check_mcp())
    for check in ("MCP serverInfo", "MCP tools", "MCP schema", "MCP fit provenance"):
        assert rows[check][0] == "OK", (check, rows[check])
