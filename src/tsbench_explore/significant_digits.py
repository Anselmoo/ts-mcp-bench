"""Digits stated against digits right.

Data: B of every run on a task with one reference point (scores.csv). Computation: digits stated (trailing zeros of a
whole number are not counted) and digits right, which is minus log10 of the relative error, cut at 0 and 4. The figure
uses the median of both. `split_by_model.csv` splits the stated digits by right and wrong values. The tables also hold
the mean of the stated digits, and `example.csv` the wrong value with the most digits, the first in the order of the
models; no figure draws them.

Falsifier: wrong values carry fewer digits than right ones.
"""

from __future__ import annotations

import math
import pathlib
from statistics import mean, median

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["digits_right", "digits_stated", "run"]


def digits_stated(text: str) -> int:
    whole, _, part = str(text).lstrip("-").partition(".")
    part = "" if set(part) <= {"0"} else part
    return len((whole + part).lstrip("0")) if part else len(whole.rstrip("0"))


def digits_right(value: float, reference: float) -> float:
    off = abs(value / reference - 1)
    return 4.0 if off == 0 else min(4.0, max(0.0, -math.log10(off)))


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    runs = []
    for m in theme.MODELS:
        for r in study.rows:
            if r["model"] == m and r["verdict_b"] in ("within", "out_of_tolerance") and r["b"] and r["ref_b"]:
                runs.append(
                    {
                        "model": m,
                        "condition": r["condition"],
                        "task_id": r["task_id"],
                        "k_index": r["k_index"],
                        "B": float(r["b"]),
                        "reference": float(r["ref_b"]),
                        "stated": digits_stated(r["b"]),
                        "right_digits": digits_right(float(r["b"]), float(r["ref_b"])),
                        "within": r["verdict_b"] == "within",
                    }
                )
    means = []
    for m in theme.MODELS:
        for c in CONDITIONS:
            s = [r for r in runs if (r["model"], r["condition"]) == (m, c)]
            means.append(
                {
                    "model": m,
                    "condition": c,
                    "n_runs": len(s),
                    "mean_stated": mean(r["stated"] for r in s),
                    "median_right": median(r["right_digits"] for r in s),
                    "median_stated": median(r["stated"] for r in s),
                }
            )
    split = [
        {
            "within": w,
            "n_runs": len(s),
            "mean_stated": mean(r["stated"] for r in s),
            "median_stated": median(r["stated"] for r in s),
            "median_right": median(r["right_digits"] for r in s),
        }
        for w in (True, False)
        for s in [[r for r in runs if r["within"] == w]]
    ]
    by_model = [
        {
            "model": m,
            "condition": c,
            "within": w,
            "n_runs": len(s),
            "mean_stated": mean(s) if s else None,
            "median_stated": median(s) if s else None,
        }
        for m in theme.MODELS
        for c in CONDITIONS
        for w in (True, False)
        for s in [[r["stated"] for r in runs if (r["model"], r["condition"], r["within"]) == (m, c, w)]]
    ]
    worst = max((r for r in runs if not r["within"]), key=lambda r: r["stated"])
    return Result(
        name="significant_digits",
        question="Do the digits of an answer tell how good it is?",
        tables={
            "means.csv": (list(means[0]), means),
            "split.csv": (list(split[0]), split),
            "split_by_model.csv": (list(by_model[0]), by_model),
            "example.csv": (list(worst), [worst]),
        },
        figure=figure,
        draws=["means.csv"],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    label, ink = theme.TEXT["label"], theme.COLOR["ink"]
    fig, axs = theme.figure("double", 66, 1, 3, sharey=True)
    names = list(theme.MODELS)
    top = max(4, *(math.ceil(r["median_stated"]) for r in tables["means.csv"]))
    for ax, c in zip(axs, CONDITIONS, strict=True):
        for r in (r for r in tables["means.csv"] if r["condition"] == c):
            y, token = names.index(r["model"]), theme.MODELS[r["model"]]
            ax.plot(
                [r["median_right"], r["median_stated"]], [y, y], color=token["color"], lw=theme.LINE["thin"], zorder=1
            )
            ax.plot(r["median_stated"], y, "|", color=ink, ms=11, mew=theme.LINE["strong"], zorder=3)
            ax.plot(r["median_right"], y, ls="none", **theme.mark(token) | {"markersize": 6}, zorder=2)
        ax.set_title({"A": "No tools", "B": "Shell", "C": "MCP server"}[c], fontsize=theme.TEXT["panel"])
        ax.set(xlim=(-0.2, top + 0.2), ylim=(5.6, -0.6), xticks=range(top + 1))
        ax.set_yticks(range(6), [theme.MODELS[m]["label"] for m in names], fontsize=label)
        ax.minorticks_off()
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", color=theme.COLOR["grid"], lw=theme.LINE["thin"])
    axs[1].set_xlabel("Digits of $B$")
    card = theme.Card(
        "Do the digits of an answer tell how good it is?",
        "digits stated against digits right on one axis, per model and condition",
        (
            ("relative error alone", "hides how sure the number looks"),
            ("two bar charts", "the gap between the two is hard to read"),
        ),
    )
    return theme.finish(fig, folder, "significant_digits", card)
