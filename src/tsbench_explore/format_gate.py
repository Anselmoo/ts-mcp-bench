"""Right by value, wrong by form: what the answer format turned away.

Data: the last submission of every run without an accepted answer (transcripts), its text read as numbers and judged by
the frozen scorer (`rejected_answers.rejected`). The official verdict stays wrong.

Falsifier: the rejected submissions, read as numbers, are wrong as well.
"""

from __future__ import annotations

import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result
from tsbench_explore.rejected_answers import rejected

__all__ = ["run"]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, runs, case = study.tasks(), [], []
    for r in study.rows:
        if r["unparseable"] != "True":
            continue
        got = rejected(study, r, tasks[r["task_id"]])
        if not got or not got["n_submissions"]:
            continue
        ok = bool(got["answer"]) and got["score"]["correct"] is True
        runs.append(
            {
                "model": r["model"],
                "condition": r["condition"],
                "task_id": r["task_id"],
                "k_index": r["k_index"],
                "value_right": ok,
                "interval_task": tasks[r["task_id"]]["answer_schema"] == "interval_v3",
            }
        )
        if ok and not case and r["condition"] == "C" and isinstance(got["answer"]["Dq"], dict):
            case = [
                {
                    "model": r["model"],
                    "task_id": r["task_id"],
                    "k_index": r["k_index"],
                    "parameter": p,
                    "end": end,
                    "value": got["answer"][p][end],
                }
                for p in ("Dq", "B")
                for end in ("low", "high")
            ]
    n = Counter((r["model"], r["condition"], r["value_right"]) for r in runs)
    counts = [
        {"model": m, "condition": c, "n_rejected": n[m, c, True] + n[m, c, False], "n_value_right": n[m, c, True]}
        for m in (*theme.MODELS,)
        for c in CONDITIONS
    ]
    counts += [
        {
            "model": "all",
            "condition": c,
            "n_rejected": sum(r["n_rejected"] for r in counts if r["condition"] == c),
            "n_value_right": sum(r["n_value_right"] for r in counts if r["condition"] == c),
        }
        for c in CONDITIONS
    ]
    return Result(
        name="format_gate",
        question="What did the answer format turn away?",
        tables={
            "runs.csv": (list(runs[0]), runs),
            "counts.csv": (list(counts[0]), counts),
            "case.csv": (list(case[0]), case),
        },
        figure=figure,
        draws=["runs.csv", "counts.csv", "case.csv"],
        notes=["The official verdict of these runs is wrong and stays so."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    label, panel = theme.TEXT["label"], theme.TEXT["panel"]
    fig, (left, ax) = theme.figure("double", 64, 1, 2, width_ratios=[1, 2.1])
    case = tables["case.csv"]
    v = {(r["parameter"], r["end"]): f"{r['value']:.0f}" for r in case}
    for y, head, q in ((0.8, "sent, and rejected", '"'), (0.32, "same values, accepted form", "")):
        text = "\n".join(f'"{p}": {{"low": {q}{v[p, "low"]}{q}, "high": {q}{v[p, "high"]}{q}}}' for p in ("Dq", "B"))
        left.text(0.5, y + 0.1, head, ha="center", va="bottom", fontsize=label)
        left.text(
            0.5,
            y,
            text,
            ha="center",
            va="center",
            fontsize=label,
            linespacing=1.6,
            bbox={
                "facecolor": theme.COLOR["region"],
                "edgecolor": theme.COLOR["rule"],
                "linewidth": theme.LINE["thin"],
                "boxstyle": "round,pad=0.6",
            },
        )
    left.set(xlim=(0, 1), ylim=(0.1, 1))
    left.axis("off")
    left.set_title(f"One answer: {theme.MODELS[case[0]['model']]['label']} with the server", fontsize=panel)
    n = {r["condition"]: r for r in tables["counts.csv"] if r["model"] == "all"}
    rows, at = {}, 0.0
    for m in theme.MODELS:  # a row is as high as its longest list of squares
        rows[m] = at
        at += 1.5 + (max(r["n_rejected"] for r in tables["counts.csv"] if r["model"] == m) > 9)
    for j, c in enumerate(CONDITIONS):
        mine = sorted((r for r in tables["runs.csv"] if r["condition"] == c), key=lambda r: not r["value_right"])
        x = 14 * j
        for m, y in rows.items():
            own = [r for r in mine if r["model"] == m]
            for k, r in enumerate(own):
                ax.add_patch(square(x + k % 9, y + k // 9, "right" if r["value_right"] else "wrong"))
            count = f"{sum(r['value_right'] for r in own)} of {len(own)}" if own else "0"
            end = x + min(len(own), 9) + (0.3 if own else 0)
            ax.text(end, y + 0.44, count, va="center", fontsize=theme.TEXT["note"])
        name = {"A": "No tools", "B": "Shell", "C": "MCP server"}[c]
        ax.text(x, -0.8, f"{name}\n{n[c]['n_value_right']} of {n[c]['n_rejected']} correct", va="bottom",
                fontsize=label, linespacing=1.3)
    for m, y in rows.items():
        ax.text(-0.6, y + 0.44, theme.MODELS[m]["label"], ha="right", va="center", fontsize=label)
    ax.set(xlim=(-5.5, 41), ylim=(11.4, -4), aspect="equal")
    ax.axis("off")
    ax.set_title("Rejected answers by model, one square each", fontsize=panel)
    shown = [
        Rectangle((0, 0), 1, 1, **theme.area(theme.OUTCOMES[k]) | {"label": f"value {t}"})
        for k, t in (("right", "correct"), ("wrong", "wrong"))
    ]
    fig.legend(handles=shown, loc="outside lower center", ncols=2, frameon=False, fontsize=label)
    card = theme.Card(
        "What did the answer format turn away?",
        "one rejected answer in full beside one square per rejected run",
        (
            ("bars of shares", "hide the single run"),
            ("table", "does not show what was refused"),
        ),
    )
    return theme.finish(fig, folder, "format_gate", card)
