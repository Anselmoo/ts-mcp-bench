"""Eighteen runs on one spectrum, step by step: what the server returned and what the model answered.

Data: the server calls on K4-07 (d7, near the crossover; 18 runs) in order, with the misfit of every returned fit
(transcripts), and the verdict (scores.csv). A fit is nearly exact when its misfit is below `GOOD` and it used all four
bands. A fit of two bands with two free parameters is always exact and says nothing.

The spectrum was picked by hand after the study.

Falsifier: the share right is the same with and without a nearly exact fit among the replies.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import Study2
from tsbench_explore.fits import FIT_TOOL, fit_calls, uses_every_band
from tsbench_explore.record import Result
from tsbench_explore.tool_circle import PREFIX

__all__ = ["run"]

TASK = "S2-C-K4_crossover_freeC-07"
GOOD = 1.5  # cm-1: a misfit that prints as 0 or 1
SHOWN = 14


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    steps, runs, task = [], [], study.tasks()[TASK]
    order = list(theme.MODELS)
    for r in sorted(
        (r for r in study.rows if r["task_id"] == TASK and r["condition"] == "C"),
        key=lambda r: (order.index(r["model"]), r["k_index"]),
    ):
        tr = study.transcript(r)
        fits = {f.call_id: f for f in fit_calls(tr)}
        mine = []
        for u in tr.tool_uses:
            if not u["name"].startswith(PREFIX):
                continue
            f = fits.get(u["id"])
            kind = "other tool" if u["name"] != FIT_TOOL else "fit" if f.result else "no fit returned"
            mine.append(
                {
                    "model": r["model"],
                    "k_index": r["k_index"],
                    "step": len(mine) + 1,
                    "kind": kind,
                    "misfit_cm1": f.result["rmse_cm1"] if kind == "fit" else None,
                    "n_bands": f.n_bands if kind == "fit" else None,
                    "every_band": uses_every_band(f, task) if kind == "fit" else None,
                }
            )
        steps += mine
        seen = [s["misfit_cm1"] for s in mine if s["every_band"]]
        runs.append(
            {
                "model": r["model"],
                "k_index": r["k_index"],
                "n_steps": len(mine),
                "best_misfit_every_band": min(seen, default=None),
                "saw_good_fit": bool(seen) and min(seen) < GOOD,
                "right": r["correct"] == "True",
            }
        )
    counts = [
        {
            "saw_good_fit": g,
            "n_runs": sum(r["saw_good_fit"] == g for r in runs),
            "n_right": sum(r["right"] for r in runs if r["saw_good_fit"] == g),
        }
        for g in (True, False)
    ]
    return Result(
        name="run_strips",
        question="What separates the right from the wrong runs on one hard spectrum?",
        tables={
            "steps.csv": (list(steps[0]), steps),
            "runs.csv": (list(runs[0]), runs),
            "counts.csv": (list(counts[0]), counts),
        },
        figure=figure,
        draws=["steps.csv", "runs.csv"],
        notes=["One task, picked by hand after the study."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme

    fig, ax = theme.figure("double", 104)
    cells = {"nearly exact": theme.SHARE[4], "every band": theme.SHARE[1], "part": theme.COLOR["grid"],
             "other": theme.COLOR["paper"]}
    note, thin, edge = theme.TEXT["note"], theme.LINE["thin"], theme.COLOR["rule"]
    y, last = 0.0, None
    for r in tables["runs.csv"]:
        y -= 1 if r["model"] == last else 1.6
        if r["model"] != last:
            ax.text(
                -0.3, y - 1, theme.MODELS[r["model"]]["label"], ha="right", va="center", fontsize=theme.TEXT["label"]
            )
        last = r["model"]
        mine = [s for s in tables["steps.csv"] if (s["model"], s["k_index"]) == (r["model"], r["k_index"])]
        for s in mine[:SHOWN]:
            x, fit = s["step"], s["kind"] == "fit"
            good = fit and s["every_band"] and s["misfit_cm1"] < GOOD
            fill = cells["nearly exact"] if good else cells["every band"] if s["every_band"] else cells["part"]
            fill = fill if fit else cells["other"]
            ax.add_patch(Rectangle((x - 0.96, y - 0.42), 0.92, 0.84, facecolor=fill, edgecolor=edge, linewidth=thin))
            ax.text(
                x - 0.5,
                y,
                f"{s['misfit_cm1']:.0f}" if fit else "·" if s["kind"] == "other tool" else "none",
                ha="center",
                va="center",
                fontsize=note,
                color=theme.COLOR["paper" if good else "ink"],
            )
        x = min(len(mine), SHOWN)
        if len(mine) > SHOWN:
            ax.text(x + 0.12, y, f"+{len(mine) - SHOWN}", va="center", fontsize=note)
            x += 0.8
        fill = {k: v for k, v in theme.area(theme.OUTCOMES["right" if r["right"] else "wrong"]).items() if k != "label"}
        ax.add_patch(Rectangle((x + 0.25, y - 0.42), 1.3, 0.84, **fill))
        ax.text(x + 0.9, y, "correct" if r["right"] else "wrong", ha="center", va="center", fontsize=note)
    ax.set(xlim=(-1.6, SHOWN + 2.6), ylim=(y - 0.6, -0.6))
    ax.axis("off")
    n_runs = len(tables["runs.csv"])
    names = ("fit of all bands, misfit 0 or 1 cm$^{-1}$", "other fit of all bands", "fit of fewer bands",
             "other tool, or no fit")
    fig.legend([Rectangle((0, 0), 1, 1, facecolor=c, edgecolor=edge, linewidth=thin) for c in cells.values()], names,
               loc="outside lower center", ncols=4, frameon=False, fontsize=note)
    ax.set_title(f"One $d^7$ spectrum, {n_runs} runs with the server", fontsize=theme.TEXT["panel"])
    card = theme.Card(
        "What separates the right from the wrong runs on one hard spectrum?",
        "one strip per run with the returned misfit in every cell",
        (
            ("mean number of calls", "hides what came back"),
            ("table of runs", "the pattern is a sequence"),
        ),
    )
    return theme.finish(fig, folder, "run_strips", card)
