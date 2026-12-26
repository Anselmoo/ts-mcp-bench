"""What a right answer costs in written tokens.

Data: output tokens (thinking included) and verdicts of all runs with a token count (scores.csv). Computation: mean
output tokens per run, share right, and their ratio, the tokens written per right answer. A token is another unit in
every model; only conditions of one model compare. The runs without a count reached the time limit of 30 minutes. They
are wrong and long, so a cell with many of them (Qwen with the shell) looks cheaper than it is.

Falsifier: tokens per right answer do not fall from A to C.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["run"]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    rows = []
    for m in theme.MODELS:
        for c in CONDITIONS:
            every = [r for r in study.rows if (r["model"], r["condition"]) == (m, c)]
            s = [r for r in every if r["output_tokens"]]
            written, right = sum(float(r["output_tokens"]) for r in s), sum(r["correct"] == "True" for r in s)
            rows.append(
                {
                    "model": m,
                    "condition": c,
                    "n_runs": len(s),
                    "n_right": right,
                    "n_without_count": len(every) - len(s),
                    "mean_written": written / len(s),
                    "share_right": right / len(s),
                    "written_per_right": written / right,
                }
            )
    return Result(
        name="cost_of_right",
        question="What does a right answer cost in tokens?",
        tables={"cost.csv": (list(rows[0]), rows)},
        figure=figure,
        draws=["cost.csv"],
        notes=["Wrong runs count as cost too.",
               "The runs without a token count reached the time limit."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    import numpy as np

    from tsbench_explore import theme
    from tsbench_explore.shapes import condition_paths

    rows, levels = tables["cost.csv"], (3000, 10000, 30000, 100000)
    fig, ax = theme.figure("double", 88)
    y = np.linspace(0.05, 1, 100)
    for per in levels:
        ax.plot(per * y, y, color=theme.COLOR["grid"], lw=theme.LINE["thin"], zorder=0)
        ax.text(
            per,
            1.005,
            f"{per // 1000}k",
            fontsize=theme.TEXT["note"],
            color=theme.COLOR["muted"],
            ha="center",
            va="bottom",
        )
    handles = condition_paths(ax, rows, "mean_written", "share_right")
    ax.set(
        xscale="log",
        xlim=(1500, 200000),
        ylim=(0, 1),
        xlabel="Tokens written per run (mean, thinking included, log scale)",
        ylabel="Share of correct runs",
    )
    ax.set_xticks([2000, 5000, 10000, 20000, 50000, 100000], ["2k", "5k", "10k", "20k", "50k", "100k"])
    ax.minorticks_off()
    fig.legend(handles=handles, loc="outside lower center", ncols=6, frameon=False, fontsize=theme.TEXT["label"])
    card = theme.Card(
        "What does a right answer cost in tokens?",
        "share right against tokens with lines of equal cost per right answer",
        (
            ("bars of tokens", "hide whether the answers were right"),
            ("bars of tokens per right answer", "hide which of the two parts changed"),
        ),
    )
    return theme.finish(fig, folder, "cost_of_right", card)
