"""What a run does differently from its own repeats, and which of it goes with a right answer.

Data: calls, results and scripts of the runs with the server and with the shell; verdict and usage record (scores.csv).

Every factor is something a run either did or did not do. A raw comparison of the two groups mixes the factor with the
task and the model: a good model on an easy task does other things than a weak one on a hard task. Each task was given
three times to each model, so the comparison here stays inside a stratum s = one model on one task. With `n1` runs that
did it, `n0` that did not, and shares right `p1` and `p0`, the Mantel-Haenszel difference is

    sum_s w_s (p1_s - p0_s) / sum_s w_s,    w_s = n1_s n0_s / (n1_s + n0_s)

A stratum whose repeats all did the same has w_s = 0: it says nothing and does not count. The runs in the other strata
are the informative ones. `raw_difference` and `difference` are in percentage points.

Factors of the server: all but the first are defined for runs with at least one returned fit, the two on the last fit
also need a parameter that the bands determine and a task with one spectrum. Factors of the shell: all but the use of
the shell and the tokens are defined for runs with Python that parses. The definitions are in `server_factors`,
`shell_factors` and `wrote_more`.

A run chose all this itself, so every difference is an association. The last fit and its misfit come just before the
answer. Many factors were tried after the fact; all of them are in the tables and in the figure, without intervals or p
values.

Falsifier: inside one model and task, a last fit of every value asked for does not go with right answers.
"""

from __future__ import annotations

import ast
import pathlib
import statistics
from collections import defaultdict
from collections.abc import Iterable

from tsbench_explore.data import Study2
from tsbench_explore.fits import FIT_TOOL, FitCall, fit_calls, uses_every_band
from tsbench_explore.record import Result
from tsbench_explore.script_circle import PRINCIPLES
from tsbench_explore.scripts import ingredients, python_pieces

__all__ = ["by_model", "derived", "factors", "run", "server_factors", "shell_factors", "stratified",
           "wrote_more"]

DERIVED = "derived matrix elements"
TOKENS = "wrote more than its repeats"
FACTORS = {
    "C": ("called the server at all", "assigned every band", "2+ fits returned", "a call failed on the way",
          "last fit: all needed values fitted", "last fit: all bands, misfit < 20 cm-1",
              "used another server tool too", TOKENS),
    "B": ("used the shell", DERIVED, "typed a matrix", "3+ shell calls", TOKENS),
}
SMALL_MISFIT = 20.0  # cm-1
MANY_CALLS = 3
FEW = 10     # a model with fewer informative runs gets a dash in the figure


def stratified(rows: Iterable[dict]) -> tuple[float | None, int]:
    """Mantel-Haenszel difference of the share right between runs that did something and runs that did not.

    Args:
        rows (Iterable[dict]): runs with `model`, `task_id`, `right` (bool) and `did` (bool).

    Returns:
        tuple[float | None, int]: the difference in percentage points, None when no stratum has both kinds of runs, and
        the number of runs in the strata that have both.
    """
    strata: dict[tuple, dict[bool, list[bool]]] = defaultdict(lambda: {True: [], False: []})
    for r in rows:
        strata[r["model"], r["task_id"]][r["did"]].append(r["right"])
    total = weights = 0.0
    informative = 0
    for s in strata.values():
        n1, n0 = len(s[True]), len(s[False])
        if n1 and n0:
            weight = n1 * n0 / (n1 + n0)
            total += weight * (sum(s[True]) / n1 - sum(s[False]) / n0)
            weights += weight
            informative += n1 + n0
    return (100 * total / weights if weights else None), informative


def _raw(rows: list[dict]) -> float | None:
    """Difference of the share right in points over all runs, None when one of the groups is empty."""
    share = {k: [r["right"] for r in rows if r["did"] == k] for k in (True, False)}
    if not (share[True] and share[False]):
        return None
    return 100 * (statistics.fmean(share[True]) - statistics.fmean(share[False]))


def _row(runs: list[dict], condition: str, factor: str) -> dict:
    """One factor in one condition, over the runs for which it is defined."""
    rows = [r | {"did": r["factors"][factor]} for r in runs
            if r["condition"] == condition and factor in r["factors"]]
    difference, informative = stratified(rows)
    return {"factor": factor, "n_with": sum(r["did"] for r in rows), "n_runs": len(rows),
            "raw_difference": _raw(rows), "difference": difference, "n_informative": informative}


def factors(runs: list[dict]) -> list[dict]:
    """Every factor of `FACTORS` over all models.

    Args:
        runs (list[dict]): one row per run with `condition`, `model`, `task_id`, `right` and `factors`, a dict from the
            name of each factor that is defined for the run to whether the run did it.

    Returns:
        list[dict]: the rows of `factors.csv`.
    """
    return [{"condition": c} | _row(runs, c, f) for c, names in FACTORS.items() for f in names]


def by_model(runs: list[dict], models: list[str]) -> list[dict]:
    """Every factor of `FACTORS` for each model alone.

    Args:
        runs (list[dict]): as in `factors`.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: the rows of `by_model.csv`.
    """
    return [{"condition": c, "model": m} | _row([r for r in runs if r["model"] == m], c, f)
            for c, names in FACTORS.items() for f in names for m in models]


def _named(call: dict) -> bool:
    """The call gives every band at least one level name; whether the name has the right spin is not asked."""
    names, peaks = call.get("band_labels") or [], call.get("observed_peaks_cm1") or []
    return bool(peaks) and len(names) == len(peaks) and all(names)


def server_factors(task: dict, uses: list[dict], fits: list[FitCall]) -> dict[str, bool]:
    """What a run with the server did.

    Only a call that returned a fit can have named the bands, since a refused name never entered a fit. A parameter
    that the bands leave open is not needed. A series task holds several spectra, and the last fit is only one of them;
    so the two factors on the last fit are not defined there. A small misfit counts only when the fit used every band,
    since a fit of as many bands as parameters is always exact.

    Args:
        task (dict): the task with `required`, `undetermined`, `answer_schema`, `bands_cm1` and `prompt`.
        uses (list[dict]): the tool uses of the run, each with `name` and `input`.
        fits (list[FitCall]): `fits.fit_calls` of the same run.

    Returns:
        dict[str, bool]: the factors that are defined for this run, without `TOKENS`.
    """
    called, named, several, failed, fitted, small, other, _tokens = FACTORS["C"]
    tools = {u["name"] for u in uses if u["name"].startswith("mcp__")}
    out = {called: bool(tools)}
    calls = [u["input"] for u in uses if u["name"] == FIT_TOOL]
    good = [f for f in fits if f.result]
    if not good:
        return out
    out |= {named: any(_named(calls[f.index]) for f in good), several: len(good) > 1, failed: len(good) < len(fits),
            other: any("ts_" in t for t in tools - {FIT_TOOL})}
    needed = [p for p in task["required"] if p not in task["undetermined"]]
    if needed and task["answer_schema"] != "series_v3":
        last = good[-1]
        close = uses_every_band(last, task) and last.result["rmse_cm1"] < SMALL_MISFIT
        out |= {fitted: all(last.determined(p) for p in needed), small: close}
    return out


def derived(trees: list[ast.Module], n_bands: int) -> bool:
    """The code builds matrix elements itself: Wigner or Gaunt coefficients, spherical harmonics or determinants.

    The same rule as in `script_circle` (`scripts.ingredients`): leaving a band out is no determinant.

    Args:
        trees (list[ast.Module]): the parsed Python of one run.
        n_bands (int): number of bands in the task.

    Returns:
        bool: whether any piece shows one of the three.
    """
    return any(ingredients(t, n_bands) & set(PRINCIPLES) for t in trees)


def shell_factors(n_calls: int, trees: list[ast.Module], n_bands: int) -> dict[str, bool]:
    """What a run with the shell did.

    Args:
        n_calls (int): shell calls of the run.
        trees (list[ast.Module]): its Python that parses; without any only the use of the shell is defined.
        n_bands (int): number of bands in the task.

    Returns:
        dict[str, bool]: the factors that are defined for this run, without `TOKENS`.
    """
    used, _derived, typed, many, _tokens = FACTORS["B"]
    out = {used: n_calls > 0}
    if trees:
        out |= {DERIVED: derived(trees, n_bands), typed: any("matrix" in ingredients(t) for t in trees),
                many: n_calls >= MANY_CALLS}
    return out


def wrote_more(tokens: list[float | None]) -> list[bool | None]:
    """For the repeats of one task by one model: output tokens above (True) or below (False) their median.

    Args:
        tokens (list[float | None]): output tokens per repeat, None when the run has no usage record.

    Returns:
        list[bool | None]: None for a repeat at the median or without a record, which is left out.
    """
    known = [t for t in tokens if t is not None]
    middle = statistics.median(known) if known else None
    return [None if t is None or t == middle else t > middle for t in tokens]


def _runs(study: Study2) -> list[dict]:
    """One row per run with a tool, as `factors` takes it."""
    tasks, runs, groups = study.tasks(), [], defaultdict(list)
    for r in study.rows:
        if r["condition"] not in "BC":
            continue
        task, tr = tasks[r["task_id"]], study.transcript(r)
        if r["condition"] == "C":
            did = server_factors(task, tr.tool_uses, fit_calls(tr))
        else:
            trees = [p.tree for p in python_pieces(tr) if p.tree is not None]
            did = shell_factors(int(float(r["n_bash_calls"] or 0)), trees, len(task["bands_cm1"] or []))
        row = {"condition": r["condition"], "model": r["model"], "task_id": r["task_id"],
               "right": r["correct"] == "True", "factors": did,
               "tokens": float(r["output_tokens"]) if r["output_tokens"] else None}
        runs.append(row)
        groups[row["condition"], row["model"], row["task_id"]].append(row)
    for repeats in groups.values():
        for row, more in zip(repeats, wrote_more([x["tokens"] for x in repeats]), strict=True):
            if more is not None:
                row["factors"][TOKENS] = more
    return runs


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    runs = _runs(study)
    tables = {"factors.csv": factors(runs), "by_model.csv": by_model(runs, list(theme.MODELS))}
    return Result(
        name="weights",
        question="What does a run do differently from its own repeats, and which of it goes with a right answer?",
        tables={k: (list(x[0]), x) for k, x in tables.items()}, figure=figure, draws=list(tables),
        notes=["Association: a run chose these things itself, and the last fit comes just before the answer.",
               f"All {sum(map(len, FACTORS.values()))} factors tried are shown; no intervals and no p values.",
               "Only strata of one model on one task whose repeats differ in the factor count."],
    )


def _signed(v: float) -> str:
    """Whole points with a sign and a true minus; zero has no sign."""
    return "0" if round(v) == 0 else f"{v:+.0f}".replace("-", "\u2212")


def _panel(ax, bx, rows: list[dict], cells: dict[tuple[str, str], dict], condition: str) -> None:
    """One condition: the two differences per factor on `ax`, the matched difference per model as numbers on `bx`.

    Args:
        ax: the axes with the marks.
        bx: the axes with the numbers, one column per model.
        rows (list[dict]): the rows of `factors.csv` for the condition, in the order drawn.
        cells (dict[tuple[str, str], dict]): the rows of `by_model.csv` for the condition by factor and model.
        condition (str): "B" or "C".
    """
    from tsbench_explore import theme

    note, ink = theme.TEXT["note"], theme.COLOR["ink"]
    filled = theme.mark(theme.CONDITIONS[condition]) | {"markerfacecolor": theme.CONDITIONS[condition]["color"]}
    empty = filled | {"markerfacecolor": theme.COLOR["paper"]}
    ax.axvline(0, color=ink, lw=theme.LINE["thin"], zorder=1)
    for i, r in enumerate(rows):
        ax.plot([r["raw_difference"], r["difference"]], [i, i], color=theme.COLOR["rule"], lw=theme.LINE["thin"],
                zorder=1)
        ax.plot(r["raw_difference"], i, ls="none", **empty, zorder=2)
        ax.plot(r["difference"], i, ls="none", **filled, zorder=3)
        for j, m in enumerate(theme.MODELS):
            cell = cells[r["factor"], m]
            enough = cell["n_informative"] >= FEW
            bx.text(j, i, _signed(cell["difference"]) if enough else "–", ha="center", va="center", fontsize=note,
                    color=ink if enough else theme.COLOR["muted"])
        bx.text(len(theme.MODELS), i, r["n_informative"], ha="center", va="center", fontsize=note)
    ax.set(xlim=(-35, 58), ylim=(len(rows) - 0.4, -0.6), yticks=range(len(rows)))
    ax.set_yticklabels([r["factor"].replace("< 20 cm-1", "< 20 cm$^{-1}$") for r in rows])
    ax.tick_params(axis="y", which="both", length=0)
    ax.spines["left"].set_visible(False)
    bx.set(xlim=(-0.5, len(theme.MODELS) + 0.5), ylim=ax.get_ylim(), yticks=[])
    bx.set_xticks(range(len(theme.MODELS) + 1), [*(t["label"] for t in theme.MODELS.values()), "runs"])
    bx.tick_params(axis="x", which="both", length=0, labeltop=True, labelbottom=False)
    bx.spines[:].set_visible(False)
    for x in (ax, bx):
        x.grid(False)


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.lines import Line2D

    from tsbench_explore import theme

    panel, note = theme.TEXT["panel"], theme.TEXT["note"]
    fig, axs = theme.figure("double", 118, 2, 2, width_ratios=[1, 1.15], height_ratios=[8, 5])
    titles = {"C": "1  Runs with the server", "B": "2  Runs with the shell"}
    handles, labels = [], []
    for (ax, bx), (c, title) in zip(axs, titles.items(), strict=True):
        rows = sorted((r for r in tables["factors.csv"] if r["condition"] == c), key=lambda r: -r["difference"])
        cells = {(r["factor"], r["model"]): r for r in tables["by_model.csv"] if r["condition"] == c}
        _panel(ax, bx, rows, cells, c)
        ax.set_title(title, fontsize=panel, loc="left")
        bx.set_title("Same task, each model alone (points)", fontsize=panel, loc="left")
        token = theme.mark(theme.CONDITIONS[c])
        for face, text in ((theme.COLOR["paper"], "all runs"), (token["color"], "same task and model")):
            handles.append(Line2D([], [], ls="none", **token | {"markerfacecolor": face}))
            labels.append(f"{title.rsplit(maxsplit=1)[1]}, {text}")
    axs[1, 0].set_xlabel("Difference in correct runs (percentage points)")
    fig.legend(handles, labels, loc="outside lower center", ncols=4, frameon=False, fontsize=note)
    card = theme.Card(
        "What does a run do differently from its own repeats, and which of it goes with a right answer?",
        "paired marks per factor, raw and matched, beside a grid of the matched difference per model",
        (
            ("bars of the share right with and without each factor", "mix the factor with the task and the model"),
            ("one regression with all factors", "suggests a causal weight"),
        ),
    )
    return theme.finish(fig, folder, "weights", card)
