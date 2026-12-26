"""Every model in the triangle of right answers, calculation errors and judgment errors, on its way from A to C.

Data: verdicts of all runs (scores.csv), sorted by the first error stage. Computation: the three shares of each model
and condition; runs without an answer are left out of the triangle and counted in the table. The calculation error
decides for a run with both; `n_any_judgment` counts every run with a judgment error. `examples.csv` holds the first
run, in the order of model, condition and task, with a wrong B and the first with a value for a parameter the data leave
open; no figure draws it.

Falsifier: with the server the models move toward the right corner along the edge of the judgment errors as often as
along the edge of the calculation errors.
"""

from __future__ import annotations

import math
import pathlib
from collections import Counter

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.record import Result

__all__ = ["run"]

KEYS = ("right", "calculation", "judgment", "none")


def _examples(study: Study2, models: list[str]) -> list[dict]:
    order = sorted(study.rows, key=lambda r: (models.index(r["model"]), r["condition"], r["task_id"], r["k_index"]))
    number = next(r for r in order if outcome(r) == "calculation" and r["verdict_b"] == "out_of_tolerance")
    judged = next(r for r in order if outcome(r) == "judgment" and r["verdict_c"] == "value_for_undetermined")
    return [
        {
            "kind": kind,
            "model": r["model"],
            "condition": r["condition"],
            "task_id": r["task_id"],
            "k_index": r["k_index"],
            "stated": float(r[p]),
            "reference": float(r[f"ref_{p}"]) if r[f"ref_{p}"] else None,
        }
        for kind, r, p in (("calculation", number, "b"), ("judgment", judged, "c"))
    ]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    n = Counter((r["model"], r["condition"], outcome(r)) for r in study.rows)
    some = Counter((r["model"], r["condition"]) for r in study.rows if outcome(r, both="judgment") == "judgment")
    rows = [
        {"model": m, "condition": c, **{f"n_{k}": n[m, c, k] for k in KEYS}, "n_any_judgment": some[m, c]}
        for m in theme.MODELS
        for c in CONDITIONS
    ]
    rows += [
        {
            "model": "all",
            "condition": c,
            **{f"n_{k}": sum(n[m, c, k] for m in theme.MODELS) for k in KEYS},
            "n_any_judgment": sum(some[m, c] for m in theme.MODELS),
        }
        for c in CONDITIONS
    ]
    examples = _examples(study, list(theme.MODELS))
    return Result(
        name="outcome_triangle",
        question="Which kind of error remains when the models get tools?",
        tables={"shares.csv": (list(rows[0]), rows), "examples.csv": (list(examples[0]), examples)},
        figure=figure,
        draws=["shares.csv"],
        notes=["Runs without an answer are not in the triangle."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.shapes import condition_paths, ternary

    rows, h = tables["shares.csv"], math.sqrt(3) / 2
    fig, ax = theme.figure("double", 80)
    middle = (0.5, h / 3)
    regions = (
        [(0.5, h), (0.25, h / 2), middle, (0.75, h / 2)],
        [(0, 0), (0.25, h / 2), middle, (0.5, 0)],
        [(1, 0), (0.75, h / 2), middle, (0.5, 0)],
    )
    for corner, color in zip(regions, ("region", "paper", "region"), strict=True):
        ax.fill(*zip(*corner, strict=True), color=theme.COLOR[color], lw=0, zorder=0)
        ax.plot(*zip(*corner, corner[0], strict=True), color=theme.COLOR["grid"], lw=theme.LINE["thin"], zorder=1)
    ax.plot([0, 0.5, 1, 0], [0, h, 0, 0], color=theme.COLOR["ink"], lw=theme.LINE["data"], zorder=1)
    handles = condition_paths(ax, rows, "", "", lambda r: ternary(r["n_right"], r["n_calculation"], r["n_judgment"]))
    big = theme.TEXT["panel"]
    ax.text(0.5, h + 0.03, "all answers correct", ha="center", va="bottom", fontsize=big)
    ax.text(-0.04, 0, "only calculation errors", ha="right", va="center", fontsize=big)
    ax.text(1.04, 0, "only judgment errors", ha="left", va="center", fontsize=big)
    ax.set(xlim=(-0.45, 1.45), ylim=(-0.03, h + 0.08), aspect="equal")
    ax.axis("off")
    fig.legend(handles=handles, loc="outside lower center", ncols=6, frameon=False, fontsize=theme.TEXT["label"])
    card = theme.Card(
        "Which kind of error remains when the models get tools?",
        "triangle of three shares, as in a ternary phase diagram, with one path per model",
        (
            ("stacked bars", "18 bars do not show a direction"),
            ("two scatter plots", "split one composition"),
        ),
    )
    return theme.finish(fig, folder, "outcome_triangle", card)
