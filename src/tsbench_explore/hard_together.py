"""Do the models fail on the same tasks, more often than their failure rates alone would bring about?

Data: verdicts of all runs (scores.csv). A model fails a task with two or three wrong repeats. Computation: for each
pair of models the tasks failed by both, the number expected if the failures of the two were spread independently (a b /
53), and the difference between the two, in tasks. The figure draws this difference.

`excess` divides the difference by the largest possible one. It is in the tables only: for a model with few failures the
largest possible difference is small, so 3 shared failures at 2.6 expected already count as 1.

Falsifier: the difference is about 0 for most pairs.
"""

from __future__ import annotations

import itertools
import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["difference", "excess", "run"]


def excess(both: int, a: int, b: int, n: int) -> tuple[float, float | None]:
    """(number expected by chance, excess over it as a share of the possible one)."""
    chance = a * b / n
    room = min(a, b) - chance
    return chance, (both - chance) / room if room > 0 else None


def difference(pairs: list[dict]) -> dict:
    """Observed minus expected shared failures over the pairs of two different models.

    Args:
        pairs (list[dict]): rows of `pairs.csv` of one condition; a model paired with itself is passed over.

    Returns:
        dict: `n_pairs`, the pairs above chance (`n_above`), and the smallest, mean and largest difference in tasks.
    """
    over = [r["n_both"] - r["n_expected"] for r in pairs if r["model_1"] != r["model_2"]]
    return {
        "n_pairs": len(over),
        "n_above": sum(x > 0 for x in over),
        "smallest": min(over),
        "mean": sum(over) / len(over),
        "largest": max(over),
    }


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    n = Counter((r["model"], r["condition"], r["task_id"]) for r in study.rows if r["correct"] == "True")
    tasks = sorted({r["task_id"] for r in study.rows})
    failed = {(m, c): {t for t in tasks if n[m, c, t] <= 1} for m in theme.MODELS for c in CONDITIONS}
    rows, means, differences = [], [], []
    for c in CONDITIONS:
        values = []
        for a, b in itertools.combinations_with_replacement(theme.MODELS, 2):
            one, two = failed[a, c], failed[b, c]
            chance, over = excess(len(one & two), len(one), len(two), len(tasks))
            rows.append(
                {
                    "condition": c,
                    "model_1": a,
                    "model_2": b,
                    "n_both": len(one & two),
                    "n_expected": chance,
                    "excess": over,
                }
            )
            if a != b and over is not None:
                values.append(over)
        shared = set.intersection(*(failed[m, c] for m in theme.MODELS))
        means.append(
            {
                "condition": c,
                "n_pairs": len(values),
                "mean_excess": sum(values) / len(values),
                "n_failed_by_all": len(shared),
                "failed_by_all": " ".join(sorted(shared)),
            }
        )
        differences.append({"condition": c, **difference([r for r in rows if r["condition"] == c])})
    return Result(
        name="hard_together",
        question="Do the models fail on the same tasks?",
        tables={
            "pairs.csv": (list(rows[0]), rows),
            "means.csv": (list(means[0]), means),
            "differences.csv": (list(differences[0]), differences),
        },
        figure=figure,
        draws=["pairs.csv", "differences.csv"],
    )


FITS = 0.6  # from this side on, the number fits into its square; else it stands below it
LARGEST_SQUARE = 0.94  # side of the square of the largest difference, in cells


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme

    fig, axs = theme.figure("double", 72, 1, 3, sharey=True)
    order = list(theme.MODELS)
    names = [theme.MODELS[m]["label"] for m in order]
    pairs = tables["pairs.csv"]
    by = {r["condition"]: r for r in tables["differences.csv"]}
    unit = LARGEST_SQUARE / max(r["largest"] for r in by.values()) ** 0.5
    for ax, c in zip(axs, CONDITIONS, strict=True):
        for r in (r for r in pairs if r["condition"] == c):
            x, y = order.index(r["model_1"]), order.index(r["model_2"])
            if x == y:
                ax.text(x, y, r["n_both"], ha="center", va="center", fontsize=theme.TEXT["label"], fontweight="bold")
                continue
            over = r["n_both"] - r["n_expected"]
            size = unit * max(over, 0) ** 0.5
            ax.add_patch(
                Rectangle(
                    (x - size / 2, y - size / 2 - (size < FITS) * 0.14),
                    size,
                    size,
                    facecolor=theme.COLOR["grid"],
                    edgecolor=theme.COLOR["rule"],
                    linewidth=theme.LINE["thin"],
                )
            )
            inside = size >= FITS
            ax.text(x, y if inside else y + size / 2 - 0.08, f"{over:+.1f}".replace("-", "−"), ha="center",
                    va="center" if inside else "top", fontsize=theme.TEXT["note"])
            ax.text(
                y, x, f"{r['n_both']}\n({r['n_expected']:.1f})", ha="center", va="center", fontsize=theme.TEXT["note"],
                linespacing=1.1,
            )
        ax.set_title({"A": "No tools", "B": "Shell", "C": "MCP server"}[c], fontsize=theme.TEXT["panel"])
        ax.set(xlim=(-0.5, 5.5), ylim=(5.5, -0.5), aspect="equal")
        ax.set_xticks(range(6), names, rotation=90)
        ax.set_yticks(range(6), names)
        ax.minorticks_off()
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
    card = theme.Card(
        "Do the models fail on the same tasks?",
        "square matrix of all pairs, one per condition, with observed and expected counts mirrored",
        (
            ("chord diagram", "every pair has a link, so all chords cross"),
            ("excess as a share of the largest possible", "small expected counts look like the maximum"),
        ),
    )
    return theme.finish(fig, folder, "hard_together", card)
