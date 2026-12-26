"""Does disagreement without tools tell on which tasks the server will pay?

Data: answers and verdicts on the 44 tested tasks without tools and with the server (scores.csv). Computation: each of
the three repeats without tools is left out once. The other two agree or differ (`links.differ`, tolerance of the task,
without the key). The gain is the share right of the three runs with the server minus the outcome of the repeat that was
left out. This repeat took no part in the comparison, so a pair that differs by bad luck does not raise the gain.

The unit is a task with one repeat left out, 132 per model; the interval draws whole tasks.

A lead, not a result: the extra gain is positive in four of six models.

Falsifier: on new tasks the gain is the same where the two repeats agree and where they differ.
"""

from __future__ import annotations

import pathlib
from statistics import fmean

from tsbench_explore.data import Study2
from tsbench_explore.links import FEW_PAIRS, NOTE, differ, tested, values
from tsbench_explore.record import Result

__all__ = ["extra_gain", "run", "third_repeat"]


def third_repeat(runs: list[dict], tasks: dict[str, dict]) -> list[dict]:
    """One row per model, task and repeat that is left out.

    Args:
        runs (list[dict]): runs of conditions A and C with `model`, `condition`, `task_id`, `k_index`, `right`,
        `values`. tasks (dict[str, dict]): the task records by id.

    Returns:
        list[dict]: `others_differ`, whether the two other repeats without tools differ; `right_A` of the repeat left
        out; `right_C`, the share right with the server.
    """
    cells: dict[tuple, dict[str, list[dict]]] = {}
    for r in runs:
        cells.setdefault((r["model"], r["task_id"]), {}).setdefault(r["condition"], []).append(r)
    out = []
    for (m, t), cell in cells.items():
        for k, left in enumerate(cell["A"]):
            a, b = (r for j, r in enumerate(cell["A"]) if j != k)
            out.append({"model": m, "task_id": t, "k_index": left["k_index"],
                        "others_differ": differ(a["values"], b["values"], tasks[t]), "right_A": left["right"],
                        "right_C": fmean(r["right"] for r in cell["C"])})
    return out


def extra_gain(rows: list[dict], n_draws: int = 2000) -> dict:
    """Gain where the two repeats differ minus gain where they agree, for one model.

    Args:
        rows (list[dict]): rows of `third_repeat` of one model.
        n_draws (int): bootstrap draws over tasks, with a fixed seed.

    Returns:
        dict: `extra_gain` and the limits of its 95 % interval, in points.
    """
    import numpy as np

    tasks = sorted({r["task_id"] for r in rows})
    total, n = np.zeros((2, len(tasks))), np.zeros((2, len(tasks)))
    for r in rows:
        at = int(r["others_differ"]), tasks.index(r["task_id"])
        total[at] += r["right_C"] - r["right_A"]
        n[at] += 1
    rng = np.random.default_rng(1)
    weight = np.array([np.ones(len(tasks))] + [np.bincount(rng.integers(0, len(tasks), len(tasks)),
                                                           minlength=len(tasks)) for _ in range(n_draws)]).T
    size = n @ weight
    keep = (size > 0).all(axis=0)
    agree, apart = (total @ weight)[:, keep] / size[:, keep]
    gain = 100 * (apart - agree)
    low, high = np.percentile(gain[1:], [2.5, 97.5])
    return {"extra_gain": float(gain[0]), "ci_low": float(low), "ci_high": float(high)}


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, models = study.tasks(), list(theme.MODELS)
    rows = third_repeat([{k: r[k] for k in ("model", "condition", "task_id", "k_index")}
                         | {"right": r["correct"] == "True", "values": values(r, tasks[r["task_id"]])}
                         for r in study.rows if r["condition"] in "AC" and tested(r)], tasks)
    groups = [{"model": m, "others_differ": d, "n_units": len(s), "n_tasks": len({r["task_id"] for r in s}),
               "share_right_A": fmean(r["right_A"] for r in s), "share_right_C": fmean(r["right_C"] for r in s)}
              for m in models for d in (False, True)
              for s in [[r for r in rows if (r["model"], r["others_differ"]) == (m, d)]]]
    extra = [{"model": m} | extra_gain([r for r in rows if r["model"] == m]) for m in models]
    tables = {"groups.csv": groups, "extra.csv": extra, "units.csv": rows}
    return Result(
        name="when_it_pays",
        question="Does disagreement without tools tell where the server will pay?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure, draws=["groups.csv", "extra.csv"],
        notes=[NOTE],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    note, label = theme.TEXT["note"], theme.TEXT["label"]
    group = {(r["model"], r["others_differ"]): r for r in tables["groups.csv"]}
    extra = {r["model"]: r for r in tables["extra.csv"]}
    fig, axs = theme.figure("double", 104, 2, 3, sharex=True, sharey=True)
    for ax, (m, token) in zip(axs.ravel(), theme.MODELS.items(), strict=True):
        ends = {d: [100 * group[m, d][f"share_right_{c}"] for c in "AC"] for d in (False, True)}
        for d, line in ((False, (0, (3, 2))), (True, "-")):
            few = group[m, d]["n_units"] < FEW_PAIRS
            ax.plot([0, 1], ends[d], ls=line, color=token["color"], lw=theme.LINE["thin" if few else "strong"],
                zorder=2)
            ax.plot([0, 1], ends[d], ls="none", **theme.mark(token) | {"label": "_"}, zorder=3, clip_on=False)
            up = ends[d][0] >= ends[not d][0]
            ax.annotate(f"{'differ' if d else 'agree'} ({group[m, d]['n_units']})", (0, ends[d][0]),
                        (-5, 3 if up else -3), textcoords="offset points", ha="right", va="bottom" if up else "top",
                        fontsize=note)
        e = extra[m]
        gain = f"extra gain {e['extra_gain']:+.0f}\n[{e['ci_low']:.0f}, {e['ci_high']:.0f}]"
        ax.text(0.98, -3, gain.replace("-", "−"), ha="right", va="bottom", fontsize=note, linespacing=1.2)
        ax.set_title(token["label"], fontsize=theme.TEXT["panel"])
        ax.set(xlim=(-0.62, 1.1), ylim=(-7, 104), yticks=[0, 25, 50, 75, 100])
        ax.set_xticks([0, 1], ["no tools", "server"], fontsize=label)
        ax.minorticks_off()
        ax.tick_params(axis="x", length=0)
    fig.supylabel("Correct runs (%)", fontsize=label)
    handles = [axs[0, 0].plot([], [], ls=x, color=theme.COLOR["ink"], lw=theme.LINE["strong"])[0]
               for x in ((0, (3, 2)), "-")]
    fig.legend(handles, ["two repeats without tools agree", "they differ"], loc="outside lower center", ncols=2,
               frameon=False, fontsize=note)
    card = theme.Card(
        "Does disagreement without tools tell where the server will pay?",
        "two slopes per model from no tools to the server, repeats that agree and repeats that differ",
        (
            ("tokens without tools against the gain", "points coincide on few levels"),
            ("bars of rank correlations", "the reader cannot see runs right"),
        ),
    )
    return theme.finish(fig, folder, "when_it_pays", card)
