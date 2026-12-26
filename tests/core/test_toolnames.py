"""H-B6: tool names are compared case-insensitively, through one helper (`tsbench.core.toolnames.is_bash`), at every
site that reads a transcript: score/artifacts.py (the Bash commands), score/score.py and score/tool_use.py
(`n_bash_calls`), score/solution_path.py (the command and its heredocs), analyze/strategy.py (the `bash` tag),
analyze/snippets.py (the code files), report/explain.py (the short input and the condition of an init event) and
figures/listing.py (the script of the code listing).

One transcript of condition B whose single shell call is named `bash` (as Sonnet named it in 15 runs of Study 1) goes
through every site.
"""
from __future__ import annotations

import json

import pytest

from tsbench.analyze import snippets, strategy
from tsbench.core.toolnames import is_bash
from tsbench.figures import listing
from tsbench.report import explain
from tsbench.score import artifacts, solution_path, tool_use
from tsbench.score.extract import read_transcript
from tsbench.score.score import score_row
from tsbench.tasks import load

COMMAND = ("cat > fit.py <<'EOF'\nimport numpy as np\n\nm = [[2.0, 1.0], [1.0, 2.0]]\nprint(np.linalg.eigvalsh(m))\n"
           "EOF\npython3 fit.py")  # a heredoc of four lines: the shortest that figures/listing.py shows


@pytest.mark.parametrize("name,want", [("Bash", True), ("bash", True), ("BASH", True), ("Bashx", False),
                                       ("mcp__tanabesugano__ts_fit_spectrum", False), (None, False), (5, False)])
def test_is_bash(name, want):
    assert is_bash(name) is want


@pytest.fixture
def lower_case_run(tmp_path):
    task = load("pilot")[0]
    events = [
        {"type": "system", "subtype": "init", "tools": ["Bash", "StructuredOutput"], "mcp_servers": [],
         "model": "claude-sonnet-5-5"},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "toolu_1", "name": "bash", "input": {"command": COMMAND}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "content": "[1. 3.]"}]}},
        {"type": "result", "subtype": "success", "is_error": False, "result": "done", "total_cost_usd": 0,
         "structured_output": {"Dq": 1.0, "B": 3.0, "C": None, "out_of_scope": False, "reason": "x"}},
    ]
    path = tmp_path / "claude-sonnet-5-5" / "B" / "medium" / f"{task['id']}-k1.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    return task, path, read_transcript(path)


def test_every_site_counts_a_call_named_bash(lower_case_run):
    """Observed red against commit 526033b, with the helper defined in the test: AssertionError: assert 0
    == 1 (`n_bash_calls` of score/score.py:344, the Study 1 defect)."""
    task, path, tr = lower_case_run
    row, _ = score_row(task, tr, path)
    assert row["n_bash_calls"] == 1                                      # score/score.py
    assert tool_use.tool_use(task, tr, "B")["n_bash_calls"] == 1         # score/tool_use.py
    code = artifacts.extract_code(path, write=False, tr=tr)              # score/artifacts.py
    assert [e["kind"] for e in code] == ["bash", "heredoc"] and code[1]["name"] == "fit.py"
    sp = solution_path.solution_path(path, task=task, tr=tr)             # score/solution_path.py
    assert sp["steps"][0]["command"] == COMMAND and [s["name"] for s in sp["steps"][0]["scripts"]] == ["fit.py"]
    assert strategy.strategies(sp) == ["diagonalisation"]               # analyze/strategy.py: read as shell code
    assert [c for _, c in snippets._commands(tr)] == [COMMAND]           # analyze/snippets.py
    assert explain._short_input("bash", {"command": "ls -la"}) == "ls -la"  # report/explain.py
    assert explain._condition_from_tools(["bash", "StructuredOutput"]) == "B"
    script = listing.bash_script([{"name": "bash", "input": {"command": COMMAND}}])  # figures/listing.py
    assert script is not None and "import numpy as np" in script[0]
