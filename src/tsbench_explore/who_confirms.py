"""Who confirms an answer: a repeat of the same model, or a run of another model?

Data: the answers and verdicts of all runs on the 44 tested tasks (scores.csv). Computation: every ordered pair of runs
on one task in one condition, the first with a readable answer. The second agrees when `links.differ` finds no
difference within the tolerance of the task; the key is not used for this. Of the pairs that agree, `share_right` is the
share in which the first answer is right, once for the two other repeats of its model and once for the 15 runs of the
other models. A pair is a unit here, and an answer with many partners counts often; so the interval draws whole tasks.

`both.csv` counts single answers without tools by who confirms them.

Agreement is no proof: models share wrong readings too.

Falsifier: an answer that another model gives is right no more often than one that an own repeat gives.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.links import FEW_PAIRS, NOTE, differ, share_interval, tested, values
from tsbench_explore.record import Result

__all__ = ["confirmed", "pairs", "run"]

KINDS = ("own", "other")


def pairs(runs: list[dict], tasks: dict[str, dict]) -> list[dict]:
    """Every answer with each run that could confirm it.

    Args:
        runs (list[dict]): runs with `model`, `condition`, `task_id`, `k_index`, `right` and `values` (`links.values`).
        tasks (dict[str, dict]): the task records by id.

    Returns:
        list[dict]: one row per readable answer and partner on the same task and condition, with `kind` ("own" for a
        repeat of the model, "other"), `agree` and whether the answer is `right`.
    """
    groups: dict[tuple, list[dict]] = {}
    for r in runs:
        groups.setdefault((r["condition"], r["task_id"]), []).append(r)
    return [{**{k: a[k] for k in ("condition", "task_id", "model", "k_index", "right")}, "partner": b["model"],
             "kind": "own" if a["model"] == b["model"] else "other",
             "agree": not differ(a["values"], b["values"], tasks[a["task_id"]])}
            for own in groups.values() for a in own if a["values"] is not None for b in own if a is not b]


def confirmed(rows: list[dict], models: list[str]) -> list[dict]:
    """Share right of the confirmed answers per condition, model and kind of partner.

    Args:
        rows (list[dict]): rows of `pairs`.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per condition, model and kind with `n_pairs`, `n_right`, `share_right` (None without a pair)
        and `n_tasks`.
    """
    out = []
    for c in CONDITIONS:
        for m in models:
            for k in KINDS:
                s = [r for r in rows if (r["condition"], r["model"], r["kind"]) == (c, m, k) and r["agree"]]
                right = sum(r["right"] for r in s)
                out.append({"condition": c, "model": m, "kind": k, "n_pairs": len(s), "n_right": right,
                            "share_right": right / len(s) if s else None, "n_tasks": len({r["task_id"] for r in s})})
    return out


def _difference(rows: list[dict], models: list[str], tasks: list[str]) -> list[dict]:
    """Another model minus own repeat, in points, with the interval over tasks."""
    out = []
    for c in CONDITIONS:
        for m in models:
            groups: dict[str, dict[str, list[bool]]] = {k: {} for k in KINDS}
            for r in rows:
                if (r["condition"], r["model"]) == (c, m) and r["agree"]:
                    groups[r["kind"]].setdefault(r["task_id"], []).append(r["right"])
            flat = {k: [x for v in g.values() for x in v] for k, g in groups.items()}
            interval = share_interval((groups["other"], groups["own"]), tasks)
            if interval is None:
                raise ValueError(f"{m} in {c}: no confirmed answer of one kind")
            point = sum(flat["other"]) / len(flat["other"]) - sum(flat["own"]) / len(flat["own"])
            out.append({"condition": c, "model": m, "difference": 100 * point, "ci_low": 100 * interval[0],
                        "ci_high": 100 * interval[1]})
    return out


def _both(rows: list[dict], models: list[str]) -> list[dict]:
    """Answers without tools by whether an own repeat and whether another model gives them too."""
    seen: dict[tuple, dict] = {}
    for r in (r for r in rows if r["condition"] == "A"):
        x = seen.setdefault((r["model"], r["task_id"], r["k_index"]), {"right": r["right"], "own": False,
                                                                      "other": False})
        x[r["kind"]] |= r["agree"]
    return [{"model": m, "own_repeat": own, "other_model": other, "n_answers": len(s), "n_right": sum(s)}
            for m in (*models, "all") for own in (True, False) for other in (True, False)
            for s in [[x["right"] for k, x in seen.items()
                       if m in (k[0], "all") and (x["own"], x["other"]) == (own, other)]]]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, models = study.tasks(), list(theme.MODELS)
    runs: list[dict] = [{k: r[k] for k in ("model", "condition", "task_id", "k_index")}
            | {"right": r["correct"] == "True", "values": values(r, tasks[r["task_id"]])}
            for r in study.rows if tested(r)]
    rows = pairs(runs, tasks)
    ids = sorted({r["task_id"] for r in runs})
    tables = {"confirmed.csv": confirmed(rows, models), "difference.csv": _difference(rows, models, ids),
              "both.csv": _both(rows, models)}
    return Result(
        name="who_confirms",
        question="Without the key, who confirms an answer better, an own repeat or another model?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure, draws=["confirmed.csv"],
        notes=[NOTE, "Agreement is no proof; the key is not used to decide whether two answers agree."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    ink, muted, note = theme.COLOR["ink"], theme.COLOR["muted"], theme.TEXT["note"]
    cell = {(r["condition"], r["model"], r["kind"]): r for r in tables["confirmed.csv"]}
    fig, axs = theme.figure("double", 84, 1, 3, sharey=True)
    for ax, c in zip(axs, CONDITIONS, strict=True):
        for y, (m, token) in enumerate(theme.MODELS.items()):
            own, other = (cell[c, m, k] for k in KINDS)
            few = own["n_pairs"] < FEW_PAIRS
            x = [100 * r["share_right"] for r in (own, other)]
            ax.plot(x, [y, y], color=token["color"], lw=theme.LINE["thin"], ls=(0, (2, 2)) if few else "-", zorder=1)
            ax.plot(x[0], y, "|", color=muted if few else ink, ms=11, mew=theme.LINE["thin" if few else "strong"],
                    zorder=2, clip_on=False)
            ax.plot(x[1], y, ls="none", **theme.mark(token) | {"markersize": 5.5, "label": "_"}, zorder=3,
                    clip_on=False)
            ax.text(x[0], y - 0.27, f"{own['n_pairs']}" + (" pairs, too few" if few else ""), ha="center", va="bottom",
                    fontsize=note, color=muted if few else ink)
            ax.text(x[1], y + 0.26, other["n_pairs"], ha="center", va="top", fontsize=note)
        ax.set_title({"A": "No tools", "B": "Shell", "C": "MCP server"}[c], fontsize=theme.TEXT["panel"])
        ax.set(xlim=(8, 104), ylim=(5.7, -0.75), xticks=[25, 50, 75, 100])
        ax.set_yticks(range(6), [t["label"] for t in theme.MODELS.values()], fontsize=theme.TEXT["label"])
        ax.minorticks_off()
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", color=theme.COLOR["grid"], lw=theme.LINE["thin"])
    axs[1].set_xlabel("Confirmed answers that are correct (%)")
    handles = [axs[0].plot([], [], "|", color=ink, ms=9, mew=theme.LINE["strong"])[0],
               axs[0].plot([], [], "o", color=ink, ms=5)[0]]
    fig.legend(handles, ["an own repeat gives the same answer (pairs above)",
                         "another model gives the same answer (pairs below)"],
               loc="outside lower center", ncols=2, frameon=False, fontsize=note)
    card = theme.Card(
        "Without the key, who confirms an answer better, an own repeat or another model?",
        "two marks per model on the share right of the confirmed answers, one panel per condition",
        (
            ("matrix of all pairs of models", "cells with few pairs"),
            ("share right against the number of agreeing models", "mixes agreement with the difficulty of the task"),
        ),
    )
    return theme.finish(fig, folder, "who_confirms", card)
