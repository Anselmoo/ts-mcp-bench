"""Shell against server: which runs are won, which are lost, and how precise the stated values are.

Data: outcome, class and verdict of every run with the shell and with the server (scores.csv).

The condition was set by the design: the same models got the same tasks three times with a shell and with the server.
The difference in right runs between them is therefore an effect of the condition. `causes.csv` splits it without a
rest: every run is right, a calculation error, a judgment error or without an answer (`error_stages.outcome`; a run
with both errors counts as a calculation error), so

    right(server) - right(shell) = sum over the three kinds of [n(shell) - n(server)]

`other_rule.csv` is the same split under the other rule for a run with both errors, which then counts as a judgment
error (`error_stages.outcome`). `without_k5_02.csv` leaves out K5-02 (d9, outside the range of the server). The figure
draws `causes.csv`.

`classes.csv` splits the same difference by class of task. The split says through which kind of error the effect runs.
It does not say why a model declines. No single model was a preregistered test, so no interval is given here.

`precision.csv` counts the stated values of Dq, B and C within the tolerance; a stated interval counts as outside when
it misses the reference, is too wide or has no width. A condition in which a model declines more
could look precise because it skips hard spectra; so the comparison uses only pairs of task and parameter for which
both conditions state a value, and all stated values stand beside it.

Falsifier: with the server fewer of the stated values lie within the tolerance than with the shell.
"""

from __future__ import annotations

import pathlib
from collections import defaultdict

from tsbench_explore.data import Study2
from tsbench_explore.error_stages import CALCULATION, outcome
from tsbench_explore.record import Result

__all__ = ["causes", "classes", "precision", "run"]

NOT_COVERED = "S2-C-K5_undetermined-02"  # d9
KINDS = ("calculation", "judgment", "none")
STATED = {"within"} | CALCULATION  # a value or an interval was stated; a series with members that differ is left out


def causes(runs: list[dict], models: list[str]) -> list[dict]:
    """Per model and kind of error: runs with the shell, with the server, and won by the server (negative: lost)."""
    out = []
    for m in models:
        for k in ("right", *KINDS):
            n = {c: sum((r["model"], r["condition"], r["outcome"]) == (m, c, k) for r in runs) for c in "BC"}
            won = n["C"] - n["B"] if k == "right" else n["B"] - n["C"]
            out.append({"model": m, "outcome": k, "n_shell": n["B"], "n_server": n["C"], "n_won": won})
        *_, right, calc, judg, none = (r["n_won"] for r in out)
        if right != calc + judg + none:
            raise ValueError(f"{m}: the kinds of error do not add up to the difference in right runs")
    return out


def classes(runs: list[dict], models: list[str]) -> list[dict]:
    """Per model and class of task: runs right with the shell and with the server."""
    out = []
    for m in models:
        for k in sorted({r["class"] for r in runs}):
            s = {c: [r["outcome"] == "right" for r in runs if (r["model"], r["condition"], r["class"]) == (m, c, k)]
                 for c in "BC"}
            out.append({"model": m, "class": k, "n_runs": len(s["C"]), "n_shell": sum(s["B"]),
                        "n_server": sum(s["C"]), "n_won": sum(s["C"]) - sum(s["B"])})
    return out


def precision(runs: list[dict], models: list[str]) -> list[dict]:
    """Per model and condition: stated values within the tolerance, all of them and only the pairs both state."""
    out = []
    for m in models:
        cells = defaultdict(lambda: {"B": [], "C": []})
        for r in runs:
            if r["model"] == m:
                for p in ("dq", "b", "c"):
                    if r[f"verdict_{p}"] in STATED:
                        cells[r["task_id"], p][r["condition"]].append(r[f"verdict_{p}"] == "within")
        both = [v for v in cells.values() if v["B"] and v["C"]]
        for c in "BC":
            every, paired = ([x for v in s for x in v[c]] for s in (cells.values(), both))
            out.append({"model": m, "condition": c, "n_stated": len(every), "n_within": sum(every),
                        "n_pairs": len(both), "n_stated_paired": len(paired), "n_within_paired": sum(paired),
                        "share_within_paired": sum(paired) / len(paired) if paired else None})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    keep = ("run_id", "model", "condition", "task_id", "class", "verdict_dq", "verdict_b", "verdict_c")
    runs = [{k: r[k] for k in keep} | {"outcome": outcome(r)} for r in study.rows if r["condition"] in "BC"]
    models = list(theme.MODELS)
    second = [{k: r[k] for k in ("model", "condition")} | {"outcome": outcome(r, both="judgment")}
              for r in study.rows if r["condition"] in "BC"]
    tables = {"causes.csv": causes(runs, models), "other_rule.csv": causes(second, models),
              "without_k5_02.csv": causes([r for r in runs if r["task_id"] != NOT_COVERED], models),
              "classes.csv": classes(runs, models),
              "precision.csv": precision(runs, models)}
    return Result(
        name="won_and_lost", question="Where does the difference between shell and server come from?",
        tables={k: (list(x[0]), x) for k, x in tables.items()}, figure=figure,
        draws=["causes.csv", "classes.csv", "precision.csv"],
        notes=["The condition was set by the design; the split by kind of error is bookkeeping, not a mechanism.",
               "No interval and no test for single models: they were not preregistered."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme
    from tsbench_explore.class_radar import CLASSES

    note, panel, ink = theme.TEXT["note"], theme.TEXT["panel"], theme.COLOR["ink"]
    names = {m: t["label"] for m, t in theme.MODELS.items()}
    fig, axs = theme.figure("double", 132, 2, 2, width_ratios=[1.7, 1], height_ratios=[1, 1.1])
    ax, bx = axs[0]
    for a in axs[1]:
        a.remove()
    cx = fig.add_subplot(axs[1, 0].get_gridspec()[1, :])

    won = {(r["model"], r["outcome"]): r["n_won"] for r in tables["causes.csv"]}
    for i, m in enumerate(names):
        ends = {1: 0, -1: 0}
        for k in KINDS:
            v = won[m, k]
            if not v:
                continue
            side = 1 if v > 0 else -1
            ax.barh(i, v, left=ends[side], height=0.56, **theme.area(theme.OUTCOMES[k]))
            if abs(v) >= 10:
                ax.text(ends[side] + v / 2, i, f"{v:+d}".replace("-", "−"), ha="center", va="center", fontsize=note)
            ends[side] += v
        ax.text(ends[1] + 3, i, f"{won[m, 'right']:+d}".replace("-", "−"), va="center", fontsize=panel)
    ax.axvline(0, color=ink, lw=theme.LINE["thin"])
    ax.set(ylim=(5.6, -0.6), xlim=(-28, 128), yticks=range(6),
           xlabel="Runs won (+) or lost (−) with the server, of 159")
    ax.set_yticklabels(list(names.values()))
    ax.tick_params(axis="y", which="both", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_title("1  Server against shell, by kind of error", fontsize=panel, loc="left")

    cell = {(r["model"], r["condition"]): r for r in tables["precision.csv"]}
    for i, m in enumerate(names):
        x = {c: 100 * cell[m, c]["share_within_paired"] for c in "BC"}
        bx.plot([x["B"], x["C"]], [i, i], color=theme.COLOR["rule"], lw=theme.LINE["thin"], zorder=1)
        for c in "BC":
            bx.plot(x[c], i, ls="none", **theme.mark(theme.CONDITIONS[c]), zorder=2)
    bx.set(ylim=(5.6, -0.6), xlim=(30, 104), yticks=range(6), xlabel="Stated values within the tolerance (%)")
    bx.set_yticklabels(list(names.values()))
    bx.tick_params(axis="y", which="both", length=0)
    bx.set_title("2  Precision of the values", fontsize=panel, loc="left")

    grid = {(r["model"], r["class"]): r for r in tables["classes.csv"]}
    step = 34
    for j, (k, text) in enumerate(CLASSES.items()):
        n = grid[next(iter(names)), k]["n_runs"]
        cx.text(j * step, -0.62, f"{text}\nof {n}", va="bottom", ha="center", fontsize=note, linespacing=1.15)
        cx.plot([j * step] * 2, [-0.45, 5.45], color=ink, lw=theme.LINE["thin"], zorder=3)
        for i, m in enumerate(names):
            r = grid[m, k]
            up = r["n_won"] >= 0
            cx.barh(i, 0.42 * r["n_won"], left=j * step, height=0.5,
                    **theme.area(theme.OUTCOMES["right" if up else "wrong"]))
            cx.text(j * step + (-1.2 if up else 1.2), i, f"{r['n_shell']} → {r['n_server']}", va="center",
                    ha="right" if up else "left", fontsize=note)
    cx.set(ylim=(5.6, -1.9), xlim=(-14, 5 * step + 15), yticks=range(6), xticks=[])
    cx.set_yticklabels(list(names.values()))
    cx.tick_params(axis="y", which="both", length=0)
    for s in ("left", "bottom"):
        cx.spines[s].set_visible(False)
    cx.set_title("3  Correct runs by kind of task, shell → server", fontsize=panel, loc="left")

    handles = [Patch(**theme.area(theme.OUTCOMES[k])) for k in KINDS]
    handles += [bx.plot([], [], ls="none", **theme.mark(theme.CONDITIONS[c]))[0] for c in "BC"]
    handles += [Patch(**theme.area(theme.OUTCOMES[k])) for k in ("right", "wrong")]
    labels = [theme.OUTCOMES[k]["label"] for k in KINDS]
    labels += [theme.CONDITIONS[c]["label"].split(maxsplit=1)[1] for c in "BC"]
    fig.legend(handles, [*labels, "more correct runs", "fewer correct runs"], loc="outside lower center", ncols=7,
               frameon=False, fontsize=note, columnspacing=1.2, handletextpad=0.5)
    card = theme.Card(
        "Where does the difference between shell and server come from?",
        "diverging bars by kind of error, paired marks for precision and a grid by kind of task, one row per model",
        (
            ("two shares right side by side", "hide the kind of error"),
            ("one bar per condition with all outcomes", "leaves the subtraction to the reader"),
        ),
    )
    return theme.finish(fig, folder, "won_and_lost", card)
