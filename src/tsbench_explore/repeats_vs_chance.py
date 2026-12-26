"""Are the tasks equally hard for a model? Three repeats against what equally hard tasks would give.

Data: verdicts of all runs (scores.csv). Computation: tasks by number of right repeats (0 to 3) per condition, against
the expected number if every task were equally hard: each repeat of a model and condition is right with the same
probability, its share right. Any spread in difficulty between the tasks gives fewer changing tasks than that, so the
comparison shows such a spread. It does not show that a model is consistently correct on a given task.
`by_model.csv` holds the same per model, before the sum over the models.

Falsifier: the observed numbers agree with the expected ones.
"""

from __future__ import annotations

import math
import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["by_model", "expected", "run"]


def expected(p: float, n_tasks: int) -> list[float]:
    """Tasks with 0, 1, 2, 3 right repeats when each repeat is right with probability p."""
    return [n_tasks * math.comb(3, k) * p**k * (1 - p) ** (3 - k) for k in range(4)]


def by_model(right: dict[tuple[str, str], list[int]]) -> list[dict]:
    """Tasks by number of right repeats per condition and model, observed and expected.

    Args:
        right (dict[tuple[str, str], list[int]]): for each condition and model the right repeats (0 to 3) of each task.

    Returns:
        list[dict]: four rows per key, in the order given, with `n_right_repeats`, `n_tasks` and `n_expected`.
    """
    out = []
    for (c, m), tasks in right.items():
        chance = expected(sum(tasks) / (3 * len(tasks)), len(tasks))
        out += [
            {"condition": c, "model": m, "n_right_repeats": k, "n_tasks": tasks.count(k), "n_expected": chance[k]}
            for k in range(4)
        ]
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    n = Counter((r["model"], r["condition"], r["task_id"]) for r in study.rows if r["correct"] == "True")
    tasks = sorted({r["task_id"] for r in study.rows})
    rows = []
    for c in CONDITIONS:
        seen, chance = Counter(), [0.0] * 4
        for m in theme.MODELS:
            right = [n[m, c, t] for t in tasks]
            seen.update(right)
            chance = [a + b for a, b in zip(chance, expected(sum(right) / (3 * len(tasks)), len(tasks)), strict=True)]
        rows += [{"condition": c, "n_right_repeats": k, "n_tasks": seen[k], "n_expected": chance[k]} for k in range(4)]
    per_model = by_model({(c, m): [n[m, c, t] for t in tasks] for c in CONDITIONS for m in theme.MODELS})
    return Result(
        name="repeats_vs_chance",
        question="Do repeat runs of a model on one task agree more often than if all tasks were equally hard?",
        tables={"repeats.csv": (list(rows[0]), rows), "by_model.csv": (list(per_model[0]), per_model)},
        figure=figure,
        draws=["by_model.csv"],
        notes=["318 pairs of a model and a task per condition."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    cells = {
        (c, m): [r for r in tables["by_model.csv"] if (r["condition"], r["model"]) == (c, m)]
        for c in CONDITIONS
        for m in theme.MODELS
    }
    n_tasks = sum(r["n_tasks"] for r in cells[CONDITIONS[0], next(iter(theme.MODELS))])
    fig, axs = theme.figure("double", 112, len(CONDITIONS), len(theme.MODELS), sharex=True, sharey=True)
    for row, c in zip(axs, CONDITIONS, strict=True):
        for ax, (m, token) in zip(row, theme.MODELS.items(), strict=True):
            _repeats(ax, cells[c, m], theme.CONDITIONS[c])
            if c == CONDITIONS[0]:
                ax.set_title(token["label"], fontsize=theme.TEXT["panel"])
        row[0].set_ylabel({"A": "No tools", "B": "Shell", "C": "MCP server"}[c] + f"\ntasks (of {n_tasks})")
    fig.supxlabel("Correct repeats of a task, out of three", y=0.045, va="bottom", fontsize=theme.TEXT["label"])
    fig.get_layout_engine().set(rect=(0, 0.08, 1, 0.92))  # the strip below holds the legend
    at = axs[0, 0]
    handles = [
        at.plot([], [], ls="none", **theme.mark(t) | {"label": f"observed, {t['label'].split(maxsplit=1)[1]}"})[0]
        for t in theme.CONDITIONS.values()
    ]
    handles += at.plot(
        [], [], "_", color=theme.COLOR["ink"], ms=9, mew=theme.LINE["strong"], label="if all tasks were equally hard"
    )
    fig.legend(handles=handles, loc="lower center", ncols=4, frameon=False, fontsize=theme.TEXT["note"])
    card = theme.Card(
        "Do repeat runs of a model on one task agree more often than if all tasks were equally hard?",
        "observed counts against those of equally hard tasks, one panel per model and condition",
        (
            ("agreement statistic", "one number without a picture of chance"),
            ("stacked bars", "the comparison with chance needs a second bar"),
        ),
    )
    return theme.finish(fig, folder, "repeats_vs_chance", card)


def _repeats(ax, rows: list[dict], token: dict) -> None:
    """One panel: observed counts as marks with numbers, expected counts as black bars.

    Args:
        ax: the axes of the panel.
        rows (list[dict]): the four rows of `by_model.csv` of one model and condition.
        token (dict): the token of the condition.
    """
    from tsbench_explore import theme

    for r in rows:
        k, seen, chance = r["n_right_repeats"], r["n_tasks"], r["n_expected"]
        ax.plot([k, k], [chance, seen], color=theme.COLOR["rule"], lw=theme.LINE["thin"], zorder=1)
        ax.plot(k, chance, "_", color=theme.COLOR["ink"], ms=9, mew=theme.LINE["strong"], zorder=2)
        ax.plot(k, seen, ls="none", zorder=3, **theme.mark(token) | {"label": "_"})
        up = seen >= chance
        ax.annotate(
            str(seen),
            (k, seen),
            (0, 4 if up else -4),
            textcoords="offset points",
            ha="center",
            va="bottom" if up else "top",
            fontsize=theme.TEXT["note"],
        )
    ax.set(xlim=(-0.6, 3.6), ylim=(-9, 62))
    ax.set_xticks(range(4))
    ax.set_yticks([0, 25, 50])
    ax.minorticks_off()
    ax.tick_params(axis="x", which="both", length=0)
