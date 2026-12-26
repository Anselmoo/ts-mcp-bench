"""Shapes several figures share: paths over A, B, C, a triangle for three shares, bands read as levels, runs as marks.

Layout only.
"""

from __future__ import annotations

import math

__all__ = ["condition_paths", "readings", "runs_as_marks", "square", "ternary"]


def condition_paths(ax, rows: list[dict], x: str, y: str, xy=None) -> list:
    """One line per model through A, B, C with the letters at the points; returns the legend handles."""
    from tsbench_explore import theme

    xy = xy or (lambda r: (r[x], r[y]))
    handles = []
    for m, token in theme.MODELS.items():
        pts = {r["condition"]: xy(r) for r in rows if r["model"] == m}
        style = theme.mark(token)
        ax.plot(*zip(*(pts[c] for c in "ABC"), strict=True), **style | {"marker": "none"}, zorder=2)
        for c, p in pts.items():
            ax.plot(*p, "o", ms=8, mfc=theme.COLOR["paper"], mec=style["color"], mew=theme.LINE["data"], zorder=3)
            ax.annotate(
                c,
                p,
                ha="center",
                va="center",
                fontsize=theme.TEXT["note"],
                zorder=4,
                annotation_clip=False,
                color=theme.text_color(token),
            )
        handles.append(ax.plot([], [], color=style["color"], label=token["label"])[0])
    for c, token in theme.CONDITIONS.items():  # the key to the letters at the points
        name = token["label"].split(maxsplit=1)[1]
        handles.append(ax.plot([], [], ls="none", marker=f"${c}$", color=theme.COLOR["ink"], label=name)[0])
    return handles


def ternary(top: float, left: float, right: float) -> tuple[float, float]:
    """Point of three shares (normalized here) in the triangle (0, 0), (1, 0), (1/2, sqrt(3)/2)."""
    total = top + left + right
    return (right + top / 2) / total, top / total * math.sqrt(3) / 2


def readings(ax, bands: list[dict], columns: list[list[dict]], xs: list[float], top: float, gap: float = 0.045,
             gerade: bool = False) -> None:
    """The observed bands as lines across `ax`; per column a bar for the level that each band is read as.

    Args:
        ax: the axes.
        bands (list[dict]): rows with band_cm1 and text.
        columns (list[list[dict]]): per column rows with band_cm1, e_cm1 and term.
        xs (list[float]): place of each column.
        top (float): upper end of the energy axis, in cm-1.
        gap (float): smallest distance of two labels, as a part of `top`.
        gerade (bool): the complex is octahedral, so its terms carry the index g.
    """
    from tsbench_explore import theme
    from tsbench_explore.levels import spread, symbol

    rows = sorted(bands, key=lambda r: r["band_cm1"])
    heights = spread([r["band_cm1"] for r in rows], gap * top)
    for r, y in zip(rows, heights, strict=True):
        ax.plot([0, xs[-1] + 0.6], [r["band_cm1"]] * 2, color=theme.COLOR["rule"], lw=theme.LINE["thin"], zorder=1)
        ax.text(-0.06, y, r["text"], ha="right", va="center", fontsize=theme.TEXT["label"])
    for x, levels in zip(xs, columns, strict=True):
        levels = sorted(levels, key=lambda r: r["e_cm1"])
        for r, y in zip(levels, spread([r["e_cm1"] for r in levels], gap * top), strict=True):
            ax.plot([x - 0.3, x + 0.1], [r["e_cm1"]] * 2, color=theme.COLOR["ink"], lw=2 * theme.LINE["strong"],
                    solid_capstyle="butt", zorder=3)
            ax.text(x + 0.17, y, symbol(r["term"], gerade), va="center", fontsize=theme.TEXT["label"], zorder=4,
                    bbox={"facecolor": theme.COLOR["paper"], "edgecolor": "none", "pad": 0.6})


def runs_as_marks(ax, x: float, y: float, runs: list[dict], step: float) -> None:
    """One mark per run from `x` to the right, in the order of the models."""
    from tsbench_explore import theme

    order = list(theme.MODELS)
    for k, r in enumerate(sorted(runs, key=lambda r: order.index(r["model"]))):
        ax.plot(x + k * step, y, ls="none", **(theme.mark(theme.MODELS[r["model"]]) | {"label": "_"}))


def square(x: float, y: float, outcome: str, size: float = 0.88):
    """One run (or one spectrum) as a square in the color of its outcome."""
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme

    return Rectangle((x, y), size, size, **theme.area(theme.OUTCOMES[outcome]) | {"label": "_"})
