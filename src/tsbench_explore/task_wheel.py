"""All 2862 runs in one wheel: 53 tasks around, three conditions from the inside out.

Data: verdicts of all runs (scores.csv), d count and class of each task (task records). Computation: right runs of 18
per task and condition; the tasks are sorted by d count and, within it, by the share right of all runs.

Falsifier: the outer ring is not darker than the inner ones.
"""

from __future__ import annotations

import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["run"]


def run(study: Study2) -> Result:
    n = Counter((r["task_id"], r["condition"]) for r in study.rows if r["correct"] == "True")
    rows = []
    for i, t in study.tasks().items():
        right = {c: n[i, c] for c in CONDITIONS}
        rows.append(
            {
                "task_id": i,
                "class": t["class"],
                "label": f"{i[5:7]}-{i[-2:]}",
                "d": t["d_count"],
                **{f"n_right_{c}": v for c, v in right.items()},
                "n_right": sum(right.values()),
            }
        )
    rows.sort(key=lambda r: (r["d"] or 99, -r["n_right"], r["task_id"]))
    return Result(
        name="task_wheel",
        question="Which tasks stay hard whatever the tool?",
        tables={"wheel.csv": (list(rows[0]), rows)},
        figure=figure,
        draws=["wheel.csv"],
        notes=["18 runs per cell: six models, three repeats."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    import numpy as np
    from matplotlib.cm import ScalarMappable

    from tsbench_explore import theme

    rows = tables["wheel.csv"]
    fig, ax = theme.figure("double", 150, subplot_kw={"projection": "polar"})
    cmap, norm = theme.share_map()
    groups = list(dict.fromkeys(r["d"] for r in rows))
    gap, names_at = 0.05, 0.36  # between two groups, and at the top, where the names of the rings stand on white
    step = (2 * np.pi - names_at - gap * (len(groups) - 1)) / len(rows)
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    at = names_at / 2
    for g in groups:
        first = at
        for r in (r for r in rows if r["d"] == g):
            for k, c in enumerate(CONDITIONS):
                ax.bar(
                    at,
                    0.95,
                    step * 0.94,
                    bottom=2 + k,
                    align="edge",
                    color=cmap(norm(r[f"n_right_{c}"] / 18)),
                    edgecolor=theme.COLOR["rule"],
                    lw=theme.LINE["thin"],
                )
            deg = np.degrees(at + step / 2)
            ax.text(
                at + step / 2,
                5.1,
                r["label"],
                fontsize=theme.TEXT["note"],
                rotation=90 - deg if deg < 180 else 270 - deg,
                rotation_mode="anchor",
                va="center",
                ha="left" if deg < 180 else "right",
            )
            at += step
        mid = (first + at) / 2
        ax.plot(np.linspace(first, at, 20), [1.85] * 20, color=theme.COLOR["ink"], lw=theme.LINE["data"])
        ax.text(
            mid,
            1.5 if g else 1.25,
            f"d$^{int(g)}$" if g else "not\nd$^n$",
            ha="center",
            va="center",
            fontsize=theme.TEXT["panel"],
        )
        at += gap
    for k, token in enumerate(theme.CONDITIONS.values()):  # the rings named, not coded
        ax.text(0, 2.48 + k, token["label"].split(maxsplit=1)[1], ha="center", va="center",
                fontsize=theme.TEXT["note"])
    ax.set(ylim=(0, 6))
    ax.axis("off")
    bar = fig.colorbar(ScalarMappable(norm, cmap), ax=ax, orientation="horizontal", shrink=0.4, aspect=30, pad=0.01)
    bar.set_ticks([0, 0.5, 1], labels=["0", "9", "18"])
    bar.set_label("Correct runs per task and condition")
    card = theme.Card(
        "Which tasks stay hard whatever the tool?",
        "wheel with one sector per task and one ring per condition",
        (
            ("table of 159 numbers", "no pattern to see"),
            ("bars sorted by share", "lose the chemistry, the d count"),
        ),
    )
    return theme.finish(fig, folder, "task_wheel", card)
