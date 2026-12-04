"""The tool-call counts of scores.csv: `n_mcp_calls` and `n_bash_calls` count every call by name;
`n_mcp_calls_ok` and `n_bash_calls_ran` count only the calls with a paired tool_result that is not an error (a name
the CLI refuses, such as a lowercase `bash`, gets an error result, and so does a Bash command that fails)."""
from __future__ import annotations

import json

from tsbench.score import extract
from tsbench.score import score as score_mod

TASK = {"id": "T-fit", "class": "K1_anchor", "answer_schema": "fit_v3", "split": "pilot", "prompt": "x",
        "d_count": 3, "bands_cm1": [17400.0, 24600.0], "tolerance_reason": "fixture", "oracle_sha256": "0" * 64,
        "band_source": "fixture", "expect_out_of_scope": False, "geometry": "Oh", "required": ["Dq", "B"],
        "undetermined": [], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
        "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}}


def use(uid: str, name: str) -> dict:
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": uid, "name": name, "input": {}}]}}


def result(uid: str, is_error: bool | None = None) -> dict:
    block = {"type": "tool_result", "tool_use_id": uid, "content": "x"}
    if is_error is not None:
        block["is_error"] = is_error
    return {"type": "user", "message": {"content": [block]}}


def test_only_calls_with_a_result_that_is_no_error_are_ok(tmp_path):
    """Three Bash calls (one refused as `bash`, one failing, one fine) and three MCP calls (one with an error result,
    one without any result, one fine): n_bash_calls 3, n_bash_calls_ran 1, n_mcp_calls 3, n_mcp_calls_ok 1.

    Red before the fix: KeyError: 'n_bash_calls_ran'.
    """
    events = [use("b1", "bash"), result("b1", True), use("b2", "Bash"), result("b2", True), use("b3", "Bash"),
              result("b3", False), use("m1", "mcp__tanabesugano__ts_fit_spectrum"), result("m1", True),
              use("m2", "mcp__tanabesugano__ts_fit_spectrum"), use("m3", "mcp__tanabesugano__ts_fit_spectrum"),
              result("m3"),
              {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.0,
               "structured_output": {"Dq": 1740.0, "B": 728.6, "C": None, "out_of_scope": False, "reason": "x"}}]
    path = tmp_path / "m" / "C" / "medium" / "T-fit-k1.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    row, _ = score_mod.score_row(TASK, extract.read_transcript(path), path)
    assert (row["n_bash_calls"], row["n_bash_calls_ran"]) == (3, 1)
    assert (row["n_mcp_calls"], row["n_mcp_calls_ok"]) == (3, 1)
    assert "n_mcp_calls_ok" in score_mod.SCORE_COLUMNS and "n_bash_calls_ran" in score_mod.SCORE_COLUMNS


def test_the_transcript_keeps_the_error_flag_of_a_tool_result(tmp_path):
    """`Transcript.tool_results` carries `is_error` (True only for a literal true).

    Red before the fix: KeyError: 'is_error'.
    """
    path = tmp_path / "t.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in [result("a", True), result("b"), result("c", False)]),
                    encoding="utf-8")
    assert [r["is_error"] for r in extract.read_transcript(path).tool_results] == [True, False, False]
