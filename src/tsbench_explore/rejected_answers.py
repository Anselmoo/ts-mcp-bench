"""Answers with a usable value that the answer format rejected: "wrong" by form, right or wrong by value.

Data: the runs without a valid answer (`unparseable` in scores.csv) and what they submitted (transcripts). A run could
submit its answer five times; a submission had to pass a JSON schema that takes numbers but not numbers written as
text. Computation: the last submission is read by the frozen parser of the scorer (`extract.answer_v3`), which does
take "737" for 737, and judged by the frozen scorer (`numeric.score_v3`). Two repairs come before it: quotes inside a
text ("\\"undetermined\\"") are removed, and "None", "null" and "" count as no value.

The verdicts of the study stay as they are. This table says how many of them rest on the form alone.

Falsifier: the rejected submissions, read as numbers, are wrong as well.
"""
from __future__ import annotations

from collections import Counter

from tsbench.score.extract import answer_v3
from tsbench.score.numeric import score_v3
from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["rejected", "run"]

TOOL = "StructuredOutput"


def _repair(value):
    if isinstance(value, dict):
        return {k: _repair(v) for k, v in value.items()}
    if isinstance(value, str):
        value = value.strip().strip('"').strip()
        return None if value.lower() in ("", "none", "null") else value
    return value


def _is_text(value) -> bool:
    if isinstance(value, dict):
        return any(_is_text(v) for v in value.values())
    return isinstance(value, str) and value.strip().lower() != "undetermined"


def rejected(study: Study2, row: dict, task: dict) -> dict | None:
    """The last submission of a run without a valid answer, read and judged; None when it submitted nothing."""
    calls = [u["input"] for u in study.transcript(row).tool_uses if u["name"] == TOOL]
    if not calls or not isinstance(calls[-1], dict):
        return None
    last = calls[-1]
    answer = answer_v3(last | {p: _repair(last.get(p)) for p in ("Dq", "B", "C")}, task["answer_schema"])
    score = score_v3(task, answer)
    return {"n_submissions": len(calls), "answer": answer, "score": score,
            "text_in": " ".join(p for p in ("Dq", "B", "C") if _is_text(last.get(p)))}


def _show(answer: dict | None, p: str) -> str:
    v = answer.get(p) if answer else None
    return f"{v['low']:g} to {v['high']:g}" if isinstance(v, dict) else "" if v is None else str(v)


def run(study: Study2) -> Result:
    tasks = study.tasks()
    rows = []
    for r in study.rows:
        if r["unparseable"] != "True":
            continue
        got = rejected(study, r, tasks[r["task_id"]])
        rows.append({"model": r["model"], "condition": r["condition"], "task_id": r["task_id"],
                     "k_index": r["k_index"], "ended": r["result_subtype"],
                     "n_submissions": got["n_submissions"] if got else 0,
                     "text_instead_of_number_in": got["text_in"] if got else "",
                     **{p: _show(got["answer"] if got else None, p) for p in ("Dq", "B", "C")},
                     "value_right": bool(got["score"]["correct"]) if got else None})
    counts = []
    n_right = Counter((r["model"], r["condition"]) for r in study.rows if r["correct"] == "True")
    for m in sorted({r["model"] for r in study.rows}):
        for c in CONDITIONS:
            sel = [r for r in rows if r["model"] == m and r["condition"] == c]
            saved = sum(r["value_right"] is True for r in sel)
            counts.append({"model": m, "condition": c, "n_runs": 159, "n_without_answer": len(sel),
                           "n_submitted": sum(r["n_submissions"] > 0 for r in sel), "n_value_right": saved,
                           "n_right_scored": n_right[m, c], "n_right_with_these": n_right[m, c] + saved})
    total = {k: sum(r[k] for r in counts) for k in counts[0] if k.startswith("n_")}
    counts += [{"model": "all", "condition": c, **{k: sum(r[k] for r in counts if r["condition"] == c)
                                                   for k in total}} for c in CONDITIONS]
    counts.append({"model": "all", "condition": "all", **total})
    return Result(
        name="rejected_answers",
        question="How many answers were rejected for their form although the value was right?",
        tables={"runs.csv": (list(rows[0]), rows), "counts.csv": (list(counts[0]), counts)},
        notes=["The verdicts of the study are unchanged.", "Post hoc reading of the last submission of each run."],
    )
