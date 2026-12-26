"""Where in the Tanabe-Sugano diagrams are the tasks, and which of them are solved under each condition?

Data: `correct` of every run (scores.csv) and the task records (d count, geometry, reference Dq and B, and whether the
fit of the server needs the band assignment to reach the reference, `package_210.needs_oracle_assignment`).
Simulation: the levels of d2 to d8 at C/B = 4.5 over Dq/B (`levels.csv`). Computation: a task stands at its reference
Dq/B; its three cells count the right runs of 18 (six models, three repeats) per condition.

The position of a task is a property of its spectrum. It is no cause of an error.

The diagrams are drawn at one C/B. `other_side` marks a task that changes its side of the crossover at its own reference
C/B; its line is dashed.

Falsifier: the marked tasks are solved as often with the server as the others.
"""
from __future__ import annotations

import pathlib
from collections import Counter

import numpy as np

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.levels import levels
from tsbench_explore.record import Result

__all__ = ["run"]

C_OVER_B = 4.5
GRID = [round(0.3 + 0.025 * i, 3) for i in range(141)]                       # Dq/B from 0.3 to 3.8
TOP = 60.0                                                                    # E/B shown


def run(study: Study2) -> Result:
    right = Counter((r["task_id"], r["condition"]) for r in study.rows if r["correct"] == "True")
    curves, tasks, left_out, spins = [], [], [], []
    for d in range(2, 9):
        high = min(d, 10 - d) + 1                                             # multiplicity of the high-spin ground
        low = None
        for x in GRID:
            ground, found = levels(d, x * 1000, 1000.0, C_OVER_B * 1000)
            low = x if low is None and int(ground[0]) != high else low
            curves += [{"d": d, "dq_over_b": x, "level": t, "e_over_b": round(e / 1000, 4),
                        "spin": "high" if int(t[0]) == high else "other", "ground": ground}
                       for e, t in found if e / 1000 <= 2 * TOP]
        spins.append({"d": d, "low_spin_from_dq_over_b": low})
    for i, t in sorted(study.tasks().items()):
        ref = t.get("reference") or {}
        on = bool(ref.get("Dq") and ref.get("B") and t["geometry"] == "Oh")
        other_side = False
        if on and ref.get("C") and t["d_count"] in range(4, 8):
            high = min(t["d_count"], 10 - t["d_count"]) + 1
            low_at = [int(levels(t["d_count"], ref["Dq"], ref["B"], q)[0][0]) != high for q in (C_OVER_B * ref["B"],
                                                                                              ref["C"])]
            other_side = low_at[0] != low_at[1]
        row = {"task_id": i, "d": t["d_count"], "dq_over_b": ref["Dq"] / ref["B"] if on else None,
               **{f"n_right_{c}": right[(i, c)] for c in CONDITIONS}, "n_runs": 18,
               **{f"share_right_{c}": right[(i, c)] / 18 for c in CONDITIONS},
               "needs_names": bool(t["package_210"].get("needs_oracle_assignment")), "other_side": other_side}
        (tasks if t["d_count"] in range(2, 9) else left_out).append(row)
    groups = [{"needs_names": need, "n_tasks": len(sel), "n_runs": 18 * len(sel),
               **{f"n_right_{c}": sum(r[f"n_right_{c}"] for r in sel) for c in CONDITIONS}}
              for need in (True, False) for sel in [[r for r in tasks + left_out if r["needs_names"] == need]]]
    columns = ["task_id", "d", "dq_over_b", *[f"n_right_{c}" for c in CONDITIONS], "n_runs",
               *[f"share_right_{c}" for c in CONDITIONS], "needs_names", "other_side"]
    return Result(
        name="task_map",
        question="Where in the Tanabe-Sugano diagrams are the tasks that the models solve or miss?",
        tables={"tasks.csv": (columns, tasks), "not_shown.csv": (columns, left_out),
                "groups.csv": (list(groups[0]), groups), "levels.csv": (list(curves[0]), curves),
                "crossover.csv": (list(spins[0]), spins)},
        figure=figure, draws=["tasks.csv", "levels.csv", "crossover.csv"],
        notes=[f"{len(left_out)} tasks have no diagram from d2 to d8 (d9 and charge transfer)."],
        simulation={"function": "tanabesugano.mcp._compute.compute_point",
                    "input": f"d2 to d8, B = 1000 cm-1, C/B = {C_OVER_B}, Dq/B {GRID[0]} to {GRID[-1]}",
                    "output": "levels.csv, crossover.csv"},
    )


def _columns(x: list[float], width: float) -> np.ndarray:
    """Cell centers: the true positions, pushed apart until the cells do not overlap (layout only)."""
    c = np.array(x, dtype=float)
    for _ in range(4000):
        for a in range(len(c) - 1):
            if (gap := c[a + 1] - c[a]) < width:
                c[a] -= (width - gap) / 2
                c[a + 1] += (width - gap) / 2
        c = np.clip(c, 0.3 + width / 2, 3.8 - width / 2)
    return c


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.cm import ScalarMappable
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme

    tasks, curves = tables["tasks.csv"], tables["levels.csv"]
    crossover = {r["d"]: r["low_spin_from_dq_over_b"] for r in tables["crossover.csv"]}
    ink, rule, grid, paper = (theme.COLOR[k] for k in ("ink", "rule", "grid", "paper"))
    note, thin = theme.TEXT["note"], theme.LINE["thin"]
    cmap, norm = theme.share_map()
    fig, axs = theme.figure("double", 158, 2, 4)
    axs = axs.ravel()
    names = {"A": "no tools", "B": "shell", "C": "server"}
    w, h, base = 0.29, 5.5, -14.0
    for ax, d in zip(axs, range(2, 9), strict=False):
        rows = [r for r in curves if r["d"] == d]
        lines: dict[str, list] = {}
        for r in rows:
            lines.setdefault(r["level"], []).append((r["dq_over_b"], r["e_over_b"]))
        spin = {r["level"]: r["spin"] for r in rows}
        for level, xy in lines.items():
            high = spin[level] == "high"
            ax.plot(*zip(*xy, strict=True), color=ink if high else grid, lw=1 if high else thin, zorder=1 + high)
        if (low := crossover[d]) is not None:
            ax.plot([low] * 2, [0, TOP], color=ink, lw=thin, ls=(0, (4, 2)))
            ax.text(low - 0.06, TOP + 0.6, "high spin", ha="right", va="bottom", fontsize=note)
            ax.text(low + 0.06, TOP + 0.6, "low spin", va="bottom", fontsize=note)
        on = sorted((r for r in tasks if r["d"] == d and r["dq_over_b"] is not None), key=lambda r: r["dq_over_b"])
        aside = [r for r in tasks if r["d"] == d and r["dq_over_b"] is None]
        cells = [*zip(_columns([r["dq_over_b"] for r in on], w), on, strict=True),
                 *((4.2 + w * k, r) for k, r in enumerate(aside))]
        for x, r in cells:
            if (true := r["dq_over_b"]) is not None:
                dash = (0, (2, 1.5)) if r["other_side"] else "-"
                ax.plot([true, true, x], [TOP, -7.5, base], color=ink if r["other_side"] else rule, lw=thin,
                        ls=dash, zorder=0)
            for k, c in enumerate(CONDITIONS):
                ax.add_patch(Rectangle((x - w / 2, base - h * (k + 1)), w, h, edgecolor=rule, lw=thin,
                                       facecolor=cmap(norm(r[f"share_right_{c}"])), clip_on=False))
            if r["needs_names"]:
                ax.plot(x, base - 3 * h - 3, "^", color=ink, ms=3, clip_on=False)
        left = min(x for x, _ in cells) - w / 2 - 0.08
        for k, c in enumerate(CONDITIONS):
            ax.text(left, base - h * (k + 0.5), names[c], ha="right", va="center", fontsize=note,
                    bbox={"facecolor": paper, "edgecolor": "none", "pad": 0.5})
        # the axis of the diagram stands at the diagram, not under the cells
        for x in (1, 2, 3):
            ax.plot([x, x], [0, -1.2], color=ink, lw=thin)
            ax.text(x, -1.8, str(x), ha="center", va="top", fontsize=note,
                    bbox={"facecolor": paper, "edgecolor": "none", "pad": 0.4})
        ax.text(3.95, 0, r"$Dq/B$", va="center", fontsize=note)
        ax.set(xlim=(0.2, 5.1), ylim=(base - 3 * h - 5, TOP), yticks=[0, 20, 40, 60], xticks=[])
        ax.spines["left"].set_bounds(0, TOP)
        for s in ("top", "right", "bottom"):
            ax.spines[s].set_visible(False)
        ax.minorticks_off()
        ax.set_title(f"$d^{d}$", loc="left", fontsize=theme.TEXT["panel"], pad=9)
        if d in (2, 6):
            ax.set_ylabel(r"$E/B$")
    key = axs[7]
    key.axis("off")
    bar = fig.colorbar(ScalarMappable(norm, cmap), ax=key, orientation="horizontal", location="top", fraction=0.12,
                       aspect=12, ticks=[0, 0.5, 1])
    bar.ax.set_xticklabels(["0", "50", "100"])
    bar.set_label("correct runs (%)")
    bar.outline.set_linewidth(thin)
    handles = [key.plot([], [], "^", color=ink, ms=3, ls="none")[0],
               key.plot([], [], color=ink, lw=thin, ls=(0, (2, 1.5)))[0]]
    key.legend(handles, ["needs named levels", "other side of the crossover"], loc="upper left",
               bbox_to_anchor=(0, 0.9), frameon=False, fontsize=note)
    card = theme.Card(
        "Where in the Tanabe-Sugano diagrams are the tasks that the models solve or miss?",
        "seven Tanabe-Sugano diagrams with one column of results per task",
        (
            ("heat map by task", "no chemistry on its axes"),
            ("table", "50 rows without a pattern"),
        ),
    )
    files = theme.save(fig, folder / "task_map", card)
    __import__("matplotlib.pyplot").pyplot.close(fig)
    return files
