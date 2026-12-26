"""How runs end when they do not end with an answer, and what the safeguards stopped.

Data: result subtype and evaluability of all runs (scores.csv); the number of stops by the provider's safeguards in the
result event (transcripts). A run belongs to the first kind that applies: stopped by the safeguards without an answer;
answered after such a stop; preregistered limit of 1800 s reached; turn limit reached; answer format never accepted.
Every other run answered. `case.csv` holds the times of the messages of one stopped run; no figure draws it.

Falsifier: the stops fall on wrong or harmful requests rather than on ordinary questions of the task set.
"""

from __future__ import annotations

import datetime
import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["KINDS", "run"]

KINDS = {
    "stopped": "stopped by the safeguards,\nno answer",
    "after stop": "stopped once by the\nsafeguards, answered",
    "format": "answer format\nnever accepted",
    "turns": "stopped at the\nturn limit",
    "time": "time limit of\n30 min reached",
}
CASE = "claude-sonnet-5-5/A/medium/S2-C-K5_undetermined-10-k1"


def _kind(row: dict, stops: int) -> str:
    """The first kind of `KINDS` that applies to a run, or "answered"."""
    if stops:
        return "stopped" if row["not_evaluable_reason"] else "after stop"
    if row["outcome"] == "timeout":
        return "time"
    if row["result_subtype"] == "error_max_turns":
        return "turns"
    return "format" if row["unparseable"] == "True" else "answered"


def _times(events: list[dict]) -> list[dict]:
    """Seconds after the first message: the end of each message of the model, and which of them was stopped."""
    out, first = [], None
    for k, e in enumerate(events):
        if e.get("type") != "assistant" or not e.get("timestamp"):
            continue
        at = datetime.datetime.fromisoformat(e["timestamp"])
        first = first or at
        after = events[k + 1].get("subtype") if k + 1 < len(events) else None
        what = {"informational": "first stop", "model_refusal_no_fallback": "second stop"}.get(after)
        if what or not out:
            out.append({"run_id": CASE, "seconds": (at - first).total_seconds(), "what": what or "first message"})
    return out


def run(study: Study2) -> Result:
    n, runs, case = Counter(), [], []
    for r in study.rows:
        tr = study.transcript(r)
        kind = _kind(r, (tr.result or {}).get("safety_stops") or 0)
        ok = r["correct"] == "True"
        n[r["condition"], kind, ok] += 1
        if kind != "answered":
            runs.append(
                {
                    "condition": r["condition"],
                    "kind": kind,
                    "model": r["model"],
                    "task_id": r["task_id"],
                    "k_index": r["k_index"],
                    "right": ok,
                }
            )
        if r["run_id"] == CASE:
            case = _times(tr.events)
    counts = [
        {"condition": c, "kind": k, "n_runs": n[c, k, True] + n[c, k, False], "n_right": n[c, k, True]}
        for c in CONDITIONS
        for k in (*KINDS, "answered")
    ]
    return Result(
        name="how_runs_end",
        question="How do runs end that do not simply answer?",
        tables={
            "counts.csv": (list(counts[0]), counts),
            "runs.csv": (list(runs[0]), runs),
            "case.csv": (list(case[0]), case),
        },
        figure=figure,
        draws=["runs.csv", "counts.csv"],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    note, label, panel, ink = theme.TEXT["note"], theme.TEXT["label"], theme.TEXT["panel"], theme.COLOR["ink"]
    fig, ax = theme.figure("double", 78)
    columns, step, high, order = 10, 13.5, 3.1, list(theme.MODELS)
    n = {(r["condition"], r["kind"]): r["n_runs"] for r in tables["counts.csv"]}
    plate = {"facecolor": theme.COLOR["paper"], "edgecolor": "none", "pad": 0.4}  # keeps a letter clear of the hatch
    for i, k in enumerate(KINDS):
        ax.text(-0.5, high * i + 0.9, KINDS[k], ha="right", va="center", fontsize=label)
        for j, c in enumerate(CONDITIONS):
            mine = sorted(
                (r for r in tables["runs.csv"] if (r["condition"], r["kind"]) == (c, k)),
                key=lambda r: (order.index(r["model"]), not r["right"]),
            )
            for m, r in enumerate(mine):
                x, y = step * j + m % columns, high * i + m // columns
                ax.add_patch(square(x, y, "right" if r["right"] else "none" if k != "after stop" else "wrong"))
                ax.text(
                    x + 0.44,
                    y + 0.46,
                    theme.MODELS[r["model"]]["label"][0],
                    ha="center",
                    va="center",
                    fontsize=note,
                    bbox=None if k == "after stop" else plate,
                )
            ax.text(step * j + min(len(mine), columns) + 0.3, high * i + 0.46, len(mine), va="center", fontsize=panel,
                    fontweight="bold")
    for j, c in enumerate(CONDITIONS):
        name = {"A": "No tools", "B": "Shell", "C": "MCP server"}[c]
        runs = sum(r["n_runs"] for r in tables["counts.csv"] if r["condition"] == c)
        ax.text(step * j, -0.7, f"{name}: {sum(n[c, k] for k in KINDS)} of {runs} runs", fontsize=panel, va="bottom")
    ax.set(xlim=(-8, 3 * step - 1.5), ylim=(high * len(KINDS) - 0.8, -2), aspect="equal")
    ax.axis("off")
    shown = [Rectangle((0, 0), 1, 1, **theme.area(theme.OUTCOMES[k])) for k in ("right", "wrong", "none")]
    shown += [
        ax.plot([], [], ls="none", marker=f"${t['label'][0]}$", ms=4, color=ink, mew=0, label=t["label"])[0]
        for t in theme.MODELS.values()
    ]
    fig.legend(handles=shown, loc="outside lower center", ncols=9, frameon=False, fontsize=note, columnspacing=1.5)
    card = theme.Card(
        "How do runs end that do not simply answer?",
        "one square per run, by kind of ending and condition",
        (
            ("percentages", "small shares look alike"),
            ("pie chart", "one slice covers the rest"),
        ),
    )
    return theme.finish(fig, folder, "how_runs_end", card)
