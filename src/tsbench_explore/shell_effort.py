"""Share right by the number of shell calls, per model.

Data: number of shell calls and verdict of the runs of condition B (scores.csv). Computation: share right per model and
group of calls; groups with fewer than five runs are in the table, not in the figure. The number of calls is the choice
of a run and depends on the task, so this is an association. `n_at_limit` counts the runs stopped by a limit; they count
as wrong.

Falsifier: the share right changes in the same direction in all models.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import Study2
from tsbench_explore.record import Result

__all__ = ["run"]

GROUPS = {"0": (0, 0), "1": (1, 1), "2-3": (2, 3), "4-7": (4, 7), "8-15": (8, 15), "16+": (16, 10**6)}
FEW = 5


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    rows = []
    for m in theme.MODELS:
        s = [
            (int(r["n_bash_calls"] or 0), r["correct"] == "True",
             r["outcome"] == "timeout" or r["result_subtype"] == "error_max_turns")
            for r in study.rows
            if (r["model"], r["condition"]) == (m, "B")
        ]
        for g, (low, high) in GROUPS.items():
            hit = [ok for n, ok, _limit in s if low <= n <= high]
            rows.append(
                {
                    "model": m,
                    "calls": f"calls {g}",
                    "n_runs": len(hit),
                    "n_right": sum(hit),
                    "share_right": sum(hit) / len(hit) if hit else None,
                    "n_at_limit": sum(limit for n, _ok, limit in s if low <= n <= high),
                }
            )
    return Result(
        name="shell_effort",
        question="Does more work in the shell pay off?",
        tables={"effort.csv": (list(rows[0]), rows)},
        figure=figure,
        draws=["effort.csv"],
        notes=["Association, not cause: the number of calls depends on the task."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    fig, axs = theme.figure("double", 95, 2, 3, sharex=True, sharey=True)
    names = [f"calls {g}" for g in GROUPS]
    for ax, (m, token) in zip(axs.ravel(), theme.MODELS.items(), strict=True):
        mine = [r for r in tables["effort.csv"] if r["model"] == m]
        shown = [r for r in mine if r["n_runs"] >= FEW]
        ax.plot(
            [names.index(r["calls"]) for r in shown],
            [r["share_right"] for r in shown],
            color=token["color"],
            lw=theme.LINE["thin"],
            zorder=1,
        )
        for r in shown:
            x = names.index(r["calls"])
            ax.plot(
                x,
                r["share_right"],
                "o",
                ms=1.35 * r["n_runs"] ** 0.5,
                color=token["color"],
                mec=theme.COLOR["paper"],
                mew=theme.LINE["thin"],
                zorder=2,
            )
            up = r["share_right"] < 0.75
            ax.annotate(
                r["n_runs"],
                (x, r["share_right"]),
                (0, (0.7 * r["n_runs"] ** 0.5 + 2) * (1 if up else -1)),
                textcoords="offset points",
                ha="center",
                va="bottom" if up else "top",
                fontsize=theme.TEXT["note"],
            )
        ax.set_title(token["label"], fontsize=theme.TEXT["panel"])
        ax.set(xlim=(-0.5, 5.5), ylim=(-0.08, 1.08), yticks=[0, 0.5, 1])
        ax.set_xticks(range(6), [g.replace("-", "\u2013") for g in GROUPS])
        ax.tick_params(axis="x", which="both", length=0)
    fig.supylabel("Share of correct runs", fontsize=theme.TEXT["label"])
    fig.supxlabel("Shell calls in the run", fontsize=theme.TEXT["label"])
    card = theme.Card(
        "Does more work in the shell pay off?",
        "share right over the number of calls, one panel per model",
        (
            ("one regression line", "assumes one direction for all models"),
            ("scatter of runs", "right and wrong are only two values"),
        ),
    )
    return theme.finish(fig, folder, "shell_effort", card)
