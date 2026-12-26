"""The share of runs that is correct within a given number of output tokens.

Data: output tokens and verdicts of all runs (scores.csv). Computation: for each budget N, the share of all runs of a
model and condition that were right and wrote at most N tokens. The runs were not stopped at N; the curve says how many
right answers were finished by then.

Falsifier: at equal budgets the curves of the server lie below those without tools.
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
            s = [r for r in study.rows if (r["model"], r["condition"]) == (m, c)]
            right = sorted(float(r["output_tokens"]) for r in s if r["correct"] == "True" and r["output_tokens"])
            rows += [
                {"model": m, "condition": c, "written": x, "share_right_so_far": (k + 1) / len(s)}
                for k, x in enumerate(right)
            ]
    at = [
        {
            "model": m,
            "condition": c,
            "budget": b,
            "share_right": max(
                [r["share_right_so_far"] for r in rows if (r["model"], r["condition"]) == (m, c) and r["written"] <= b],
                default=0.0,
            ),
        }
        for m in theme.MODELS
        for c in CONDITIONS
        for b in (2000, 5000, 20000)
    ]
    return Result(
        name="writing_budget",
        question="What share of the runs is correct within a given number of output tokens?",
        tables={"curves.csv": (list(rows[0]), rows), "at_budget.csv": (list(at[0]), at)},
        figure=figure,
        draws=["curves.csv"],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    budget = 5000
    fig, axs = theme.figure("double", 72, 1, 3, sharex=True, sharey=True)
    for ax, c in zip(axs, CONDITIONS, strict=True):
        ax.axvline(budget, color=theme.COLOR["rule"], lw=theme.LINE["thin"], ls=(0, (3, 2)))
        for m, token in theme.MODELS.items():
            pts = [r for r in tables["curves.csv"] if (r["model"], r["condition"]) == (m, c)]
            x = [r["written"] for r in pts]
            y = [r["share_right_so_far"] for r in pts]
            ax.step(
                [300, *x, 6e5],
                [0, *y, y[-1]],
                where="post",
                color=token["color"],
                label=token["label"],
                lw=theme.LINE["data"],
            )
        ax.set_title({"A": "No tools", "B": "Shell", "C": "MCP server"}[c], fontsize=theme.TEXT["panel"])
        ax.set(xscale="log", xlim=(400, 6e5), ylim=(0, 1))
        ax.set_xticks([1000, 10000, 100000], ["1k", "10k", "100k"])
    axs[0].text(
        0.92 * budget,
        0.97,
        f"{budget // 1000}k",
        ha="right",
        va="top",
        fontsize=theme.TEXT["note"],
        color=theme.COLOR["muted"],
    )
    axs[0].set_ylabel("Share of correct runs by then")
    axs[1].set_xlabel("Tokens written (thinking included, log scale)")
    fig.legend(
        *axs[0].get_legend_handles_labels(),
        loc="outside lower center",
        ncols=6,
        frameon=False,
        fontsize=theme.TEXT["label"],
    )
    card = theme.Card(
        "What share of the runs is correct within a given number of output tokens?",
        "rising curves of finished right answers over the tokens",
        (
            ("box plots of tokens", "say nothing about right answers"),
            ("bars at one number of tokens", "its choice would decide the result"),
        ),
    )
    return theme.finish(fig, folder, "writing_budget", card)
