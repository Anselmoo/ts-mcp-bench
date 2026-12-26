"""The misfit of one spectrum over Dq and B.

Data: the Dq and B of the 54 runs on one spectrum, [Cr(oxalate)3]3- (K2-03). Simulation: the misfit of the reference
assignment on a grid of Dq and B, C at its reference value.

Falsifier: a 10 % error in B costs as much misfit as a 10 % error in Dq.
"""

from __future__ import annotations

import math
import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.levels import levels
from tsbench_explore.record import Result
from tsbench_explore.what_fixes_c import lane, shaped

__all__ = ["misfit", "run"]

TASK = "S2-C-K2_literature-03"
DQ, B = range(1300, 2201, 25), range(300, 1201, 25)


def misfit(d: int, dq: float, b: float, c: float, names: list[str], bands: list[float]) -> float:
    """Root mean square distance (cm-1) of the named levels from the bands."""
    found = {n: e for e, n in levels(d, dq, b, c)[1]}
    return math.sqrt(sum((found[n] - v) ** 2 for n, v in zip(names, bands, strict=True)) / len(bands))


def run(study: Study2) -> Result:
    t, ref = study.tasks()[TASK], study.references()[TASK]
    names, bands, at, d = ref["global"]["levels"], ref["fitted_bands_cm1"], t["reference"], t["d_count"]
    surface = [{"Dq": q, "B": b, "misfit_cm1": misfit(d, q, b, at["C"], names, bands)} for q in DQ for b in B]
    answers = []
    for r in study.rows:
        if r["task_id"] == TASK and r["dq"] and r["b"]:
            q, b = abs(float(r["dq"])), float(r["b"])
            answers.append(
                {
                    "condition": r["condition"],
                    "model": r["model"],
                    "k_index": r["k_index"],
                    "Dq": q,
                    "B": b,
                    "misfit_cm1": misfit(d, q, b, at["C"], names, bands),
                    "right": r["verdict_dq"] == r["verdict_b"] == "within",
                    "on_map": min(DQ) <= q <= max(DQ) and min(B) <= b <= max(B),
                }
            )
    steps = [
        {
            "point": p,
            "Dq": at["Dq"] * x,
            "B": at["B"] * y,
            "misfit_cm1": misfit(d, at["Dq"] * x, at["B"] * y, at["C"], names, bands),
        }
        for p, x, y in (("reference", 1, 1), ("Dq 10 % high", 1.1, 1), ("B 10 % high", 1, 1.1))
    ]
    tables = {"surface.csv": surface, "answers.csv": answers, "steps.csv": steps}
    return Result(
        name="misfit_landscape",
        question="Why does B go wrong more easily than Dq?",
        tables={k: (list(v[0]), v) for k, v in tables.items()},
        figure=figure,
        draws=list(tables),
        notes=["C is held at the reference value.", "One spectrum, chosen as an example."],
        simulation={
            "function": "tanabesugano.mcp._compute.compute_point",
            "input": f"d{d}, Dq {min(DQ)} to {max(DQ)}, B {min(B)} to {max(B)} cm-1, C fixed",
            "output": "surface.csv",
        },
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    import numpy as np
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    rows, note = tables["surface.csv"], theme.TEXT["note"]
    x, y = (sorted({r[k] for r in rows}) for k in ("Dq", "B"))
    z = np.array([r["misfit_cm1"] for r in rows]).reshape(len(x), len(y)).T
    at = next(r for r in tables["steps.csv"] if r["point"] == "reference")
    fig, grid = theme.figure("double", 136, 2, 2, width_ratios=[1.15, 1], height_ratios=[1.75, 1])
    axs, spec = grid[0], grid[0, 0].get_subplotspec()
    for a in (grid[0, 0], *grid[1]):
        a.remove()
    fig.get_layout_engine().set(wspace=0.06)
    single = fig.add_subplot(grid[1, 0].get_gridspec()[1, :])
    ax = fig.add_subplot(spec, projection="3d")
    cmap = ListedColormap(theme.SHARE[::-1])
    edges = [0, 250, 500, 1000, 2000, 4000]
    top = 4500
    ax.plot_surface(
        *np.meshgrid(x, y),
        np.minimum(z, top),
        color=theme.SHARE[1],
        edgecolor=theme.SHARE[3],
        linewidth=theme.LINE["thin"],
        rstride=2,
        cstride=2,
        alpha=0.75,
        shade=False,
    )
    ax.contourf(x, y, z, edges, zdir="z", offset=-2500, colors=list(cmap.colors)[:5])
    ax.plot([at["Dq"]] * 2, [at["B"]] * 2, [-2500, at["misfit_cm1"]], color=theme.COLOR["ink"], lw=theme.LINE["data"])
    ax.set(
        xlabel="$Dq$ (cm$^{-1}$)",
        ylabel="$B$ (cm$^{-1}$)",
        zlim=(-2500, top),
        xticks=[1400, 1700, 2000],
        yticks=[400, 700, 1000],
        zticks=[0, 2000, 4000],
    )
    ax.set_zlabel("Misfit (cm$^{-1}$)", labelpad=-4)
    ax.tick_params(pad=-3)
    ax.xaxis.labelpad = ax.yaxis.labelpad = -5
    ax.view_init(elev=24, azim=-62)
    ax.set_box_aspect((1, 1, 0.9), zoom=0.88)
    for a in (ax.xaxis, ax.yaxis, ax.zaxis):
        a.pane.set(facecolor=theme.COLOR["paper"], edgecolor=theme.COLOR["grid"])
        a._axinfo["grid"].update(color=theme.COLOR["grid"], linewidth=theme.LINE["thin"])
    ax.set_title("Misfit of [Cr(ox)$_3$]$^{3-}$", fontsize=theme.TEXT["panel"])
    flat = axs[1]
    shade = flat.contourf(x, y, z, edges, colors=list(cmap.colors)[:5])
    for c in CONDITIONS:
        for r in tables["answers.csv"]:
            if r["condition"] == c and r["on_map"]:
                flat.plot(r["Dq"], r["B"], **shaped(r["model"], theme.CONDITIONS[c]["color"], 4))
    flat.plot(
        at["Dq"], at["B"], "+", color=theme.COLOR["ink"], ms=20, mew=theme.LINE["data"], label="reference", zorder=1.5
    )
    flat.set(xlabel="$Dq$ (cm$^{-1}$)", ylabel="$B$ (cm$^{-1}$)", xlim=(min(x), max(x)), ylim=(min(y), max(y)))
    flat.set_title("Answers on the same map", fontsize=theme.TEXT["panel"])
    _single_runs(single, tables["answers.csv"], at["B"])
    bar = fig.colorbar(shade, ax=flat, shrink=0.8, aspect=22)
    bar.set_label("Misfit (cm$^{-1}$)", fontsize=note)
    shapes = [single.plot([], [], **shaped(m, theme.COLOR["ink"], 4))[0] for m in theme.MODELS]
    shapes += [Patch(facecolor=t["color"], linewidth=0) for t in theme.CONDITIONS.values()]
    shapes.append(flat.plot([], [], "+", color=theme.COLOR["ink"], ms=7, mew=theme.LINE["data"])[0])
    names = [t["label"] for t in (*theme.MODELS.values(), *theme.CONDITIONS.values())]
    fig.legend(shapes, [*names, "reference"], loc="outside lower center", ncols=10, frameon=False, fontsize=note,
               columnspacing=1.2, handletextpad=0.4)
    card = theme.Card(
        "Why does B go wrong more easily than Dq?",
        "surface over Dq and B with its map below, and the answers on the map",
        (
            ("two curves through the minimum", "show two lines of the surface only"),
            ("surface alone", "heights cannot be read off, so the flat map stands beside it"),
        ),
    )
    return theme.finish(fig, folder, "misfit_landscape", card)


def _single_runs(ax, answers: list[dict], reference: float) -> None:
    """The B of every run at its own place: conditions side by side, in each the models with their three repeats.

    Args:
        ax: the axes of the panel.
        answers (list[dict]): rows of `answers.csv`.
        reference (float): the B of the reference in cm-1, drawn as a line.
    """
    from tsbench_explore import theme

    models = list(theme.MODELS)
    ax.axhline(reference, color=theme.COLOR["ink"], lw=theme.LINE["thin"], zorder=0)
    for k, token in enumerate(theme.CONDITIONS.values()):
        for r in answers:
            if r["condition"] == token["id"]:
                ax.plot(k + 0.88 * lane(models, r["model"], r["k_index"]), r["B"],
                        **shaped(r["model"], token["color"], 4))
        if k:
            ax.axvline(k - 0.5, color=theme.COLOR["grid"], lw=theme.LINE["thin"])
    ax.set_xticks(range(len(theme.CONDITIONS)), [t["label"] for t in theme.CONDITIONS.values()])
    ax.tick_params(axis="x", which="both", length=0)
    ax.set(xlim=(-0.5, 2.5), ylabel="$B$ (cm$^{-1}$)")
    ax.set_title("$B$ of every answer", fontsize=theme.TEXT["panel"])
