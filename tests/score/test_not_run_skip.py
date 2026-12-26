"""A transcript whose sidecar says `not_run` is no run: a resumed invocation that was killed while it re-executed a
`not_run` entry leaves a cut transcript beside that sidecar. `tsbench score` does not score it and lists it."""
from __future__ import annotations

import json

from tsbench.score import score as score_mod
from tsbench.tasks import load


def _run(folder, task_id: str, outcome: str) -> None:
    path = folder / "claude-haiku-5-5" / "A" / "medium" / f"{task_id}-k1.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    answer = {"Dq": 1000.0, "B": 700.0, "C": None, "out_of_scope": False, "reason": "x"}
    events = [{"type": "assistant", "message": {"id": "m", "content": [
        {"type": "tool_use", "id": "s1", "name": "StructuredOutput", "input": answer}]}}]
    if outcome == "result":
        events.append({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.01,
                       "structured_output": answer})
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    path.with_name(f"{task_id}-k1.meta.json").write_text(json.dumps({"outcome": outcome}), encoding="utf-8")


def test_a_transcript_beside_a_not_run_sidecar_is_skipped_and_listed(tmp_path):
    """Two fit tasks: one finished run, one cut transcript whose sidecar says `not_run`. Only the first is scored;
    the second is in `skipped_not_run` and the summary warns about it.

    Red before the fix: assert 2 == 1 (the cut not_run transcript was scored, its answer rescued).
    """
    fits = [t for t in load("pilot", "v3") if t["answer_schema"] == "fit_v3"][:2]
    _run(tmp_path, fits[0]["id"], "result")
    _run(tmp_path, fits[1]["id"], "not_run")
    got = score_mod.score_dir(tmp_path, "pilot", version="v3")
    assert len(got["rows"]) == 1
    assert got["skipped_not_run"] == [f"claude-haiku-5-5/A/medium/{fits[1]['id']}-k1"]
    assert any(ln.startswith("warning: not scored, sidecar outcome not_run: 1") for ln in score_mod.summary_lines(got))
