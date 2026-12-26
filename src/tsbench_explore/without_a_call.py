"""When the models leave the server alone, and whether that is wise.

Data: runs of condition C with and without a call to a server tool (scores.csv, transcripts) and the runs of the same
model on the same task without tools. Computation: number and share right per model and class of task; `n_offered`
counts all runs of the cell, with and without a call. `split.csv` compares both groups over all tasks and without K5-02.

The server cannot answer K5-02 (d9; its range is d2 to d8). The models choose which tasks they skip, so neither
comparison shows what skipping does.

Falsifier: runs that skip the server are right less often than the same models on the same tasks without tools, also
without K5-02.
"""

from __future__ import annotations

import pathlib
from collections import Counter

from tsbench_explore.class_radar import CLASSES
from tsbench_explore.data import Study2
from tsbench_explore.record import Result
from tsbench_explore.tool_circle import PREFIX

__all__ = ["run", "split"]

NOT_COVERED = "S2-C-K5_undetermined-02"  # d9


def split(runs: list[dict], alone: dict[tuple[str, str], float], left_out: str) -> list[dict]:
    """Runs with and without a call, over all tasks and without one of them.

    Args:
        runs (list[dict]): runs offered the server, with `model`, `task_id`, `called` and `right`.
        alone (dict[tuple[str, str], float]): share right without tools per model and task.
        left_out (str): the task that the second pair of rows leaves out.

    Returns:
        list[dict]: rows with `tasks`, `called`, `n_runs`, `n_right`, `share_right` and `share_right_without_tools`,
        the mean of `alone` over the runs of the row.
    """
    out = []
    for name, rows in (("all", runs), (f"without {left_out}", [r for r in runs if r["task_id"] != left_out])):
        for called in (False, True):
            s = [r for r in rows if r["called"] == called]
            out.append({"tasks": name, "called": called, "n_runs": len(s), "n_right": sum(r["right"] for r in s),
                        "share_right": sum(r["right"] for r in s) / len(s),
                        "share_right_without_tools": sum(alone[r["model"], r["task_id"]] for r in s) / len(s)})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    n, ok, tasks, offered = Counter(), Counter(), Counter(), []
    for r in study.rows:
        if r["condition"] != "C":
            continue
        called = any(u["name"].startswith(PREFIX) for u in study.transcript(r).tool_uses)
        offered.append(
            {"model": r["model"], "task_id": r["task_id"], "called": called, "right": r["correct"] == "True"}
        )
        if not called:
            n[r["model"], r["class"]] += 1
            ok[r["model"], r["class"]] += r["correct"] == "True"
            tasks[r["model"], r["task_id"]] += 1
    alone = {
        (r["model"], r["task_id"], r["k_index"]): r["correct"] == "True" for r in study.rows if r["condition"] == "A"
    }
    cells = [
        {
            "model": m,
            "class": k,
            "n_runs": n[m, k],
            "n_right": ok[m, k],
            "share_right": ok[m, k] / n[m, k] if n[m, k] else None,
            "n_offered": sum((r["model"], r["class"], r["condition"]) == (m, k, "C") for r in study.rows),
        }
        for m in theme.MODELS
        for k in CLASSES
    ]
    same = sum(v * sum(alone[m, t, k] for k in "123") / 3 for (m, t), v in tasks.items())
    total = sum(n.values())
    summary = [
        {
            "n_runs": total,
            "n_right": sum(ok.values()),
            "share_right": sum(ok.values()) / total,
            "share_right_without_tools": same / total,
            "n_not_enough_data": sum(v for (m, k), v in n.items() if k == "K5_undetermined"),
        }
    ]
    share = {(m, t): sum(alone[m, t, k] for k in "123") / 3 for m, t, _k in alone}
    pairs = split(offered, share, NOT_COVERED)
    return Result(
        name="without_a_call",
        question="When do the models leave the server alone, and is that wise?",
        tables={"cells.csv": (list(cells[0]), cells), "summary.csv": (list(summary[0]), summary),
                "split.csv": (list(pairs[0]), pairs)},
        figure=figure,
        draws=["cells.csv"],
        notes=["The comparison weights the runs without tools like the runs that skipped the server."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.cm import ScalarMappable

    from tsbench_explore import theme

    fig, ax = theme.figure("double", 88)
    cmap, norm = theme.share_map()
    models, classes = list(theme.MODELS), list(CLASSES)
    for r in tables["cells.csv"]:
        x, y = classes.index(r["class"]), models.index(r["model"])
        if not r["n_runs"]:
            ax.plot(x, y, ".", color=theme.COLOR["rule"], ms=2)
            continue
        ax.plot(
            x,
            y,
            "o",
            ms=5.2 * r["n_runs"] ** 0.5,
            color=cmap(norm(r["share_right"])),
            mec=theme.COLOR["rule"],
            mew=theme.LINE["thin"],
        )
        ax.annotate(
            f"{r['n_runs']} of {r['n_offered']}",
            (x, y),
            (2.8 * r["n_runs"] ** 0.5 + 3, 0),
            textcoords="offset points",
            va="center",
            fontsize=theme.TEXT["label"],
        )
    ax.set(xlim=(-0.5, 5.5), ylim=(5.5, -0.6))
    ax.set_xticks(range(6), CLASSES.values(), fontsize=theme.TEXT["label"])
    ax.set_yticks(range(6), [theme.MODELS[m]["label"] for m in models], fontsize=theme.TEXT["label"])
    ax.minorticks_off()
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    ax.set_title("Runs that had the server and did not call it", fontsize=theme.TEXT["panel"])
    bar = fig.colorbar(ScalarMappable(norm, cmap), ax=ax, orientation="horizontal", shrink=0.4, aspect=28)
    bar.set_ticks([0, 0.5, 1], labels=["0", "50 %", "100 %"])
    bar.set_label("Share of correct runs", fontsize=theme.TEXT["note"])
    card = theme.Card(
        "When do the models leave the server alone, and is that wise?",
        "grid of models and task classes with the number of runs as area",
        (
            ("bars per model", "hide on which tasks it happens"),
            ("heat map", "a share of 2 runs looks like one of 32"),
        ),
    )
    return theme.finish(fig, folder, "without_a_call", card)
