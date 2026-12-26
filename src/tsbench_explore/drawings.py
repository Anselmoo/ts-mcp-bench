"""Two drawings of the study design: what differs between the three conditions, and the order of the tests.

    python -m tsbench_explore.drawings --out results/study-2/analysis/results/drawings [--check]

They stand apart from `ANALYSES` because they rest on no run: an analysis has a result table, a record of the
transcripts it read and a bill of materials, and all three would be empty here. `reproduce.py` draws them together with
the analyses, `--check` compares them byte by byte, and `results/checksums.sha256` holds their sha256.

`three_conditions` holds no data; the curve in it is a sketch with three bands of [Ni(H2O)6]2+. The colors and text
sizes that no other figure has are under "schematic" in `tokens.json`. `test_order` takes the number of tasks per
hypothesis from the task set, sorted into strata by the function of the preregistered analysis.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile
from collections import Counter

from tsbench_explore import theme
from tsbench_explore.data import sha256_file

__all__ = ["DRAWINGS", "TASKS", "draw_all", "main", "tested_tasks"]

TASKS = pathlib.Path(__file__).resolve().parents[1] / "tsbench" / "data" / "tasks" / "v3" / "tasks.jsonl"


def tested_tasks(path: pathlib.Path = TASKS) -> dict[str, int]:
    """Confirmatory tasks per stratum, without the classes that the plan keeps out of the tests.

    Args:
        path (pathlib.Path): the task set, one JSON record per line; `tasks.sha256` beside it must match.

    Returns:
        dict[str, int]: stratum ("S1", "S2", "S3") -> number of tasks.

    Raises:
        ValueError: the file is not the frozen task set.
    """
    from tsbench.stats.families import STRATA, stratum_of

    if sha256_file(path) != path.with_name("tasks.sha256").read_text(encoding="utf-8").split()[0]:
        raise ValueError(f"{path.name}: differs from tasks.sha256")
    tasks = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    n = Counter(stratum_of(t["class"]) for t in tasks if t["split"] == "confirmatory")
    return {s: n[s] for s in STRATA}


class _Sheet:
    """A page of 1500 x 1024 units, y downwards, with the few shapes `three_conditions` is made of."""

    WIDE, HIGH = 1500, 1024

    def __init__(self) -> None:
        self.look = theme.TOKENS["schematic"]
        self.size = self.look["text_pt"]
        self.fig, self.ax = theme.figure("double", theme.WIDTH_MM["double"] * self.HIGH / self.WIDE)
        self.fig.set_layout_engine("none")
        self.ax.set_position((0, 0, 1, 1))
        self.ax.set(xlim=(0, self.WIDE), ylim=(self.HIGH, 0))
        self.ax.axis("off")

    def words(self, x: float, y: float, text: str, size: str = "step", color: str = "ink", **more) -> None:
        """Text at (x, y), left and centered on the line unless `more` says otherwise."""
        self.ax.text(x, y, text, fontsize=self.size[size], color=self.look[color],
                     **{"ha": "left", "va": "center", "linespacing": 1.15, **more})

    def box(self, x0: float, y0: float, x1: float, y1: float, text: str = "", fill: str = "paper",
            size: str = "box") -> None:
        """A box with round corners from (x0, y0) to (x1, y1) and its text in the middle."""
        from matplotlib.patches import FancyBboxPatch

        r = 12
        self.ax.add_patch(FancyBboxPatch((x0 + r, y0 + r), x1 - x0 - 2 * r, y1 - y0 - 2 * r,
                                         boxstyle=f"round,pad={r}", facecolor=self.look[fill],
                                         edgecolor=self.look["ink"], lw=0.8))
        if text:
            self.words((x0 + x1) / 2, (y0 + y1) / 2, text, size, ha="center")

    def arrow(self, x0: float, x1: float, y: float, text: str, dy: float) -> None:
        """An arrow at height y from x0 to x1, its text `dy` below the line."""
        self.ax.annotate("", (x1, y), (x0, y), arrowprops={
            "arrowstyle": "-|>", "color": self.look["ink"], "lw": 0.8, "shrinkA": 0, "shrinkB": 0,
            "mutation_scale": 7})
        self.words((x0 + x1) / 2, y + dy, text, "arrow", "soft", ha="center")


def _task(sheet: _Sheet) -> None:
    """The box on top: a sketched spectrum and what every condition is given and asked."""
    import numpy as np

    sheet.box(35, 35, 1465, 212)
    x = np.linspace(102, 393, 600)
    bands = ((126.5, 55, 11.5), (187, 60, 14), (328.5, 99, 17))  # middle, height, width
    curve = 183.5 - sum(h * np.exp(-((x - m) / w) ** 2 / 2) for m, h, w in bands)
    sheet.ax.plot(x, curve, color=sheet.look["ink"], lw=1)
    sheet.ax.plot([87, 407], [184, 184], color=sheet.look["ink"], lw=0.8)
    for (m, _h, _w), y, text in zip(bands, (117, 112, 73), ("8500", "13500", "25300"), strict=True):
        sheet.words(m, y, text, "band", "soft", ha="center")
    sheet.words(450, 86, "The same task in every condition", "head", weight="bold")
    sheet.words(450, 135, "Band positions of a complex, in cm$^{-1}$, and what is known about them")
    sheet.words(450, 174, "Asked for: Dq, $B$ and in part $C$, or “undetermined”")


def _conditions(sheet: _Sheet) -> None:
    """The middle row: the model alone, with its own program, and with the server."""
    for letter, x0, name in (("A", 35, "No tools"), ("B", 529, "Shell"), ("C", 1023, "TanabeSugano server")):
        sheet.words(x0, 274, letter, "letter", weight="bold", va="baseline")
        sheet.words(x0 + 53, 272, name, "head", weight="bold", va="baseline")
        sheet.box(x0, 326, x0 + 159, 424, "Language\nmodel", "model")
    sheet.words(282, 374, "answers\nin text only", "note", "soft", ha="center")
    for x0, there, back, tool, fill, below in (
            (529, "code", "output", "Own Python\nprogram", "program", "NumPy, SciPy, SymPy"),
            (1023, "tool call", "result", "Tested solver,\n22 tools", "server", "over MCP, no shell")):
        sheet.arrow(x0 + 165, x0 + 277, 358, there, -21)
        sheet.arrow(x0 + 277, x0 + 165, 392, back, 19)
        sheet.box(x0 + 283, 326, x0 + 442, 424, tool, fill, "cell")
        sheet.words(x0 + 362.5, 454, below, "below", "soft", ha="center")


def _steps(sheet: _Sheet) -> None:
    """The table at the bottom: who supplies each step of the analysis under A, B and C."""
    sheet.words(35, 519, "Who supplies each step of the analysis", "head", weight="bold")
    columns = ((582, 856), (886, 1160), (1191, 1465))
    for (a, b), letter in zip(columns, "ABC", strict=True):
        sheet.words((a + b) / 2, 563, letter, "column", ha="center", weight="bold")
    model, own, server = ("model", "model"), ("code written\nby the model", "program"), ("server", "server")
    rows = (
        ("Energy matrices of the $d^{n}$ ion", (model, own, server)),
        ("Diagonalization and fit", (model, own, server)),
        ("Assignment of the bands to levels", (model, model, model)),
        ("Judging what the bands determine", (model, model, ("model, with a\nserver message", "model"))),
    )
    for k, (step, cells) in enumerate(rows):
        y = 592 + 101.5 * k
        sheet.words(35, y + 41, step)
        for (a, b), (text, fill) in zip(columns, cells, strict=True):
            sheet.box(a, y, b, y + 83, text, fill, "cell")


def three_conditions(folder: pathlib.Path) -> list[str]:
    """What a run is given without tools, with the shell and with the server, and who does which step."""
    sheet = _Sheet()
    _task(sheet)
    _conditions(sheet)
    _steps(sheet)
    card = theme.Card(
        "What differs between the three conditions?",
        "block diagram with a table of steps",
        (
            ("sentence", "the steps in three conditions are hard to hold in mind"),
            ("sequence diagram", "shows the calls and not who does which step"),
        ),
    )
    return theme.finish(sheet.fig, folder, "three_conditions", card, schematic=True)


class _Flow:
    """The shapes of a flow chart, in the units of `ax`, all centered on (x, y)."""

    def __init__(self, ax) -> None:
        self.ax = ax

    def words(self, x: float, y: float, text: str, **more) -> None:
        """Text of one or more lines inside a shape."""
        self.label(x, y, text, linespacing=1.35, **more)

    def label(self, x: float, y: float, text: str, **more) -> None:
        """One line of text beside an arrow."""
        self.ax.text(x, y, text, fontsize=theme.TEXT["label"], **{"ha": "center", "va": "center", "zorder": 3, **more})

    def box(self, x: float, y: float, w: float, h: float, text: str = "", r: float = 1.2, fill: str = "paper") -> None:
        """A box of width w and height h with corners of radius r."""
        from matplotlib.patches import FancyBboxPatch

        self.ax.add_patch(FancyBboxPatch((x - w / 2 + r, y - h / 2 + r), w - 2 * r, h - 2 * r,
                                         boxstyle=f"round,pad={r}", facecolor=theme.COLOR[fill],
                                         edgecolor=theme.COLOR["ink"], lw=theme.LINE["data"], zorder=2))
        self.words(x, y, text)

    def decision(self, x: float, y: float, text: str) -> None:
        """A diamond, 66 wide and 29 high."""
        from matplotlib.patches import Polygon

        self.ax.add_patch(Polygon([(x - 33, y), (x, y + 14.5), (x + 33, y), (x, y - 14.5)],
                                  facecolor=theme.COLOR["paper"], edgecolor=theme.COLOR["ink"],
                                  lw=theme.LINE["data"], zorder=2))
        self.words(x, y, text)

    def line(self, *way: tuple[float, float]) -> None:
        self.ax.plot(*zip(*way, strict=True), color=theme.COLOR["ink"], lw=theme.LINE["data"], zorder=1)

    def arrow(self, *way: tuple[float, float]) -> None:
        """A line through the points of `way` with its head at the last one."""
        self.line(*way[:-1])
        self.ax.annotate("", way[-1], way[-2], arrowprops={
            "arrowstyle": "-|>", "color": theme.COLOR["ink"], "lw": theme.LINE["data"], "shrinkA": 0, "shrinkB": 0})


def test_order(folder: pathlib.Path) -> list[str]:
    """The preregistered tests as a flow chart: H2 only after H1, H3a to H3c only after H2."""
    n = tested_tasks()
    total = sum(n.values())
    fig, ax = theme.figure("double", 118)
    ax.set(xlim=(0, 180), ylim=(-1, 118), aspect="equal")
    ax.axis("off")
    flow, mid, out = _Flow(ax), 76, 158
    flow.box(mid, 112.5, 44, 9, "all runs scored", 4.4, "region")
    flow.decision(mid, 88, f"$\\bf{{H1}}$\nserver better\nthan no tools\n({total} tasks)")
    flow.decision(mid, 50, f"$\\bf{{H2}}$\nserver better\nthan the shell\n({total} tasks)")
    flow.arrow((mid, 108), (mid, 102.5))
    flow.arrow((mid, 73.5), (mid, 64.5))
    flow.label(mid + 2, 69, "supported", ha="left")
    for y in (88, 50):
        flow.arrow((mid + 33, y), (out - 17, y))
        flow.label((mid + 33 + out - 17) / 2, y + 1.2, "not supported", va="bottom")
        flow.box(out, y, 34, 9, "end of the tests", 4.4, "region")
    flow.label(mid + 2, 32.8, "supported", ha="left")
    flow.line((mid, 35.5), (mid, 29.5))
    for name, stratum, text, x in (("H3a", "S1", "known assignment", 24),
                                   ("H3b", "S2", "assignment or\nspin state open", mid),
                                   ("H3c", "S3", "intervals\nand series", 128)):
        flow.arrow((mid, 29.5), (x, 29.5), (x, 24))
        flow.box(x, 12, 46, 24)
        flow.words(x, 18, f"$\\bf{{{name}}}$\nserver better than the shell:")
        flow.words(x, 14, f"{text}\n({n[stratum]} tasks)", va="top")
    card = theme.Card(
        "In which order were the hypotheses tested?",
        "flow chart with one decision per hypothesis",
        (("numbered list", "hides where the testing stops"), ("table", "shows no order")),
        status="confirmatory",
    )
    return theme.finish(fig, folder, "test_order", card)


# file stem -> (function that draws it, what it is made from)
DRAWINGS = {
    "three_conditions": (three_conditions, "no data"),
    "test_order": (test_order, "Task set v3"),
}


def draw_all(folder: pathlib.Path) -> list[str]:
    """Draw every entry of `DRAWINGS` into `folder`; the names of the files."""
    folder.mkdir(parents=True, exist_ok=True)
    return [name for draw, _source in DRAWINGS.values() for name in draw(folder)]


def _differences(fresh: pathlib.Path, delivered: pathlib.Path) -> list[str]:
    """Files that only one of the two folders has, or that differ."""
    names = {p.name for folder in (fresh, delivered) if folder.is_dir() for p in folder.iterdir()}
    return [n for n in sorted(names) if not (fresh / n).is_file() or not (delivered / n).is_file()
            or (fresh / n).read_bytes() != (delivered / n).read_bytes()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tsbench_explore.drawings", description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=pathlib.Path)
    ap.add_argument("--check", action="store_true", help="compare with the delivered files; write nothing")
    args = ap.parse_args(argv)
    if not args.check:
        print(f"drawings: {len(draw_all(args.out))} files in {args.out}")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        draw_all(pathlib.Path(tmp))
        stale = _differences(pathlib.Path(tmp), args.out)
    print(f"drawings: {'identical' if not stale else 'differs: ' + ', '.join(stale)}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
