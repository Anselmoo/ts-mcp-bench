"""In which direction wrong Dq and B lie, and why B is the fragile one.

Data: Dq and B of every run on a task with one reference point, where at least one of the two is out of tolerance
(scores.csv, d count and geometry from the task records). Computation: the angle of (ln Dq/Dq*, ln B/B*); the wedges
count runs per 30 degrees, separately for the complexes whose first spin-allowed band is 10Dq and for the others.

The first band is 10Dq when the ground term is A2: octahedral d3 and d8, tetrahedral d2 and d7 (`READ_OFF`). There it
gives Dq without any calculation, and B needs the matrix of the two T1 states. So only B should go wrong there.
Falsifier: on these complexes Dq goes wrong as often as B.
"""

from __future__ import annotations

import math
import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["by_model", "direction", "run"]

WEDGES = 12
READ_OFF = {(3, "Oh"), (8, "Oh"), (2, "Td"), (7, "Td")}  # an A2 ground term: the first spin-allowed band is 10Dq
GROUPS = ("first band is 10Dq", "other")
JUDGED = ("within", "out_of_tolerance")


def direction(dq: float, b: float, ref_dq: float, ref_b: float) -> tuple[float, float]:
    """(angle in degrees from "Dq too high", counterclockwise to "B too high"; length in ln units)."""
    x, y = math.log(abs(dq / ref_dq)), math.log(abs(b / ref_b))
    return math.degrees(math.atan2(y, x)) % 360, math.hypot(x, y)


def by_model(rows: list[dict], models: list[str]) -> list[dict]:
    """Runs of `runs.csv` per condition, group, wedge and model.

    Args:
        rows (list[dict]): the runs with `condition`, `group`, `wedge` and `model`.
        models (list[str]): model ids in the order of the figure, from the center of the compass outward.

    Returns:
        list[dict]: one row per combination with `n_runs`, zeros included; the models of a wedge add up to
            `wedges.csv`.
    """
    n = Counter((r["condition"], r["group"], r["wedge"], r["model"]) for r in rows)
    return [
        {"condition": c, "group": g, "wedge": w, "angle": w * 360 / WEDGES, "model": m, "n_runs": n[c, g, w, m]}
        for c in CONDITIONS
        for g in GROUPS
        for w in range(WEDGES)
        for m in models
    ]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, rows, judged = study.tasks(), [], Counter()
    for r in study.rows:
        if r["verdict_dq"] not in JUDGED or r["verdict_b"] not in JUDGED:
            continue
        if not all(r[k] and float(r[k]) for k in ("dq", "b", "ref_dq", "ref_b")):
            continue
        task = tasks[r["task_id"]]
        group = GROUPS[(task["d_count"], task["geometry"]) not in READ_OFF]
        wrong = (r["verdict_dq"] != "within", r["verdict_b"] != "within")
        judged[r["condition"], group, wrong] += 1
        if any(wrong):
            angle, size = direction(*(float(r[k]) for k in ("dq", "b", "ref_dq", "ref_b")))
            rows.append(
                {
                    "condition": r["condition"],
                    "group": group,
                    "model": r["model"],
                    "task_id": r["task_id"],
                    "k_index": r["k_index"],
                    "angle": angle,
                    "size_ln": size,
                    "wedge": int(((angle + 180 / WEDGES) % 360) // (360 / WEDGES)),
                }
            )
    n = Counter((r["condition"], r["group"], r["wedge"]) for r in rows)
    wedges = [
        {"condition": c, "group": g, "wedge": w, "angle": w * 360 / WEDGES, "n_runs": n[c, g, w]}
        for c in CONDITIONS
        for g in GROUPS
        for w in range(WEDGES)
    ]
    counts = [
        {
            "condition": c,
            "group": g,
            "n_judged": sum(v for k, v in judged.items() if k[:2] == (c, g)),
            "n_only_Dq": judged[c, g, (True, False)],
            "n_only_B": judged[c, g, (False, True)],
            "n_both": judged[c, g, (True, True)],
        }
        for c in CONDITIONS
        for g in GROUPS
    ]
    split = by_model(rows, list(theme.MODELS))
    return Result(
        name="error_compass",
        question="Which of the two parameters goes wrong, and in which direction?",
        tables={
            "wedges.csv": (list(wedges[0]), wedges),
            "counts.csv": (list(counts[0]), counts),
            "runs.csv": (list(rows[0]), rows),
            "by_model.csv": (list(split[0]), split),
        },
        figure=figure,
        draws=["wedges.csv", "counts.csv", "by_model.csv"],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    import numpy as np
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    rows, note = tables["wedges.csv"], theme.TEXT["note"]
    fig, axs = theme.figure("double", 134, 2, 3, subplot_kw={"projection": "polar"})
    top = max(r["n_runs"] for r in rows) ** 0.5
    count = {(r["group"], r["condition"]): r for r in tables["counts.csv"]}
    head = dict(zip(GROUPS, ("First band is 10$Dq$", "Other complexes"), strict=True))
    for i, g in enumerate(head):
        for ax, c in zip(axs[i], CONDITIONS, strict=True):
            mine, k = [r for r in rows if (r["group"], r["condition"]) == (g, c)], count[g, c]
            split = [r for r in tables["by_model.csv"] if (r["group"], r["condition"]) == (g, c)]
            inner = np.zeros(WEDGES)  # runs drawn so far: radii are square roots, so areas count runs
            for m, token in theme.MODELS.items():
                own = [r for r in split if r["model"] == m]
                outer = inner + [r["n_runs"] for r in own]
                ax.bar(
                    [np.radians(r["angle"]) for r in own],
                    outer**0.5 - inner**0.5,
                    2 * np.pi / WEDGES * 0.94,
                    bottom=inner**0.5,
                    facecolor=token["color"],
                    edgecolor=theme.COLOR["paper"],
                    linewidth=theme.LINE["thin"],
                )
                inner = outer
            each = (
                f"{t['label'][0]} {sum(r['n_runs'] for r in split if r['model'] == m)}"
                for m, t in theme.MODELS.items()
            )
            ax.text(0.5, -0.22, "   ".join(each), transform=ax.transAxes, ha="center", va="top", fontsize=note)
            for r in mine:
                if r["n_runs"]:
                    ax.text(
                        np.radians(r["angle"]),
                        r["n_runs"] ** 0.5 + 0.11 * top,
                        r["n_runs"],
                        ha="center",
                        va="center",
                        fontsize=note,
                    )
            wrong = k["n_only_Dq"] + k["n_only_B"] + k["n_both"]
            name = {"A": "No tools", "B": "Shell", "C": "MCP server"}[c]
            ax.set_title(
                (head[g] + "\n" if c == "B" else "\n") + f"{name}, {wrong} of {k['n_judged']} wrong",
                fontsize=theme.TEXT["label"],
                pad=10,
            )
            ax.set_xticks(np.radians([0, 90, 180, 270]), ["$Dq$\nhigh", "$B$ high", "$Dq$\nlow", "$B$ low"])
            ax.set(ylim=(0, 1.2 * top), yticks=[])
            ax.grid(color=theme.COLOR["grid"], lw=theme.LINE["thin"])
            ax.spines["polar"].set(color=theme.COLOR["grid"], linewidth=theme.LINE["thin"])
    fig.legend(
        handles=[Patch(facecolor=t["color"], linewidth=0, label=t["label"]) for t in theme.MODELS.values()],
        loc="outside lower center",
        ncols=6,
        frameon=False,
        fontsize=note,
    )
    card = theme.Card(
        "Which of the two parameters goes wrong, and in which direction?",
        "compass rose of the error direction, by kind of complex and condition",
        (
            ("two histograms", "lose that Dq and B err together"),
            ("scatter plot", "large errors squeeze the small ones into the center"),
        ),
    )
    return theme.finish(fig, folder, "error_compass", card)
