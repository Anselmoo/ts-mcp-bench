"""One spectrum, [Ni(H2O)6]2+: what the server returns with and without level names, and what the runs answered.

Data: the 18 runs of task K3-03 under condition C; their `ts_fit_spectrum` calls and answers. Simulation: the fit tool
of the server on the four bands, once with the level names and once without, and the levels at both fits.
A run named the levels when one of its fit calls passed a name for each of the four bands. `told` is what the server
said about C: one value (names sent), undetermined (four bands without names, C fitted), or not asked.

The models chose whether to name the levels; nobody assigned it to them. The table shows an association, and naming
goes with the model. Only a new experiment that prescribes the names could show the cause.

Falsifier: a run that named the four levels is wrong, or one that did not is right.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import Study2
from tsbench_explore.fits import FIT_TOOL, fit_calls
from tsbench_explore.levels import levels, match, require_octahedral
from tsbench_explore.record import Result

__all__ = ["run"]

TASK = "S2-C-K3_fullspectrum-03"
NAMES = {8500.0: "3_T_2#0", 13500.0: "3_T_1#0", 15400.0: "1_E#0", 25300.0: "3_T_1#1"}  # the reference assignment
NOTE = {15400.0: "shoulder"}


def _near(value, target: float) -> bool:
    return value not in (None, "") and abs(float(value) - target) <= 0.01 * target


def run(study: Study2) -> Result:
    from tsbench_explore.simulate import fit_spectrum

    tasks, bands = study.tasks(), sorted(NAMES)
    require_octahedral(tasks, TASK)
    if sorted(tasks[TASK]["bands_cm1"]) != bands:
        raise ValueError(f"{TASK}: other bands than expected")
    kw = {"include_spin_forbidden": True, "fit_c": True}
    fits, ladder = [], []
    for side, labels in (("with names", [NAMES[b] for b in bands]), ("without names", None)):
        f = fit_spectrum(8, bands, **kw, **({"band_labels": labels} if labels else {}))
        dq, b, c = (float(getattr(f, p)) for p in ("Dq", "B", "C"))
        fits.append({"fit": side, "Dq": dq, "B": b, "C": c, "rmse_cm1": float(f.rmse_cm1)})
        ground, found = levels(8, dq, b, c)
        if labels:
            index = [[t for _e, t in found].index(name) for name in labels]
        else:
            index = match(bands, [None] * 4, ground, found)
        ladder += [
            {
                "fit": side,
                "e_cm1": e,
                "term": t,
                "spin_allowed": t[0] == ground[0],
                "band_cm1": bands[index.index(j)] if j in index else None,
            }
            for j, (e, t) in enumerate(found)
        ]
    runs = []
    for r in study.rows:
        if r["task_id"] != TASK or r["condition"] != "C":
            continue
        tr = study.transcript(r)
        named = any(
            u["name"] == FIT_TOOL and len(n := u["input"].get("band_labels") or []) == 4 and all(n)
            for u in tr.tool_uses
        )
        asked = any(f.result and f.result["C_source"] == "undetermined" for f in fit_calls(tr))
        got = any(
            f.result and _near(f.result["fitted_C"], fits[1]["C"]) and _near(f.result["fitted_B"], fits[1]["B"])
            for f in fit_calls(tr)
        )
        runs.append(
            {
                "model": r["model"],
                "k_index": r["k_index"],
                "named_levels": named,
                "told": "fitted" if named else "undetermined" if asked else "not asked",
                "right_Dq_B": r["verdict_dq"] == r["verdict_b"] == "within",
                "got_unnamed_best_fit": got,
                "answer_Dq": r["dq"],
                "answer_B": r["b"],
                "answer_C": r["c"],
                "correct": r["correct"],
                "answered_unnamed_best_fit": _near(r["c"], fits[1]["C"]),
            }
        )
    groups = [
        {
            "named_levels": n,
            "n_runs": len(s),
            "n_right": sum(r["correct"] == "True" for r in s),
            "n_without_C": sum(r["answer_C"] == "" for r in s),
            "n_got_unnamed_best_fit": sum(r["got_unnamed_best_fit"] for r in s),
            "n_answered_unnamed_best_fit": sum(r["answered_unnamed_best_fit"] for r in s),
        }
        for n in (True, False)
        for s in [[r for r in runs if r["named_levels"] == n]]
    ]
    told = [
        {
            "told": k,
            "n_runs": len(s),
            "n_right": sum(r["correct"] == "True" for r in s),
            "n_right_Dq_B": sum(r["right_Dq_B"] for r in s),
        }
        for k in ("fitted", "undetermined", "not asked")
        for s in [[r for r in runs if r["told"] == k]]
    ]
    observed = [{"band_cm1": b, "note": NOTE.get(b, "")} for b in bands]
    return Result(
        name="named_levels",
        question="Why did half of the runs find no C for the nickel complex?",
        tables={
            "runs.csv": (list(runs[0]), runs),
            "groups.csv": (list(groups[0]), groups),
            "told.csv": (list(told[0]), told),
            "fits.csv": (list(fits[0]), fits),
            "levels.csv": (list(ladder[0]), ladder),
            "bands.csv": (["band_cm1", "note"], observed),
        },
        figure=figure,
        draws=["runs.csv", "told.csv", "fits.csv", "levels.csv", "bands.csv"],
        notes=["Association, not cause: the models chose whether to name the levels."],
        simulation={
            "function": "tanabesugano.mcp._compute.fit_spectrum and compute_point",
            "input": "d8, bands 8500, 13500, 15400, 25300 cm-1, C free, with and without level names",
            "output": "fits.csv, levels.csv",
        },
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.levels import symbol
    from tsbench_explore.shapes import readings, runs_as_marks

    label, note, panel = (theme.TEXT[k] for k in ("label", "note", "panel"))
    fits = {f["fit"]: f for f in tables["fits.csv"]}
    ladder, told = tables["levels.csv"], tables["told.csv"]
    fig, (ax, bx) = theme.figure("double", 82, 1, 2, width_ratios=[1.25, 1])
    sides, xs = ("without names", "with names"), (0.75, 2.25)
    bands = [
        {"band_cm1": b["band_cm1"], "text": f"{b['band_cm1']:.0f}" + (" shoulder" if b["note"] else "")}
        for b in tables["bands.csv"]
    ]
    readings(ax, bands, [[r for r in ladder if r["fit"] == s and r["band_cm1"]] for s in sides], xs, 28000,
             gerade=True)
    for x, s, head in zip(xs, sides, ("Assignment 1", "Assignment 2"), strict=True):
        f = fits[s]
        ax.text(x, 30800, head, ha="center", fontsize=panel)
        ax.text(x, 28900, f"$C$ = {f['C']:.0f} cm$^{{-1}}$", ha="center", fontsize=label)
        ax.text(x, 3700, f"root-mean-square\ndeviation {f['rmse_cm1']:.0f} cm$^{{-1}}$", ha="center", fontsize=note)
    low = next(r for r in ladder if r["fit"] == sides[0] and r["term"] == "1_E#0")
    ax.plot(
        [xs[0] - 0.3, xs[0] + 0.1],
        [low["e_cm1"]] * 2,
        lw=2 * theme.LINE["strong"],
        solid_capstyle="butt",
        color=theme.text_color(theme.OUTCOMES["calculation"]),
    )
    early = f"{symbol(low['term'], gerade=True)} already here"
    ax.text(xs[0], low["e_cm1"] - 500, early, ha="center", va="top", fontsize=note)
    ax.text(-0.9, 34000, "Four bands of [Ni(H$_2$O)$_6$]$^{2+}$ (cm$^{-1}$), two assignments", fontsize=panel)
    ax.set(xlim=(-0.95, 2.95), ylim=(3600, 35500))
    ax.axis("off")
    text = {
        "fitted": ("Every band was sent with its name", f"server: $C$ = {fits['with names']['C']:.0f} cm$^{{-1}}$"),
        "undetermined": (
            "Four bands without names, $C$ asked for",
            f"server: $C$ is {fits[sides[0]]['C']:.0f} or {fits[sides[1]]['C']:.0f}, undetermined",
        ),
        "not asked": ("No names, $C$ not asked for", "server: uses its default $C$"),
    }
    bx.text(0, 34000, "What the 18 runs with the server did", fontsize=panel)
    for y, g in zip((30300, 20300, 10300), told, strict=True):
        first, second = text[g["told"]]
        bx.text(0, y, first, fontsize=label)
        runs_as_marks(bx, 0.03, y - 2100, [r for r in tables["runs.csv"] if r["told"] == g["told"]], 0.075)
        bx.text(0, y - 4700, second, fontsize=note)
        bx.text(1, y - 2100, f"{g['n_right']} of {g['n_runs']} correct", ha="right", va="center", fontsize=panel)
    bx.set(xlim=(-0.02, 1.02), ylim=(3600, 35500))
    bx.axis("off")
    handles = [bx.plot([], [], ls="none", **theme.mark(t))[0] for t in theme.MODELS.values()]
    fig.legend(handles=handles, loc="outside lower center", ncols=6, frameon=False, fontsize=note)
    card = theme.Card(
        "Why did half of the runs find no C for the nickel complex?",
        "the two assignments on the observed bands, beside what the runs sent and got back",
        (
            ("two full ladders", "eleven levels per side hide the four that matter"),
            ("table", "hides which band moves to which level"),
        ),
    )
    return theme.finish(fig, folder, "named_levels", card)
