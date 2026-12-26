"""Are the stated intervals wrong in place or in width?

Data: the intervals for Dq and B of the runs on the six interval tasks (scores.csv), the reference value and the
reference interval (task records). Four of the tasks ask for 95 % intervals. K6-05 asks for the range over two
measurements and K6-06 for the range over a span of temperature (`NOT_95`). Intervals that only the answer format
rejected are read as in `rejected_answers`. Computation: x is the distance of the middle of the interval from the
reference value, y its width; both are divided by the half or full width of the reference interval. An interval holds
the reference when |x| <= y, and the scorer accepts it up to three times the width of the reference interval.
`by_model.csv` splits the counts by model.

Falsifier: the widths differ more between the conditions than the places.
"""
from __future__ import annotations

import pathlib
from statistics import median

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result
from tsbench_explore.rejected_answers import rejected

__all__ = ["by_model", "place", "run"]

FACTOR = 3.0
NOT_95 = ("S2-C-K6_uncertainty_series-05", "S2-C-K6_uncertainty_series-06")


def place(low: float, high: float, ref: float, ref_low: float, ref_high: float) -> tuple[float, float]:
    """(offset in reference half widths, width in reference widths)."""
    width = ref_high - ref_low
    return ((low + high) / 2 - ref) / (width / 2), (high - low) / width


def _kind(x: float, y: float) -> str:
    return "misses" if abs(x) > y else "too wide" if y > FACTOR else "right"


def by_model(rows: list[dict], models: list[str]) -> list[dict]:
    """Stated intervals counted per condition and model.

    Args:
        rows (list[dict]): rows of `intervals.csv`.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per condition and model with `n_intervals`, one count per kind, `n_format_rejected` and the
        medians of the absolute offset and of the width, both None in an empty cell.
    """
    out = []
    for c in CONDITIONS:
        for m in models:
            s = [r for r in rows if (r["condition"], r["model"]) == (c, m)]
            out.append({"condition": c, "model": m, "n_intervals": len(s),
                        **{f"n_{k.replace(' ', '_')}": sum(r["kind"] == k for r in s)
                           for k in ("right", "misses", "too wide")},
                        "n_format_rejected": sum(r["format_rejected"] for r in s),
                        "median_abs_offset": median(abs(r["offset"]) for r in s) if s else None,
                        "median_width": median(r["width"] for r in s) if s else None})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks = study.tasks()
    rows = []
    for r in study.rows:
        t = tasks[r["task_id"]]
        if t["answer_schema"] != "interval_v3":
            continue
        if t["interval_width_factor"] not in (None, FACTOR):
            raise ValueError(f"{r['task_id']}: other width factor")
        again = rejected(study, r, t) if r["unparseable"] == "True" else None
        for p in ("Dq", "B"):
            low, high = r[f"{p.lower()}_low"], r[f"{p.lower()}_high"]
            if again and again["answer"] and isinstance(v := again["answer"][p], dict):
                low, high = v["low"], v["high"]
            if low in ("", None):
                continue
            at = t["reference_interval"][p]
            x, y = place(float(low), float(high), t["reference"][p], at["low"], at["high"])
            rows.append({"task_id": r["task_id"], "condition": r["condition"], "model": r["model"],
                         "k_index": r["k_index"], "parameter": p, "offset": x, "width": y, "kind": _kind(x, y),
                         "format_rejected": again is not None, "verdict": r[f"verdict_{p.lower()}"]})
    counts = []
    for c in CONDITIONS:
        s = [r for r in rows if r["condition"] == c]
        counts.append({"condition": c, "n_intervals": len(s),
                       **{f"n_{k.replace(' ', '_')}": sum(r["kind"] == k for r in s)
                          for k in ("right", "misses", "too wide")},
                       "median_abs_offset": median(abs(r["offset"]) for r in s),
                       "median_width": median(r["width"] for r in s)})
    per_model = by_model(rows, list(theme.MODELS))
    return Result(
        name="stated_intervals",
        question="Are the stated intervals wrong in place or in width?",
        tables={"intervals.csv": (list(rows[0]), rows), "counts.csv": (list(counts[0]), counts),
                "by_model.csv": (list(per_model[0]), per_model)},
        figure=figure, draws=["intervals.csv", "by_model.csv"],
        notes=["Up to 6 x 18 x 2 intervals per condition; runs without an interval are not drawn."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    ink, paper, note = theme.COLOR["ink"], theme.COLOR["paper"], theme.TEXT["note"]
    fig, axs = theme.figure("double", 112, len(CONDITIONS), len(theme.MODELS), sharex=True, sharey=True)
    cells = {(r["condition"], r["model"]): r for r in tables["by_model.csv"]}
    for row, c in zip(axs, CONDITIONS, strict=True):
        for ax, (m, token) in zip(row, theme.MODELS.items(), strict=True):
            n = cells[c, m]
            _cone(ax, [r for r in tables["intervals.csv"] if (r["condition"], r["model"]) == (c, m)])
            ax.set_title(f"{n['n_misses']} of {n['n_intervals']} miss", fontsize=note, pad=5)
            if c == CONDITIONS[0]:
                ax.annotate(token["label"], (0.5, 1), (0, 17), xycoords="axes fraction", textcoords="offset points",
                            ha="center", va="bottom", fontsize=theme.TEXT["panel"])
        row[0].set_ylabel({"A": "No tools", "B": "Shell", "C": "MCP server"}[c] + "\nwidth of the interval")
    fig.supxlabel("Middle of the interval minus reference (half widths of the reference interval)",
                  y=0.045, va="bottom", fontsize=theme.TEXT["label"])
    fig.get_layout_engine().set(rect=(0, 0.08, 1, 0.92))  # the strip below holds the legend
    at = axs[0, 0]
    handles = [at.plot([], [], "o", ms=3, mew=0, color=c)[0] for c in _colors().values()]
    handles += [at.plot([], [], "o", ms=3, mew=0.6, mec=ink, mfc=paper)[0],
                at.plot([], [], "+", ms=6, mew=1, color=ink, ls="none")[0],
                Patch(facecolor=theme.COLOR["region"], edgecolor=theme.COLOR["rule"], lw=theme.LINE["thin"])]
    fig.legend(handles, ["accepted", "misses the reference", "too wide", "format rejected", "the reference interval",
                         "accepted region"], loc="lower center", ncols=6, frameon=False, fontsize=note)
    card = theme.Card(
        "Are the stated intervals wrong in place or in width?",
        "every interval as one point, one panel per model and condition: where it sits against how wide it is",
        (
            ("error bars per run", "over 500 bars on different scales"),
            ("share that holds the reference", "does not separate place from width"),
        ),
    )
    return theme.finish(fig, folder, "stated_intervals", card)


def _colors() -> dict[str, str]:
    """The color of a point by the kind of its interval."""
    from tsbench_explore import theme

    kinds = (("right", "right"), ("misses", "calculation"), ("too wide", "judgment"))
    return {k: theme.text_color(theme.OUTCOMES[v]) for k, v in kinds}


def _cone(ax, rows: list[dict]) -> None:
    """One panel: the accepted region, the reference interval and one mark per stated interval.

    Args:
        ax: the axes of the panel.
        rows (list[dict]): rows of `intervals.csv` of one model and condition.
    """
    from tsbench_explore import theme

    rule, thin, color = theme.COLOR["rule"], theme.LINE["thin"], _colors()
    side, top = 8.0, 6.0
    ax.fill([0, FACTOR, -FACTOR], [0, FACTOR, FACTOR], color=theme.COLOR["region"], lw=0, zorder=0)
    ax.plot([-top, 0, top], [top, 0, top], color=rule, lw=thin, zorder=1)
    ax.plot([-FACTOR, FACTOR], [FACTOR] * 2, color=rule, lw=thin, ls=(0, (3, 2)), zorder=1)
    ax.plot(0, 1, "+", color=theme.COLOR["ink"], ms=6, mew=1, zorder=4)
    for r in rows:
        x, y = min(max(r["offset"], -side), side), min(r["width"], top)
        inside = x == r["offset"] and y == r["width"]
        shape = "o" if inside else "^" if y == top else "<" if x < 0 else ">"
        c = color[r["kind"]]
        ax.plot(x, y, shape, ms=2.6, mew=0.6, mec=c, mfc=theme.COLOR["paper"] if r["format_rejected"] else c,
                zorder=3, clip_on=False)
    ax.set(xlim=(-side, side), ylim=(0, top))
    ax.set_xticks([-6, 0, 6])
