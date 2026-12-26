"""Do the models take the fit with the smallest misfit, and is that the right one?

Data: the runs with the server that received at least two different fits of the whole spectrum and answered with one of
them (transcripts, scores.csv). Only fits that use every band of the complex count (`fits.uses_every_band`), because a
fit of fewer bands has a smaller misfit for that reason alone. Two fits differ when Dq or B differ by more than 1 %; an
answer takes a fit when both agree within 1 %.

Two things are kept apart. `values_right` says that the Dq and B of the answer are within the tolerance, or that the
bands leave them open: the run picked a right fit. `right` is the verdict of the study, which also asks for C and for
declining what the bands leave open.

The example is chosen by a rule: of the runs that are right with another fit than that of the smallest misfit, the one
that gave up the most misfit (`gap`). `by_model.csv` holds the counts per model.

Falsifier: every run that leaves the smallest misfit answers wrong.
"""

from __future__ import annotations

import pathlib
from collections import Counter

from tsbench_explore.data import Study2
from tsbench_explore.fits import fit_calls, uses_every_band
from tsbench_explore.record import Result

__all__ = ["KINDS", "by_model", "kind", "run"]

KINDS = ("right", "judgment", "calculation")

SAME = 1.0  # cm-1: misfits closer than this count as equal


def _near(a: tuple, b: tuple) -> bool:
    return all(abs(x - y) <= 0.01 * abs(y) for x, y in zip(a, b, strict=True))


def kind(right: bool, values_right: bool) -> str:
    """The color of a run: right, a right fit with C or an open parameter answered wrongly, or a wrong fit."""
    return "right" if right else "judgment" if values_right else "calculation"


def by_model(runs: list[dict], models: list[str]) -> list[dict]:
    """Runs that chose between fits, counted per model and choice.

    Args:
        runs (list[dict]): one row per run with `model`, `took_smallest`, `right` and `values_right`.
        models (list[str]): model ids in the order of the figure; an empty cell gets zeros.

    Returns:
        list[dict]: one row per model and `took_smallest` (models outer, True first) with `n_runs`, `n_right` and
        `n_values_right`.
    """
    return [
        {"model": m, "took_smallest": s, "n_runs": len(x), "n_right": sum(r["right"] for r in x),
         "n_values_right": sum(r["values_right"] for r in x)}
        for m in models
        for s in (True, False)
        for x in [[r for r in runs if (r["model"], r["took_smallest"]) == (m, s)]]
    ]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, seen, runs = study.tasks(), {}, []
    for r in study.rows:
        if r["condition"] != "C" or not r["dq"] or not r["b"]:
            continue
        task = tasks[r["task_id"]]
        found = [f.result for f in fit_calls(study.transcript(r)) if uses_every_band(f, task)]
        fits = [(f["fitted_Dq"], f["fitted_B"], f["rmse_cm1"]) for f in found]
        fits = [f for f in fits if None not in f and f[0] and f[1]]
        answer = (abs(float(r["dq"])), float(r["b"]))
        taken = [f for f in fits if _near(answer, f[:2])]
        if not taken or all(_near(f[:2], fits[0][:2]) for f in fits):
            continue
        gap = min(f[2] for f in taken) - min(f[2] for f in fits)
        key = (r["model"], r["task_id"], r["k_index"])
        seen[key] = [{"model": r["model"], "task_id": r["task_id"], "d": task["d_count"], "system": task["system"],
                      "call": k, "Dq": f[0], "B": f[1], "misfit_cm1": f[2], "taken": f in taken,
                      "right": r["correct"] == "True"} for k, f in enumerate(fits, 1)]
        runs.append(
            {
                "model": r["model"],
                "task_id": r["task_id"],
                "k_index": r["k_index"],
                "took_smallest": gap <= SAME,
                "right": r["correct"] == "True",
                "values_right": all(r[f"verdict_{p}"] in ("within", "value_for_undetermined") for p in ("dq", "b")),
                "undetermined_class": r["class"] == "K5_undetermined",
                "gap_cm1": gap,
            }
        )
    example = max((r for r in runs if r["right"] and not r["took_smallest"]), key=lambda r: r["gap_cm1"])
    case = seen[example["model"], example["task_id"], example["k_index"]]
    per_model = by_model(runs, list(theme.MODELS))
    n = Counter((r["took_smallest"], kind(r["right"], r["values_right"])) for r in runs)
    counts = [{"took_smallest": s, "kind": k, "n_runs": n[s, k]} for s in (True, False) for k in KINDS]
    return Result(
        name="pick_the_fit",
        question="Is the fit with the smallest misfit the right answer?",
        tables={
            "counts.csv": (list(counts[0]), counts),
            "case.csv": (list(case[0]), case),
            "runs.csv": (list(runs[0]), runs),
            "by_model.csv": (list(per_model[0]), per_model),
        },
        figure=figure,
        draws=["case.csv", "by_model.csv"],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme
    from tsbench_explore.answer_atlas import formula

    note, panel = theme.TEXT["note"], theme.TEXT["panel"]
    fig, (left, ax) = theme.figure("double", 76, 1, 2, width_ratios=[1.15, 1])
    case = tables["case.csv"]
    left.plot(
        [r["call"] for r in case],
        [max(r["misfit_cm1"], 1e-3) for r in case],
        color=theme.COLOR["rule"],
        lw=theme.LINE["thin"],
        zorder=1,
    )
    for r in case:
        y = max(r["misfit_cm1"], 1e-3)
        fill = theme.OUTCOMES["right"]["color"] if r["taken"] else theme.COLOR["paper"]
        left.plot(r["call"], y, "o", ms=7, mfc=fill, mec=theme.COLOR["ink"], mew=theme.LINE["data"], zorder=2)
        left.annotate(
            f"$Dq$ {r['Dq']:.0f}, $B$ {r['B']:.0f}",
            (r["call"], y),
            (0, 9 if y > 1 else -9),
            textcoords="offset points",
            ha="center",
            va="bottom" if y > 1 else "top",
            fontsize=note,
        )
    left.set(
        yscale="log",
        ylim=(min(r["misfit_cm1"] for r in case) / 5, 5 * max(r["misfit_cm1"] for r in case)),
        xlim=(0.4, len(case) + 0.6),
        xlabel="Fit returned by the server, in order",
        ylabel="Misfit of the fit (cm$^{-1}$, log scale)",
        xticks=range(1, len(case) + 1),
    )
    who = theme.MODELS[case[0]["model"]]["label"]
    what = formula(case[0]["system"]) if case[0]["system"] else "one spectrum"
    left.set_title(f"1  One run of {who} on {what}, d$^{case[0]['d']}$", fontsize=panel, loc="left")
    _choices(ax, tables["by_model.csv"])
    token = theme.OUTCOMES
    chosen = left.plot([], [], "o", ms=5, mfc=token["right"]["color"], mec=theme.COLOR["ink"])[0]
    other = left.plot([], [], "o", ms=5, mfc=theme.COLOR["paper"], mec=theme.COLOR["ink"])[0]
    fig.legend(
        [chosen, other, *(Patch(**theme.area(token[k])) for k in KINDS)],
        ["fit of the answer", "other fit", "run correct", "correct $Dq$ and $B$, but $C$ or an open value wrong",
         "wrong $Dq$ or $B$"],
        loc="outside lower center",
        ncols=5,
        frameon=False,
        fontsize=note,
    )
    card = theme.Card(
        "Is the fit with the smallest misfit the right answer?",
        "the misfits of one run in order beside all choices, one square per run and one row per model",
        (
            ("scatter of misfit and error", "loses the choice between fits"),
            ("bars of shares", "hide the number of runs per case"),
        ),
    )
    return theme.finish(fig, folder, "pick_the_fit", card)


def _choices(ax, per_model: list[dict]) -> None:
    """Panel 2: per model one square per run, the runs with the smallest misfit in one column, the rest in another.

    Args:
        ax: the axes of the panel.
        per_model (list[dict]): rows of `by_model.csv`.
    """
    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    note, step = theme.TEXT["note"], 4.0
    cells = {(r["model"], r["took_smallest"]): r for r in per_model}
    per_row = 17
    for x, s, head in ((0.0, True, "took the smallest misfit"), (24.5, False, "took another fit")):
        ax.text(x, -0.8, head, va="bottom", fontsize=note)
        for i, m in enumerate(theme.MODELS):
            r = cells[m, s]
            kinds = ["right"] * r["n_right"] + ["judgment"] * (r["n_values_right"] - r["n_right"])
            kinds += ["calculation"] * (r["n_runs"] - r["n_values_right"])
            for k, kind in enumerate(kinds):
                ax.add_patch(square(x + k % per_row, step * i + k // per_row, kind))
            end = x + min(len(kinds), per_row)
            text = f"{r['n_right']} of {r['n_runs']}" if kinds else "–"
            ax.text(end + (0.4 if kinds else 0), step * i + 0.44, text, va="center", fontsize=note)
    ax.set_yticks([step * i + 0.44 for i in range(len(theme.MODELS))], [t["label"] for t in theme.MODELS.values()])
    ax.set_xticks([])
    ax.tick_params(axis="both", which="both", length=0)
    ax.spines[:].set_visible(False)
    ax.grid(False)
    ax.set(xlim=(-0.3, 37), ylim=(step * len(theme.MODELS) - 1, -2.6), aspect="equal", anchor="NW")
    ax.set_title("2  All runs that chose between fits", fontsize=theme.TEXT["panel"], loc="left")
