"""Which model solves which task: right runs of three, for all 53 tasks, three conditions and six models.

Data: `correct` of every run (scores.csv), class and d count of each task (task records). Computation: right runs per
task, condition and model. Three runs give no share, so a cell is one of four counts, 0 to 3.

Falsifier: the cells with the server hold 1 or 2 right runs as often as 0 or 3.
"""

from __future__ import annotations

import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["cells", "run", "summary"]

REPEATS = 3


def cells(rows: list[dict], tasks: dict[str, dict], models: list[str]) -> list[dict]:
    """Right runs per task, condition and model.

    Args:
        rows (list[dict]): runs with `task_id`, `condition`, `model` and `correct` ("True" or "False").
        tasks (dict[str, dict]): task records by id with `class` and `d_count` (None for charge transfer).
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per cell, sorted by class and task id, a cell without a right run included.
    """
    n = Counter((r["task_id"], r["condition"], r["model"]) for r in rows if r["correct"] == "True")
    return [
        {
            "task_id": i,
            "label": f"{i[5:7]}-{i[-2:]}",
            "class": tasks[i]["class"],
            "d": tasks[i]["d_count"],
            "condition": c,
            "model": m,
            "n_right": n[i, c, m],
        }
        for i in sorted(tasks, key=lambda i: (tasks[i]["class"], i))
        for c in CONDITIONS
        for m in models
    ]


def summary(rows: list[dict]) -> list[dict]:
    """Cells per condition by their count, and the tasks that no model solves.

    Args:
        rows (list[dict]): the result of `cells`.

    Returns:
        list[dict]: one row per condition with `n_cells`, `n_0` to `n_3`, `never_right` (tasks without any right run)
            and `never_three` (tasks that no model has right in all three runs), labels joined by "; ".
    """
    out = []
    for c in CONDITIONS:
        s = [r for r in rows if r["condition"] == c]
        best: dict[str, int] = {}
        for r in s:
            best[r["label"]] = max(best.get(r["label"], 0), r["n_right"])
        out.append(
            {
                "condition": c,
                "n_cells": len(s),
                **{f"n_{k}": sum(r["n_right"] == k for r in s) for k in range(REPEATS + 1)},
                "never_right": "; ".join(i for i, k in best.items() if k == 0),
                "never_three": "; ".join(i for i, k in best.items() if k < REPEATS),
            }
        )
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    rows = cells(study.rows, study.tasks(), list(theme.MODELS))
    counts = summary(rows)
    return Result(
        name="task_models",
        question="Which model solves which task?",
        tables={"cells.csv": (list(rows[0]), rows), "summary.csv": (list(counts[0]), counts)},
        figure=figure,
        draws=["cells.csv"],
        notes=["Three runs per cell: a count, not a share."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch, Rectangle

    from tsbench_explore import theme
    from tsbench_explore.class_radar import CLASSES

    note, label, panel, thin = (*(theme.TEXT[k] for k in ("note", "label", "panel")), theme.LINE["thin"])
    steps = [theme.SHARE[k] for k in (0, 2, 3, 5)]
    rows, models, block = tables["cells.csv"], list(theme.MODELS), len(theme.MODELS) + 0.6
    fig, ax = theme.figure("double", 222)
    at, y = {}, 0.0
    for name in dict.fromkeys(r["class"] for r in rows):
        ax.text(-2.4, y + 0.95, CLASSES[name].replace("\n", " "), va="bottom", fontsize=label, fontweight="bold")
        y += 1.15
        for r in rows:
            if r["class"] == name and r["task_id"] not in at:
                at[r["task_id"]] = y
                ax.text(-2.4, y + 0.5, r["label"], va="center", fontsize=note)
                shell = f"d$^{r['d']}$" if r["d"] else "not d$^n$"
                ax.text(-0.2, y + 0.5, shell, ha="right", va="center", fontsize=note)
                y += 1
        y += 0.25
    for r in rows:
        x = block * CONDITIONS.index(r["condition"]) + models.index(r["model"])
        ax.add_patch(Rectangle((x, at[r["task_id"]]), 1, 1, facecolor=steps[r["n_right"]],
                               edgecolor=theme.COLOR["rule"], linewidth=thin))
    for k, token in enumerate(theme.CONDITIONS.values()):
        ax.text(block * k + 3, -2.6, token["label"], ha="center", va="bottom", fontsize=panel)
        for j, m in enumerate(theme.MODELS.values()):
            ax.text(block * k + j + 0.5, 0.75, m["label"], ha="center", va="bottom", rotation=90, fontsize=note)
    ax.set(xlim=(-2.5, 3 * block - 0.5), ylim=(y, -3.6))
    ax.axis("off")
    key = [Patch(facecolor=c, edgecolor=theme.COLOR["rule"], linewidth=thin) for c in steps]
    fig.legend(key, [f"{k} of {REPEATS} runs correct" for k in range(REPEATS + 1)], loc="outside lower center",
               ncols=4, frameon=False, fontsize=note)
    card = theme.Card(
        "Which model solves which task?",
        "matrix of tasks and models, one block per condition, the count as one of four steps",
        (
            ("share per task over all models", "hides which model solves it"),
            ("table of 954 counts", "no pattern to see"),
        ),
    )
    return theme.finish(fig, folder, "task_models", card)
