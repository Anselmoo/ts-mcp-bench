"""The profile of each model over the six kinds of tasks.

Data: verdicts of all runs (scores.csv). Computation: share right per model, condition and class of the task set. The
classes hold 7 to 10 tasks, so one task moves a corner by up to 14 points divided over three repeats. `k5_02.csv`
repeats the class K5 with K5-02 left out, a d9 task outside the range of the server (d2 to d8).

Falsifier: the shapes of the three conditions differ only in size, not in form.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["CLASSES", "run"]

NOT_COVERED = "S2-C-K5_undetermined-02"  # d9

CLASSES = {
    "K1_anchor": "simple spectra",
    "K2_literature": "literature\nspectra",
    "K3_fullspectrum": "full\nspectrum",
    "K4_crossover_freeC": "crossover,\nRacah $C$ free",
    "K5_undetermined": "not enough\ndata",
    "K6_uncertainty_series": "uncertainty\nor series",
}


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    rows = []
    for m in theme.MODELS:
        for c in CONDITIONS:
            for k in CLASSES:
                s = [
                    r["correct"] == "True" for r in study.rows if (r["model"], r["condition"], r["class"]) == (m, c, k)
                ]
                rows.append(
                    {
                        "model": m,
                        "condition": c,
                        "class": k,
                        "n_runs": len(s),
                        "n_right": sum(s),
                        "share_right": sum(s) / len(s),
                    }
                )
    left = [
        {"model": m, **{f"n_right_{c}": sum(r["correct"] == "True" for r in s if r["condition"] == c) for c in
        CONDITIONS},
         "n_runs": len(s) // len(CONDITIONS)}
        for m in theme.MODELS
        for s in [[r for r in study.rows if (r["model"], r["class"]) == (m, "K5_undetermined")
                   and r["task_id"] != NOT_COVERED]]
    ]
    rejected = [r for r in study.rows if r["class"] == "K6_uncertainty_series" and r["unparseable"] == "True"
                and r["result_subtype"] != "error_max_turns"]
    gemma = [{"model": m, "n_rejected": sum(r["model"] == m for r in rejected)} for m in theme.MODELS]
    return Result(
        name="class_radar",
        question="On which kinds of tasks does each tool help which model?",
        tables={"profiles.csv": (list(rows[0]), rows), "k5_02.csv": (list(left[0]), left),
                "rejected.csv": (list(gemma[0]), gemma)},
        figure=figure,
        draws=["profiles.csv"],
        notes=["Classes as in the column `class` of scores.csv."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    import numpy as np

    from tsbench_explore import theme

    fig, axs = theme.figure("double", 118, 2, 3, subplot_kw={"projection": "polar"})
    angle = np.linspace(0, 2 * np.pi, len(CLASSES), endpoint=False)
    get = {(r["model"], r["condition"], r["class"]): r["share_right"] for r in tables["profiles.csv"]}
    for ax, (m, token) in zip(axs.ravel(), theme.MODELS.items(), strict=True):
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)
        for c in CONDITIONS:
            y = [get[m, c, k] for k in CLASSES]
            style = theme.mark(theme.CONDITIONS[c])
            ax.plot([*angle, 0], [*y, y[0]], **style | {"markersize": 3}, clip_on=False, zorder=3)
        ax.set_title(token["label"], fontsize=theme.TEXT["panel"], pad=10)
        ax.set_xticks(angle, CLASSES.values(), fontsize=theme.TEXT["note"])
        for t, side in zip(ax.get_xticklabels(), ("center", "left", "left", "center", "right", "right"), strict=True):
            t.set_ha(side)
        ax.tick_params(axis="x", pad=1)
        ax.set(ylim=(0, 1))
        ax.set_yticks([0.5, 1], ["50 %", ""], fontsize=theme.TEXT["note"], color=theme.COLOR["muted"])
        ax.grid(color=theme.COLOR["grid"], lw=theme.LINE["thin"])
        ax.spines["polar"].set(color=theme.COLOR["grid"], linewidth=theme.LINE["thin"])
    fig.legend(
        *axs[0, 0].get_legend_handles_labels(),
        loc="outside lower center",
        ncols=3,
        frameon=False,
        fontsize=theme.TEXT["label"],
    )
    card = theme.Card(
        "On which kinds of tasks does each tool help which model?",
        "one radar per model with the six kinds of tasks as spokes",
        (
            ("108 bars", "no profile to recognize"),
            ("heat map", "the gain needs two cells to be compared"),
        ),
    )
    return theme.finish(fig, folder, "class_radar", card)
