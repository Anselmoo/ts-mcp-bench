"""Precise is not right: spread of three repeats against their distance from the reference.

Data: Dq of the runs on tasks with one reference point (scores.csv), for every model, condition and task with three
stated values. Computation: x = largest over smallest of the three values minus 1; y = distance of their median from the
reference over the reference; both in tolerances, values under 0.01 drawn at 0.01. Tasks with not enough data enter when
they have a reference Dq. `left_out.csv` counts the cases with fewer than three values.

Falsifier: most wrong medians come from repeats that agree within the tolerance.
"""

from __future__ import annotations

import pathlib
from collections import defaultdict
from statistics import median

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["run"]


def run(study: Study2) -> Result:
    cells, k5 = defaultdict(list), {r["task_id"]: r["class"] == "K5_undetermined" for r in study.rows}
    for r in study.rows:
        if r["ref_dq"] and r["tol_dq"]:
            values = cells[r["model"], r["condition"], r["task_id"], float(r["ref_dq"]), float(r["tol_dq"])]
            if r["dq"]:
                values.append(abs(float(r["dq"])))
    rows = []
    for (m, c, t, ref, tol), v in sorted(cells.items()):
        if len(v) == 3 and min(v) > 0:
            spread, off = max(v) / min(v) - 1, abs(median(v) - abs(ref)) / abs(ref)
            rows.append(
                {
                    "model": m,
                    "condition": c,
                    "task_id": t,
                    "values": " / ".join(f"{x:.0f}" for x in v),
                    "reference": abs(ref),
                    "tolerance_percent": 100 * tol,
                    "spread": spread / tol,
                    "offset": off / tol,
                    "kind": ("right" if off <= tol else "wrong")
                    + (", repeats agree" if spread <= tol else ", repeats differ"),
                }
            )
    left_out = [
        {"condition": c, "n_cases": len(s), "n_fewer_values": sum(len(v) < 3 for v in s),
         "n_undetermined_class": sum(k5[r["task_id"]] for r in rows if r["condition"] == c)}
        for c in CONDITIONS
        for s in [[v for k, v in cells.items() if k[1] == c]]
    ]
    kinds = ("right, repeats agree", "right, repeats differ", "wrong, repeats agree", "wrong, repeats differ")
    counts = [
        {"condition": c, "kind": k, "n": sum((r["condition"], r["kind"]) == (c, k) for r in rows)}
        for c in CONDITIONS
        for k in kinds
    ]
    return Result(
        name="precision_target",
        question="Would repeating the question reveal a wrong Dq?",
        tables={"cells.csv": (list(rows[0]), rows), "counts.csv": (list(counts[0]), counts),
                "left_out.csv": (list(left_out[0]), left_out)},
        figure=figure,
        draws=["cells.csv", "counts.csv"],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    note, low, high, floor, cap = theme.TEXT["note"], 0.006, 400, 0.01, 90
    fig, axs = theme.figure("double", 76, 1, 3, sharex=True, sharey=True)
    n = {(r["condition"], r["kind"]): r["n"] for r in tables["counts.csv"]}
    for ax, c in zip(axs, CONDITIONS, strict=True):
        ax.fill([low, 1, 1, low], [1, 1, high, high], color=theme.COLOR["region"], lw=0, zorder=0)
        for m, token in theme.MODELS.items():
            mine = [r for r in tables["cells.csv"] if (r["condition"], r["model"]) == (c, m)]
            ax.plot(
                [min(max(r["spread"], floor), cap) for r in mine],
                [min(max(r["offset"], floor), cap) for r in mine],
                ls="none",
                **theme.mark(token) | {"markersize": 2.6, "markeredgewidth": 0.6},
            )
        for line in (ax.axhline, ax.axvline):
            line(1, color=theme.COLOR["rule"], lw=theme.LINE["thin"], ls=(0, (3, 2)), zorder=1)
        for x, y, k, t in (
            (0.85, 330, "wrong, repeats agree", "wrong,\nrepeats agree"),
            (330, 330, "wrong, repeats differ", "wrong,\nrepeats differ"),
            (330, 0.05, "right, repeats differ", "correct,\nrepeats differ"),
            (0.85, 0.05, "right, repeats agree", "correct,\nrepeats agree"),
        ):
            ax.text(x, y, f"{n[c, k]} {t}", fontsize=note, ha="right", va="top", linespacing=1.1)
        ax.set_title({"A": "No tools", "B": "Shell", "C": "MCP server"}[c], fontsize=theme.TEXT["panel"])
        ax.set(xscale="log", yscale="log", xlim=(low, high), ylim=(low, high))
        ax.set_xticks([0.01, 0.1, 1, 10, 100], ["0.01", "0.1", "1", "10", "100"])
        ax.set_yticks([0.01, 0.1, 1, 10, 100], ["0.01", "0.1", "1", "10", "100"])
        ax.minorticks_off()
    axs[0].set_ylabel("Median $Dq$ off the reference\n(in tolerances, log scale)")
    axs[1].set_xlabel("Spread of the three repeats (in tolerances, log scale)")
    fig.legend(
        *axs[0].get_legend_handles_labels(),
        loc="outside lower center",
        ncols=6,
        frameon=False,
        fontsize=theme.TEXT["label"],
    )
    card = theme.Card(
        "Would repeating the question reveal a wrong Dq?",
        "precision against accuracy, with the tolerance as cross hairs",
        (
            ("standard deviations in a table", "do not separate precise from right"),
            ("target drawing", "no scale for errors over four orders of magnitude"),
        ),
    )
    return theme.finish(fig, folder, "precision_target", card)
