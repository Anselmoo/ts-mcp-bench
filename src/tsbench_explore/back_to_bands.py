"""A wrong answer shows itself: its levels do not meet the printed bands.

Data: Dq, B and C of every run with both Dq and B as numbers, on the tested tasks with one spectrum (scores.csv), and
the printed bands (task record). Simulation: the levels at each answer. Each answer gets the most favorable reading the
prompt allows: the best assignment of the bands, a foreign band left out, and without a stated C the C/B from 3 to 6
that suits it best. The misfit is the root mean square of level minus band.

That right answers fit follows in part from the tolerance; new is how far the wrong ones are away. An answer is far from
its bands when the misfit is above `LIMIT`, one limit for all tasks that needs no reference value. `OTHER_LIMITS` repeat
the count. An answer whose levels allow no reading at all counts as above every limit.

The example (`example.csv`) is chosen by a rule: of all calculation errors with a reading, the one in the middle when
sorted by misfit (`middle`). Its levels are named by the best reading of its own values, which need not be the
assignment of the reference; `level_reference` holds that one, and `C` is empty when the answer states none. `case.csv`
holds the earlier, hand-picked example; no figure draws it.

Falsifier: wrong answers that meet their bands within the limit are common.
"""

from __future__ import annotations

import itertools
import pathlib
from functools import cache
from statistics import median

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.levels import require_octahedral
from tsbench_explore.reading import FOREIGN, best_reading, number
from tsbench_explore.record import Result

__all__ = ["above", "by_model", "middle", "run"]

CASE = ("S2-C-K1_anchor-01", "claude-haiku-5-5", "A", "2")
RATIOS = [3 + 0.25 * k for k in range(13)]
LIMIT = 300  # cm-1
OTHER_LIMITS = (150, 600)
FEW = 5  # a cell with fewer answers gets no median
DRAWN = ("right", "calculation")


def middle(rows: list[dict]) -> dict:
    """The calculation error with the median misfit.

    Args:
        rows (list[dict]): rows of `answers.csv`; those without a reading are passed over.

    Returns:
        dict: the row in the middle of the calculation errors sorted by misfit, then by run id; of an even number the
        lower of the two in the middle.
    """
    s = sorted((r for r in rows if r["outcome"] == "calculation" and r["misfit_cm1"] is not None),
               key=lambda r: (r["misfit_cm1"], r["run_id"]))
    return s[(len(s) - 1) // 2]


def above(rows: list[dict]) -> dict[str, int]:
    """`n_above_<limit>` for every limit: answers farther from their bands than it, or without a reading."""
    return {f"n_above_{x}": sum(r["misfit_cm1"] is None or r["misfit_cm1"] > x for r in rows)
            for x in sorted((LIMIT, *OTHER_LIMITS))}


def by_model(rows: list[dict], models: list[str]) -> list[dict]:
    """Right answers and calculation errors counted per condition and model.

    Args:
        rows (list[dict]): rows of `answers.csv`.
        models (list[str]): model ids in the order of the figure; an empty cell gets zeros.

    Returns:
        list[dict]: one row per condition, model and outcome with `n`, `n_no_reading`, one `n_above_<limit>` per limit
        (no reading counts as above) and `median_cm1`, which is None for fewer than `FEW` readings.
    """
    out = []
    for c, m, o in itertools.product(CONDITIONS, models, DRAWN):
        s = [r for r in rows if (r["condition"], r["model"], r["outcome"]) == (c, m, o)]
        read = [r["misfit_cm1"] for r in s if r["misfit_cm1"] is not None]
        out.append({"condition": c, "model": m, "outcome": o, "n": len(s), "n_no_reading": len(s) - len(read),
                    **above(s),
                    "median_cm1": median(read) if len(read) >= FEW else None})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, refs, use = study.tasks(), study.references(), {}
    require_octahedral(tasks, CASE[0])
    for i, t in tasks.items():
        fit = (refs[i] or {}).get("global") or {}
        if t["class"].startswith("K5") or t["answer_schema"] != "fit_v3" or not fit.get("levels"):
            continue
        keep = [k for k, x in enumerate(t["bands_cm1"]) if FOREIGN in t["prompt"] or x in refs[i]["fitted_bands_cm1"]]
        use[i] = t | {k: [t[k][j] for j in keep] for k in ("bands_cm1", "band_labels")}

    @cache
    def read(i: str, dq: float, b: float, c: float | None):
        tries = [best_reading(use[i], dq, b, x) for x in ([c] if c else [b * q for q in RATIOS])]
        return min((x for x in tries if x), key=lambda x: x[0], default=None)

    rows, case, said = [], [], {}
    for r in study.rows:
        i, dq, b, c = r["task_id"], *(number(r, p) for p in ("Dq", "B", "C"))
        if i not in use or not dq or not b:
            continue
        got = read(i, dq, b, c or None)
        said[r["run_id"]] = (dq, b, c or None)
        rows.append({"run_id": r["run_id"], "model": r["model"], "condition": r["condition"], "task_id": i,
                     "outcome": outcome(r), "misfit_cm1": got[0] if got else None})
        if (i, r["model"], r["condition"], r["k_index"]) == CASE:
            case = [{"band_cm1": x, "level_cm1": e, "level": n, "miss_cm1": e - x, "Dq": dq, "B": b,
                     "Dq_reference": use[i]["reference"]["Dq"], "B_reference": use[i]["reference"]["B"]}
                    for x, e, n in got[1]]
    summary = [{"condition": c, "outcome": o, "n": len(s), "n_no_reading": sum(x["misfit_cm1"] is None for x in s),
                "median_cm1": median(m) if m else None, "min_cm1": min(m, default=None),
                **above(s)}
               for c in (*CONDITIONS, "all") for o in ("right", "calculation")
               for s in [[x for x in rows if x["outcome"] == o and c in ("all", x["condition"])]]
               for m in [[x["misfit_cm1"] for x in s if x["misfit_cm1"] is not None]]]
    pick = middle(rows)
    require_octahedral(tasks, pick["task_id"])
    dq, b, c = said[pick["run_id"]]
    ref, fit = use[pick["task_id"]]["reference"], refs[pick["task_id"]]
    assigned = dict(zip(fit["fitted_bands_cm1"], fit["global"]["levels"], strict=True))
    example = [{**{k: pick[k] for k in ("run_id", "model", "condition", "task_id", "misfit_cm1")},
                "d": use[pick["task_id"]]["d_count"], "band_cm1": x, "level_cm1": e, "level": n, "miss_cm1": e - x,
                "Dq": dq, "B": b, "Dq_reference": ref["Dq"], "B_reference": ref["B"], "C": c,
                "C_reference": ref["C"], "level_reference": assigned.get(x)}
               for x, e, n in read(pick["task_id"], dq, b, c)[1]]
    tables = {"answers.csv": rows, "case.csv": case, "summary.csv": summary, "example.csv": example,
              "by_model.csv": by_model(rows, list(theme.MODELS))}
    return Result(
        name="back_to_bands", question="Could a run have seen that its answer is wrong?",
        tables={k: (list(x[0]), x) for k, x in tables.items()}, figure=figure,
        draws=["answers.csv", "example.csv", "by_model.csv"],
        notes=[f"The limit of {LIMIT} cm-1 was chosen after the study; {OTHER_LIMITS} repeat the count.",
               "Right answers fit in part by construction: the tolerance limits their misfit.",
               "Not checked: how many runs computed this misfit themselves."],
        simulation={"function": "tanabesugano.mcp._compute.compute_point", "input": "Dq, B, C of every answer",
                    "output": "answers.csv, case.csv, example.csv"},
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    note = theme.TEXT["note"]
    fig, (ax, *panels) = theme.figure("double", 118, 1, 4, width_ratios=[1.12, 1, 1, 1])
    _example(ax, tables["example.csv"])
    cells = {(r["condition"], r["model"], r["outcome"]): r for r in tables["by_model.csv"]}
    for k, (bx, c) in enumerate(zip(panels, CONDITIONS, strict=True)):
        _distances(bx, [r for r in tables["answers.csv"] if r["condition"] == c],
                   {key[1:]: r for key, r in cells.items() if key[0] == c})
        bx.set_title(("2  " if not k else "") + {"A": "No tools", "B": "Shell", "C": "MCP server"}[c],
                     fontsize=theme.TEXT["panel"], loc="left")
        bx.set_yticks(range(len(theme.MODELS)), [t["label"] for t in theme.MODELS.values()] if not k else [])
    panels[1].set_xlabel("Distance between bands and levels (cm$^{-1}$, log scale)")
    edge = {"mec": theme.COLOR["muted"], "mew": theme.LINE["thin"]}
    handles = [panels[0].plot([], [], "o", ms=3.5, color=theme.OUTCOMES[o]["color"], **edge)[0] for o in DRAWN]
    handles.append(panels[0].plot([], [], color=theme.COLOR["ink"], lw=theme.LINE["strong"])[0])
    fig.legend(handles, ["correct answer", "calculation error", "median"], loc="outside lower center", ncols=3,
               frameon=False, fontsize=note)
    card = theme.Card(
        "Could a run have seen that its answer is wrong?",
        "one answer drawn back to the bands, and per model the distance to the bands for every answer",
        (
            ("error in B against misfit", "needs the reference"),
            ("one more atlas page", "shows no distribution"),
        ),
    )
    return theme.finish(fig, folder, "back_to_bands", card)


def _said_c(c: float | None) -> str:
    """The value of C as a label, or that there is none."""
    return "$C$ not stated" if c is None else f"$C$ {c:.0f}"


def _example(ax, rows: list[dict]) -> None:
    """Panel 1: the printed bands of the example, an octahedral complex, beside the levels of its answer.

    Args:
        ax: the axes of the panel.
        rows (list[dict]): rows of `example.csv`, one per band.
    """
    from tsbench_explore import theme
    from tsbench_explore.levels import spread, symbol

    label, thick = theme.TEXT["label"], {"lw": 2 * theme.LINE["strong"], "solid_capstyle": "butt"}
    rows = sorted(rows, key=lambda r: r["band_cm1"])
    ends = [r[k] for r in rows for k in ("band_cm1", "level_cm1")]
    low, high = min(ends), max(ends)
    size = high - low
    by_level = sorted(rows, key=lambda r: r["level_cm1"])
    at_band = spread([r["band_cm1"] for r in rows], 0.045 * size)
    at_level = spread([r["level_cm1"] for r in by_level], 0.045 * size)
    for r, y in zip(rows, at_band, strict=True):
        ax.plot([0, 0.8], [r["band_cm1"]] * 2, color=theme.COLOR["ink"], **thick)
        ax.plot([0.8, 1.5], [r["band_cm1"], r["level_cm1"]], color=theme.COLOR["rule"], lw=theme.LINE["thin"])
        ax.text(-0.08, y, f"{r['band_cm1']:.0f}", ha="right", va="center", fontsize=label)
    for r, y in zip(by_level, at_level, strict=True):
        ax.plot([1.5, 2.3], [r["level_cm1"]] * 2, color=theme.text_color(theme.OUTCOMES["calculation"]), **thick)
        miss = f"{r['miss_cm1']:+.0f}".replace("-", "−")
        ax.text(2.38, y, f"{symbol(r['level'], gerade=True)}  {miss}", va="center", fontsize=label)
    c = rows[0]
    ax.text(0.4, high + 0.06 * size, "printed\nbands", ha="center", va="bottom", fontsize=label)
    ax.text(1.9, high + 0.06 * size, "levels of\nthe answer", ha="center", va="bottom", fontsize=label)
    for k, (who, end) in enumerate((("answer", ""), ("reference", "_reference"))):
        text = f"{who}: $Dq$ {c[f'Dq{end}']:.0f}, $B$ {c[f'B{end}']:.0f},\n{_said_c(c[f'C{end}'])}"
        ax.text(1.25, low - (0.05 + 0.115 * k) * size, text, ha="center", va="top", fontsize=label, linespacing=1.3)
    ax.set(xlim=(-0.75, 3.75), ylim=(low - 0.38 * size, high + 0.2 * size))
    ax.axis("off")
    ax.set_title("1  One wrong answer (cm$^{-1}$)", fontsize=theme.TEXT["panel"], loc="left")


def _distances(bx, answers: list[dict], cells: dict[tuple[str, str], dict]) -> None:
    """One condition of panel 2: per model a row of right answers above a row of calculation errors.

    Args:
        bx: the axes of the condition.
        answers (list[dict]): rows of `answers.csv` of this condition.
        cells (dict[tuple[str, str], dict]): rows of `by_model.csv` of this condition by model and outcome.
    """
    import numpy as np

    from tsbench_explore import theme

    note, rng = theme.TEXT["note"], np.random.default_rng(0)
    for i, m in enumerate(theme.MODELS):
        if i:
            bx.axhline(i - 0.5, color=theme.COLOR["grid"], lw=theme.LINE["thin"], zorder=0)
        for shift, o in ((-0.2, "right"), (0.2, "calculation")):
            x = [min(max(r["misfit_cm1"], 0.1), 3e4) for r in answers
                 if (r["model"], r["outcome"]) == (m, o) and r["misfit_cm1"] is not None]
            y = i + shift + rng.uniform(-0.1, 0.1, len(x))
            bx.plot(x, y, "o", ms=2.4, zorder=2, color=theme.OUTCOMES[o]["color"], mec=theme.COLOR["muted"],
                    mew=theme.LINE["thin"])
            if (at := cells[m, o]["median_cm1"]) is not None:
                bx.plot([at] * 2, [i + shift - 0.15, i + shift + 0.15], color=theme.COLOR["ink"],
                        lw=theme.LINE["strong"], zorder=3)
        good, bad = cells[m, "right"], cells[m, "calculation"]
        bx.text(4e4, i - 0.2, good["n"], ha="right", va="center", fontsize=note)
        bx.text(0.08, i + 0.2, f"{bad[f'n_above_{LIMIT}']} of {bad['n']}" if bad["n"] else "–", va="center",
                fontsize=note)
    bx.text(4e4, -0.52, "correct\nanswers", ha="right", va="bottom", fontsize=note, linespacing=1.2)
    bx.text(0.08, -0.52, f"errors beyond\n{LIMIT} cm$^{{-1}}$", va="bottom", fontsize=note, linespacing=1.2)
    bx.axvline(LIMIT, color=theme.COLOR["rule"], lw=theme.LINE["thin"], ls=(0, (3, 2)), zorder=0)
    bx.set_xscale("log")
    bx.set(xlim=(0.06, 5e4), ylim=(len(theme.MODELS) - 0.5, -1.05))
    bx.set_xticks([0.1, 10, 1000])
    bx.minorticks_off()
    bx.tick_params(axis="y", which="both", length=0)
