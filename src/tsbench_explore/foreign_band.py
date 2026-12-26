"""One of four bands does not belong to the complex: what each choice fits, and which choice the answers made.

Data: Dq and B of the 378 runs on the seven tasks whose prompt says that one band does not belong to the complex
(scores.csv, task records). Six of them list three spin-allowed bands and a foreign one. The seventh (K3-10, scored in
the class of tasks with not enough data) lists four bands of any spin and a foreign one, asks for C as well, and its
bands do not determine C. Simulation: for each task the fit of the server to the other bands, leaving out one band at
a time, and the levels at that fit; where C is asked for it is fitted too. An answer made a choice when its Dq and B
agree with that fit within the tolerance of the key (2 and 5 %), whatever it says about C. `open_c.csv` counts what
the runs with the right choice did with the open C: declining it is right, a value is a judgment error.

The bands of these tasks are calculated and rounded to 10 cm-1, so the right choice fits almost exactly. Measured
spectra will not separate the choices as clearly.

Falsifier: with the server, answers choose another band than the foreign one.
"""
from __future__ import annotations

import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.levels import levels, match
from tsbench_explore.reading import FOREIGN
from tsbench_explore.record import Result

__all__ = ["by_model", "choice", "open_c", "run"]


def choice(dq: float | None, b: float | None, fits: list[dict], tolerance: dict[str, float]) -> str:
    """The band an answer left out, "other" when it matches no fit, "none" without values.

    Args:
        dq (float | None): the answered Dq.
        b (float | None): the answered B.
        fits (list[dict]): one row per left out band with `left_out_cm1`, `Dq` and `B`.
        tolerance (dict[str, float]): the relative tolerance of the key for "Dq" and "B".

    Raises:
        ValueError: Two fits lie within the tolerance of the answer.
    """
    if not dq or not b:
        return "none"
    near = [f for f in fits if abs(dq / f["Dq"] - 1) <= tolerance["Dq"] and abs(b / f["B"] - 1) <= tolerance["B"]]
    if len(near) > 1:
        raise ValueError(f"Dq {dq}, B {b}: matches {len(near)} fits")
    return f"without {near[0]['left_out_cm1']:.0f}" if near else "other"


def by_model(runs: list[dict], right: set[tuple[str, str]], models: list[str]) -> list[dict]:
    """Runs over all spectra counted per model and condition by what they left out.

    Args:
        runs (list[dict]): rows of `runs.csv`.
        right (set[tuple[str, str]]): per task id the choice that leaves out the foreign band.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per model and condition with `n_runs` and its parts `n_foreign_left_out`,
            `n_own_left_out` (a band of the complex), `n_other` and `n_none`.
    """
    out = []
    for m in models:
        for c in CONDITIONS:
            s = [r for r in runs if (r["model"], r["condition"]) == (m, c)]
            n = {"foreign_left_out": sum((r["task_id"], r["left_out"]) in right for r in s),
                 "other": sum(r["left_out"] == "other" for r in s), "none": sum(r["left_out"] == "none" for r in s)}
            out.append({"model": m, "condition": c, "n_runs": len(s), "n_foreign_left_out": n["foreign_left_out"],
                        "n_own_left_out": len(s) - sum(n.values()), "n_other": n["other"], "n_none": n["none"]})
    return out


def open_c(rows: list[dict], left_out: dict[str, str], right: set[tuple[str, str]]) -> list[dict]:
    """What the runs did with a C that the bands leave open, per task and condition.

    Args:
        rows (list[dict]): rows of scores.csv on the tasks with an open C.
        left_out (dict[str, str]): the choice of each run by run id.
        right (set[tuple[str, str]]): per task id the choice that leaves out the foreign band.

    Returns:
        list[dict]: per task and condition `n_runs`, the runs with the right choice (`n_foreign_left_out`) and, of
            these, those that declined C (`n_C_declined`) and those that stated a value (`n_C_stated`).
    """
    out = []
    for i in sorted({r["task_id"] for r in rows}):
        for c in CONDITIONS:
            s = [r for r in rows if (r["task_id"], r["condition"]) == (i, c)]
            hit = [r["verdict_c"] for r in s if (i, left_out[r["run_id"]]) in right]
            out.append({"task_id": i, "condition": c, "n_runs": len(s), "n_foreign_left_out": len(hit),
                        "n_C_declined": hit.count("correct_abstention"),
                        "n_C_stated": hit.count("value_for_undetermined")})
    return out


def _fit(task: dict, bands: list[float]) -> tuple[dict, list[float]]:
    """The fit of the server to `bands` and the levels at it that the bands are read as.

    Args:
        task (dict): the task record; only where it asks for C is C fitted and are spin-forbidden levels allowed.
        bands (list[float]): the bands without the one left out.

    Returns:
        tuple[dict, list[float]]: Dq, B, C (None when not fitted) and the misfit; the level energies in cm-1.
    """
    from tsbench_explore.simulate import fit_spectrum

    d, with_c = task["d_count"], "C" in task["required"]
    f = fit_spectrum(d, bands, include_spin_forbidden=True, fit_c=True) if with_c else fit_spectrum(d, bands)
    ground, found = levels(d, f.Dq, f.B, f.C if with_c else 4.5 * f.B)
    if with_c:
        at = [found[j][0] for j in match(bands, [None] * len(bands), ground, found)]
    else:
        at = [e for e, n in found if n[0] == ground[0] and e > 1][:3]
    return {"Dq": float(f.Dq), "B": float(f.B), "C": float(f.C) if with_c else None,
            "misfit_cm1": float(f.rmse_cm1)}, at


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    refs = study.references()
    fits, runs, lines, open_tasks, left_out = [], [], [], set(), {}
    for i, t in sorted(study.tasks().items()):
        if FOREIGN not in t["prompt"]:
            continue
        bands = sorted(t["bands_cm1"])
        foreign = [b for b in bands if b not in refs[i]["fitted_bands_cm1"]]
        if len(foreign) != 1:
            raise ValueError(f"{i}: {len(foreign)} foreign bands")
        if "C" in t["undetermined"]:
            open_tasks.add(i)
        mine = []
        for out in bands:
            values, at = _fit(t, [b for b in bands if b != out])
            mine.append({"task_id": i, "d": t["d_count"], "left_out_cm1": out, "foreign": out == foreign[0],
                         **{k: values[k] for k in ("Dq", "B", "misfit_cm1", "C")}})
            lines += [{"task_id": i, "left_out_cm1": out, "level_cm1": e} for e in at]
        fits += mine
        left_out |= {r["run_id"]: choice(float(r["dq"]) if r["dq"] else None, float(r["b"]) if r["b"] else None, mine,
        t["tolerance"])
                     for r in study.rows if r["task_id"] == i}
        runs += [{"task_id": i, "condition": r["condition"], "model": r["model"], "k_index": r["k_index"],
                  "left_out": left_out[r["run_id"]], "correct": r["correct"]}
                 for r in study.rows if r["task_id"] == i]
    counts = []
    for i in sorted({f["task_id"] for f in fits}):
        for what in [*(f"without {f['left_out_cm1']:.0f}" for f in fits if f["task_id"] == i), "other", "none"]:
            counts.append({"task_id": i, "left_out": what, **{
                f"n_{c}": sum((r["task_id"], r["condition"], r["left_out"]) == (i, c, what) for r in runs)
                for c in CONDITIONS}})
    right = {(f["task_id"], f"without {f['left_out_cm1']:.0f}") for f in fits if f["foreign"]}
    total = [{"condition": c, "n_runs": sum(r["condition"] == c for r in runs),
              "n_foreign_left_out": sum((r["task_id"], r["left_out"]) in right for r in runs if r["condition"] == c)}
             for c in CONDITIONS]
    tables = {"fits.csv": fits, "levels.csv": lines, "counts.csv": counts, "total.csv": total, "runs.csv": runs,
              "by_model.csv": by_model(runs, right, list(theme.MODELS)),
              "open_c.csv": open_c([r for r in study.rows if r["task_id"] in open_tasks], left_out, right)}
    return Result(
        name="foreign_band",
        question="Do the models find the band that does not belong to the complex?",
        tables={k: (list(v[0]), v) for k, v in tables.items()},
        figure=figure, draws=["fits.csv", "levels.csv", "counts.csv", "by_model.csv", "open_c.csv"],
        notes=["Calculated spectra: the right choice fits almost exactly."],
        simulation={"function": "tanabesugano.mcp._compute.fit_spectrum and compute_point",
                    "input": f"each of {len({f['task_id'] for f in fits})} spectra with one of its bands left out",
                    "output": "fits.csv, levels.csv"},
    )


SQUARES = {"n_foreign_left_out": "right", "n_own_left_out": "wrong", "n_other": "calculation", "n_none": "none"}


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    ink, muted, rule, grid = (theme.COLOR[k] for k in ("ink", "muted", "rule", "grid"))
    label, note, thin = theme.TEXT["label"], theme.TEXT["note"], theme.LINE["thin"]
    good, bad = (theme.text_color(theme.OUTCOMES[k]) for k in ("right", "calculation"))
    ids = sorted({f["task_id"] for f in tables["fits.csv"]})
    lines = (len(ids) + 1) // 2
    fig, axs = theme.figure("double", 228, lines + 1, 2, height_ratios=[*[1] * (lines - 1), 1.13, 0.8])
    for a in axs[lines]:
        a.remove()
    _models(fig.add_subplot(axs[lines, 0].get_gridspec()[lines, :]), tables["by_model.csv"], len(ids))
    _what_c(axs[lines - 1, 1], tables["open_c.csv"])
    is_open = {r["task_id"] for r in tables["open_c.csv"]}
    for ax, i in zip(axs[:lines].ravel()[: len(ids)], ids, strict=True):
        fits = [f for f in tables["fits.csv"] if f["task_id"] == i]
        counts = {r["left_out"]: r for r in tables["counts.csv"] if r["task_id"] == i}
        top = max(f["left_out_cm1"] for f in fits)
        for y, f in enumerate(fits):
            color = good if f["foreign"] else bad
            ax.plot([0, 1.14], [y, y], color=grid, lw=thin, zorder=0)
            for other in fits:
                b, out = other["left_out_cm1"] / top, other is f
                ax.plot([b, b], [y - 0.3, y + 0.3], color=rule if out else ink, lw=1,
                        ls=(0, (1.5, 1.5)) if out else "-")
            for e in (r["level_cm1"] / top for r in tables["levels.csv"]
                      if (r["task_id"], r["left_out_cm1"]) == (i, f["left_out_cm1"])):
                ax.plot(min(e, 1.14), y, "o" if e <= 1.14 else ">", ms=3.2, color=color, mew=0, zorder=3)
            ax.text(-0.03, y, f"without {f['left_out_cm1']:.0f}", ha="right", va="center", fontsize=note,
                    fontweight="bold" if f["foreign"] else "normal")
            ax.text(1.35, y, f"{f['misfit_cm1']:.0f}", ha="right", va="center", fontsize=note)
        rows = [f"without {f['left_out_cm1']:.0f}" for f in fits] + ["other", "none"]
        for y, what in enumerate(rows):
            for k, c in enumerate(CONDITIONS):
                n = counts[what][f"n_{c}"]
                hit = y < len(fits) and fits[y]["foreign"]
                ax.text(1.52 + 0.18 * k, y, n or "·", ha="center", va="center", fontsize=label if n else note,
                        color=good if hit and n else ink if n else muted, fontweight="bold" if hit else "normal")
        ax.text(1.35, len(fits), "other values", ha="right", va="center", fontsize=note, color=muted)
        ax.text(1.35, len(fits) + 1, "no values", ha="right", va="center", fontsize=note, color=muted)
        head = f"{i[5:7]}-{i[-2:]}, d$^{fits[0]['d']}$" + ("\n$C$ open" if i in is_open else "")
        ax.text(-0.42, -1.15, head, fontsize=theme.TEXT["panel"], va="center", linespacing=1.2)
        ax.text(0.6, -1.15, "bands and fitted levels", fontsize=note, ha="center", va="center")
        ax.text(1.35, -1.15, "misfit\n(cm$^{-1}$)", fontsize=note, ha="right", va="center", linespacing=1.1)
        for k, name in enumerate(("no\ntools", "shell", "server")):
            ax.text(1.52 + 0.18 * k, -1.15, name, fontsize=note, ha="center", va="center", linespacing=1.1)
        ax.set(xlim=(-0.45, 1.98), ylim=(len(fits) + 1.6, -1.9))
        ax.axis("off")
    handles = [fig.axes[0].plot([], [], "o", ms=3.2, mew=0, color=c)[0] for c in (good, bad)]
    handles.append(fig.axes[0].plot([], [], color=rule, lw=1, ls=(0, (1.5, 1.5)))[0])
    handles += [Patch(**theme.area(theme.OUTCOMES[k])) for k in (*SQUARES.values(), "judgment")]
    fig.legend(handles=handles, labels=["fit without the foreign band", "fit without a band of the complex",
                                        "band left out", "run without the foreign band", "run without a band of the "
                                        "complex",
                                        "run with other values",
                                        "run without values", "run with a value for the open $C$"],
               ncols=4, frameon=False, loc="outside lower center", fontsize=note, columnspacing=1.4)
    card = theme.Card(
        "Do the models find the band that does not belong to the complex?",
        "each spectrum with one band left out at a time, beside the answers that made this choice",
        (
            ("share right per task", "does not show what makes the task solvable"),
            ("misfit against choice as a line chart", "the choices have no order"),
        ),
    )
    files = theme.save(fig, folder / "foreign_band", card)
    __import__("matplotlib.pyplot").pyplot.close(fig)
    return files


def _what_c(ax, rows: list[dict]) -> None:
    """What the runs that left out the foreign band did with the C the bands leave open, one row per condition.

    Args:
        ax: the axes of the block.
        rows (list[dict]): rows of `open_c.csv` of one task.
    """
    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    note, label = theme.TEXT["note"], theme.TEXT["label"]
    task = rows[0]["task_id"]
    for y, r in enumerate(rows):
        kinds = ["right"] * r["n_C_declined"] + ["judgment"] * r["n_C_stated"]
        for k, outcome in enumerate(kinds):
            ax.add_patch(square(k, 2.6 * y, outcome))
        ax.text(-0.6, 2.6 * y + 0.44, theme.CONDITIONS[r["condition"]]["label"], ha="right", va="center",
                fontsize=label)
        ax.text(0, 2.6 * y + 1.05, f"$C$ declined {r['n_C_declined']}, stated {r['n_C_stated']}", va="top",
                fontsize=note)
    ax.text(-6.5, -1.6, f"{task[5:7]}-{task[-2:]}, runs with $Dq$ and $B$ correct", va="bottom",
            fontsize=theme.TEXT["panel"])
    ax.text(0, -0.4, "declining $C$ is correct, a value is wrong", va="bottom", fontsize=note)
    ax.set(xlim=(-6.5, 19), ylim=(9.5, -3.2), aspect="equal")
    ax.axis("off")


def _models(ax, rows: list[dict], n_spectra: int) -> None:
    """The runs of all spectra as squares: one row per model, one column per condition, with the count k of n.

    Args:
        ax: the axes of the block.
        rows (list[dict]): rows of `by_model.csv`.
        n_spectra (int): spectra the rows add up, for the title.
    """
    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    models, wide = list(theme.MODELS), 28
    for r in rows:
        x, y = wide * CONDITIONS.index(r["condition"]), models.index(r["model"]) * 1.45
        kinds = [outcome for column, outcome in SQUARES.items() for _ in range(r[column])]
        for k, outcome in enumerate(kinds):
            ax.add_patch(square(x + k, y, outcome))
        ax.text(x + r["n_runs"] + 0.4, y + 0.44, f"{r['n_foreign_left_out']} of {r['n_runs']}", va="center",
                fontsize=theme.TEXT["note"])
        if r["condition"] == CONDITIONS[0]:
            ax.text(-0.6, y + 0.44, theme.MODELS[r["model"]]["label"], ha="right", va="center",
                    fontsize=theme.TEXT["label"])
    for k, token in enumerate(theme.CONDITIONS.values()):
        ax.text(wide * k, -0.5, token["label"], va="bottom", fontsize=theme.TEXT["label"])
    ax.text(-6, -2.5, f"All {n_spectra} spectra, by model", va="bottom", fontsize=theme.TEXT["panel"])
    ax.set(xlim=(-6, 3 * wide - 2), ylim=(8.3, -4), aspect="equal")
    ax.axis("off")
