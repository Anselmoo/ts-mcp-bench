"""What fixes the Racah parameter C: two d8 spectra, with and without a spin-forbidden band, and the answers to them.

Data: the C of the 108 runs on K5-10 (three spin-allowed bands) and K2-09 (the same kind of bands and the
spin-forbidden 1Eg). Simulation: for each C from 1500 to 7000 cm-1 the smallest misfit any Dq and B can reach, with the
levels of the reference. The energies of the spin-allowed levels of d8 do not contain C, so the first curve is flat.
This is not general: in low-spin d6 they do.

Falsifier: answers to K5-10 state C as often as they decline it.
"""
from __future__ import annotations

import pathlib

import numpy as np

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.error_stages import EMPTY, answered
from tsbench_explore.levels import levels, require_octahedral
from tsbench_explore.record import Result

__all__ = ["lane", "misfit", "run", "shaped"]

TASKS = ("S2-C-K5_undetermined-10", "S2-C-K2_literature-09")
GRID = list(range(1500, 7001, 50))


def misfit(d: int, bands: list[float], names: list[str], c: float, start: tuple[float, float]) -> float:
    """Smallest root mean square distance (cm-1) of the named levels from the bands at a fixed C.

    A negative Dq in `start` stands for a tetrahedral complex, and Dq keeps that sign.
    """
    from scipy.optimize import least_squares

    sign = -1 if start[0] < 0 else 1

    def distance(p):
        found = {n: e for e, n in levels(d, sign * p[0], p[1], c)[1]}
        return [found[n] - b for n, b in zip(names, bands, strict=True)]

    f = least_squares(distance, (abs(start[0]), start[1]), bounds=((200, 200), (4000, 1500)), x_scale=(1000, 800))
    return float(np.sqrt(np.mean(np.square(f.fun))))


def lane(models: list[str], model: str, k_index: int) -> float:
    """Place of a run in the row of its condition, from -0.5 (first model, first repeat) to 0.5 (last, third).

    Args:
        models (list[str]): model ids in the order of the figure.
        model (str): the model of the run.
        k_index (int): its repeat, 1 to 3.

    Returns:
        float: evenly spaced places, so that the three runs of a model stand together and no two runs share one.
    """
    return (3 * models.index(model) + k_index - 1) / (3 * len(models) - 1) - 0.5


def shaped(model: str, color: str, size: float = 2.9) -> dict:
    """Keywords for `ax.plot`: the marker of a model in the color of a condition or an outcome.

    Args:
        model (str): the model whose marker is taken; models with an open marker keep it open.
        color (str): the color of the other family, which the panel shows.
        size (float): marker size in pt.

    Returns:
        dict: marker, colors, size and no line.
    """
    from tsbench_explore import theme

    token = theme.MODELS[model]
    return {"ls": "none", "marker": theme.MARKER[token["marker"]], "color": color, "markeredgecolor": color,
            "markerfacecolor": color if token["filled"] else theme.COLOR["paper"], "markeredgewidth": 0.7, "ms": size}


def run(study: Study2) -> Result:
    tasks, refs = study.tasks(), study.references()
    require_octahedral(tasks, *TASKS)
    spectra, curves, answers = [], [], []
    for i in TASKS:
        t, ref = tasks[i], refs[i]
        names, bands, at = ref["global"]["levels"], ref["fitted_bands_cm1"], t["reference"]
        spectra += [{"task_id": i, "d": t["d_count"], "system": t["system"], "band_cm1": b, "level": n,
                     "spin_allowed": n[0] == ref["global"]["ground"][0], "ref_C": at["C"],
                     "tol_C": t["tolerance"].get("C")} for b, n in sorted(zip(bands, names, strict=True))]
        curves += [{"task_id": i, "C": c, "misfit_cm1": misfit(t["d_count"], bands, names, c, (at["Dq"], at["B"]))}
                   for c in GRID]
        for r in study.rows:
            if r["task_id"] == i:
                v = r["verdict_c"]
                declined = v in ("correct_abstention", "false_abstention")
                answers.append({"task_id": i, "condition": r["condition"], "model": r["model"],
                                "k_index": r["k_index"], "C": r["c"] or None, "declined": declined,
                                "right_C": v in ("correct_abstention", "within"),
                                "left_empty": answered(r) and v in EMPTY})
    counts = [{"task_id": i, "condition": c, "n_runs": len(s), "n_value": sum(a["C"] is not None for a in s),
               "n_declined": sum(a["declined"] for a in s), "n_right_C": sum(a["right_C"] for a in s)}
              for i in TASKS for c in CONDITIONS
              for s in [[a for a in answers if (a["task_id"], a["condition"]) == (i, c)]]]
    tables = {"spectra.csv": spectra, "curves.csv": curves, "answers.csv": answers, "counts.csv": counts}
    return Result(
        name="what_fixes_c",
        question="When do the bands fix C, and do the models notice when they do not?",
        tables={k: (list(v[0]), v) for k, v in tables.items()},
        figure=figure, draws=list(tables),
        notes=["Two tasks, chosen after the study as a pair with the same d count."],
        simulation={"function": "tanabesugano.mcp._compute.compute_point (minimized over Dq and B)",
                    "input": f"d8, the bands of two tasks, C {GRID[0]} to {GRID[-1]} cm-1", "output": "curves.csv"},
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.answer_atlas import formula
    from tsbench_explore.levels import symbol

    ink, muted, rule, grid, region = (theme.COLOR[k] for k in ("ink", "muted", "rule", "grid", "region"))
    label, note, thin = theme.TEXT["label"], theme.TEXT["note"], theme.LINE["thin"]
    good, bad = (theme.text_color(theme.OUTCOMES[k]) for k in ("right", "judgment"))
    wrong = theme.text_color(theme.OUTCOMES["calculation"])
    fig, axs = theme.figure("double", 165, 2, 2, sharex=True, sharey="row", height_ratios=[1, 2.3])
    models = list(theme.MODELS)
    for k, i in enumerate(dict.fromkeys(r["task_id"] for r in tables["spectra.csv"])):
        top, ax = axs[:, k]
        bands = [r for r in tables["spectra.csv"] if r["task_id"] == i]
        curve = [r for r in tables["curves.csv"] if r["task_id"] == i]
        fixed = bands[0]["ref_C"]
        if fixed:
            half = fixed * bands[0]["tol_C"]
            for a in (top, ax):
                a.axvspan(fixed - half, fixed + half, color=region, lw=0, zorder=0)
        top.plot([r["C"] for r in curve], [r["misfit_cm1"] for r in curve], color=ink, lw=theme.LINE["strong"])
        names = ",  ".join(f"{r['band_cm1']:.0f} {symbol(r['level'], gerade=True)}" for r in bands
                          if r["spin_allowed"])
        extra = [f"{r['band_cm1']:.0f} {symbol(r['level'], gerade=True)}" for r in bands if not r["spin_allowed"]]
        what = formula(bands[0]["system"]) if bands[0]["system"] else "octahedral d$^8$"
        top.set_title(f"{what}: " + ("one spin-forbidden band fixes $C$" if extra else "bands do not determine $C$"),
                      fontsize=theme.TEXT["panel"], pad=26)
        top.text(0.5, 1.02, f"spin-allowed bands (cm$^{{-1}}$): {names}\n"
                 + (f"spin-forbidden: {extra[0]}" if extra else "no spin-forbidden band"), transform=top.transAxes,
                 ha="center", va="bottom", fontsize=note, linespacing=1.4)
        if not fixed:
            top.text(4250, 60, "flat: every $C$ fits equally well", ha="center", va="bottom", fontsize=label)
        for y, c in enumerate(CONDITIONS):
            mine = [a for a in tables["answers.csv"] if (a["task_id"], a["condition"]) == (i, c)]
            n = next(r for r in tables["counts.csv"] if (r["task_id"], r["condition"]) == (i, c))
            for a in mine:
                at = y + 0.86 * lane(models, a["model"], a["k_index"])
                if a["declined"]:
                    ax.plot(7250, at, clip_on=False, **shaped(a["model"], good if a["right_C"] else bad))
                if a["C"] is None:
                    continue
                color = good if a["right_C"] else wrong if fixed else bad
                x = min(max(a["C"], 1700), 6800)
                ax.plot(x, at, **shaped(a["model"], color))
                if x != a["C"]:
                    ax.annotate("", (1510 if a["C"] < x else 6990, at), (x, at), arrowprops={
                        "arrowstyle": "->", "color": color, "lw": theme.LINE["thin"], "mutation_scale": 5,
                        "shrinkA": 2.5, "shrinkB": 0})
            ax.plot([1500, 7000], [y + 0.5] * 2, color=grid, lw=thin)
            ax.text(7450, y, f"{n['n_declined']} of {n['n_runs']}", va="center", fontsize=label,
                    color=bad if fixed else good)
            if k == 0:
                ax.text(1400, y, ("no tools", "shell", "server")[y], ha="right", va="center", fontsize=label)
        ax.text(7150, -0.55, "$C$ declared\nundetermined", va="bottom", fontsize=note, linespacing=1.2)
        ax.set(xlim=(1500, 7000), ylim=(2.5, -0.5), yticks=[], xlabel="$C$ (cm$^{-1}$)")
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", which="both", left=False)
    axs[0, 0].set(ylim=(0, 1500))
    axs[0, 0].set_ylabel("Smallest misfit at this $C$ (cm$^{-1}$)")
    from matplotlib.patches import Patch

    handles = [axs[1, 0].plot([], [], "o", ms=3, mew=0, color=c)[0] for c in (good, wrong, bad)]
    handles.append(Patch(facecolor=region, linewidth=0))
    names = ["correct about $C$", "wrong value", "judgment error", "tolerance of the reference"]
    shapes = [axs[1, 0].plot([], [], **shaped(m, ink, 4))[0] for m in models]
    fig.legend([*shapes, *handles], [*(t["label"] for t in theme.MODELS.values()), *names],
               loc="outside lower center", ncols=10, frameon=False, fontsize=note, columnspacing=1.2, handletextpad=0.3)
    card = theme.Card(
        "When do the bands fix C, and do the models notice when they do not?",
        "the misfit over C above the answered values, for two spectra of the same d count",
        (
            ("table of answers", "does not show the misfit"),
            ("Tanabe-Sugano diagram", "holds C/B fixed"),
        ),
    )
    return (theme.finish(fig, folder, "what_fixes_c", card)
            + _undetermined(folder, tables["spectra.csv"], tables["curves.csv"]))


def _undetermined(folder: pathlib.Path, spectra: list[dict], curves: list[dict]) -> list[str]:
    """The second figure: the two misfit curves alone, to show what "undetermined" means.

    Args:
        folder (pathlib.Path): where the files go.
        spectra (list[dict]): rows of `spectra.csv`, one per band.
        curves (list[dict]): rows of `curves.csv`, the smallest misfit at each C.

    Returns:
        list[str]: names of the files written.
    """
    from tsbench_explore import theme
    from tsbench_explore.answer_atlas import formula

    ink, note = theme.COLOR["ink"], theme.TEXT["note"]
    fig, axs = theme.figure("double", 62, 1, 2, sharex=True, sharey=True)
    for ax, i in zip(axs, dict.fromkeys(r["task_id"] for r in spectra), strict=True):
        bands = [r for r in spectra if r["task_id"] == i]
        curve = [r for r in curves if r["task_id"] == i]
        fixed = bands[0]["ref_C"]
        ax.plot([r["C"] for r in curve], [r["misfit_cm1"] for r in curve], color=ink, lw=theme.LINE["strong"])
        if fixed:
            half = fixed * bands[0]["tol_C"]
            ax.axvspan(fixed - half, fixed + half, color=theme.COLOR["region"], lw=0, zorder=0)
            ax.text(fixed, 1130, "tolerance of\nthe reference", ha="center", va="bottom", fontsize=note)
        else:
            ax.text(4250, 70, "every $C$ fits equally well", ha="center", va="bottom", fontsize=theme.TEXT["label"])
        what = formula(bands[0]["system"]) if bands[0]["system"] else "octahedral d$^8$"
        ax.set_title(f"{what}: $C$ is " + ("determined" if fixed else "undetermined"), fontsize=theme.TEXT["panel"],
                     pad=26)
        ax.text(0.5, 1.02, _band_list(bands), transform=ax.transAxes, ha="center", va="bottom", fontsize=note,
                linespacing=1.4)
        ax.set(xlim=(1500, 7000), ylim=(-60, 1500), yticks=range(0, 1501, 500), xlabel="$C$ (cm$^{-1}$)")
    axs[0].set_ylabel("Smallest misfit\nat this $C$ (cm$^{-1}$)")
    card = theme.Card(
        "What does it mean that the bands do not determine C?",
        "the misfit over C for two spectra of the same d count",
        (("sentence", "a flat curve is seen at once"), ("Tanabe-Sugano diagram", "holds C/B fixed")),
    )
    return theme.finish(fig, folder, "undetermined", card)


def _band_list(bands: list[dict]) -> str:
    """The bands of one spectrum with their levels in two lines, spin-allowed and spin-forbidden."""
    from tsbench_explore.levels import symbol

    names = [(r["spin_allowed"], f"{r['band_cm1']:.0f} {symbol(r['level'], gerade=True)}") for r in bands]
    allowed, forbidden = (", ".join(text for same, text in names if same == kind) for kind in (True, False))
    return (f"spin-allowed bands (cm$^{{-1}}$): {allowed}\n"
            + (f"spin-forbidden: {forbidden}" if forbidden else "no spin-forbidden band"))
