"""Do the models correct the functions they wrote wrong? A recorded test of single functions, first and last version.

Data: `results/study-2/analysis/function-tests/verdicts.csv`, pinned by its sha256 in `pins.toml`. It was made once by
running single functions out of the programs of condition B in a sandbox and comparing what they return with a
reference. This analysis reads the recorded table and runs nothing of a model; how to repeat the test stands in the
README beside the table.

A function is one name in one run. `first` and `last` are its first and last version, `only` a function that never
changed; versions between them were not tested. A function that only calls another tested one is left out, and so is one
that returns no energies. The verdict "right up to a convention" (a sign or a factor that depends on k only) counts as
right here.

Computation: of the functions whose first version was wrong, how many the run corrected, how many it changed without
getting them right, how many ended untested, and how many it never changed. A run may leave a wrong function and go on
with another of a new name; this counts as never changed. `not_testable.csv` counts the functions whose last version
could not be tested: they rest on a file or module, met a limit of time or memory, or took arguments that did not fit.

Falsifier: Gemma and Qwen correct as large a share of their wrong functions as the other four models.
"""

from __future__ import annotations

import csv
import pathlib
import tomllib
from collections import Counter

from tsbench_explore.data import Study2, sha256_file
from tsbench_explore.record import Result

__all__ = ["RECORDED", "ending", "endings", "recorded", "run"]

REPO = pathlib.Path(__file__).resolve().parents[2]
RECORDED = "results/study-2/analysis/function-tests/verdicts.csv"
PINS = "results/study-2/analysis/pins.toml"
RIGHT = ("right", "right up to a convention")
ENDS = ("corrected", "changed, still not right", "changed, last version not testable", "never changed")
UNTESTED = "not testable"
BROKEN = "fails to run"


def recorded(repo: pathlib.Path = REPO) -> list[dict]:
    """The rows of the recorded table, after its sha256 matched `pins.toml`.

    Raises:
        ValueError: the table is not the pinned one.
    """
    pins = tomllib.loads((repo / PINS).read_text(encoding="utf-8"))
    if sha256_file(repo / RECORDED) != pins["function_tests"]["verdicts.csv"]:
        raise ValueError(f"{RECORDED}: differs from pins.toml")
    with (repo / RECORDED).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def ending(last: str | None) -> str:
    """What became of a function that did not work at first, a member of `ENDS`.

    Args:
        last (str | None): the verdict on its last version, None when it never changed.
    """
    if last is None:
        return ENDS[3]
    return ENDS[0] if last in RIGHT else ENDS[2] if last == UNTESTED else ENDS[1]


def endings(rows: list[dict], first: str) -> Counter:
    """(model, ending) -> functions whose first version has the verdict `first`.

    A changed function whose last version was left out of the test (it returns no energies any more) is not counted.

    Args:
        rows (list[dict]): the recorded rows with `model`.
        first (str): the verdict on the first or only version.
    """
    versions: dict[tuple[str, str], dict[str, dict]] = {}
    for r in rows:
        versions.setdefault((r["run_id"], r["function"]), {})[r["version"]] = r
    out: Counter = Counter()
    for v in versions.values():
        if "only" in v and v["only"]["verdict"] == first:
            out[v["only"]["model"], ending(None)] += 1
        elif "first" in v and "last" in v and v["first"]["verdict"] == first:
            out[v["last"]["model"], ending(v["last"]["verdict"])] += 1
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    model = {r["run_id"]: r["model"] for r in study.rows if r["condition"] == "B"}
    rows = [r | {"model": model[r["run_id"]]} for r in recorded()]
    study.inputs[RECORDED] = sha256_file(REPO / RECORDED)
    models, tables = list(theme.MODELS), {}
    for name, first in (("wrong.csv", "wrong"), ("broken.csv", BROKEN)):
        n = endings(rows, first)
        tables[name] = [{"model": m, "n_wrong": sum(n[m, e] for e in ENDS), "n_changed": sum(n[m, e] for e in ENDS[:3]),
                         "n_corrected": n[m, ENDS[0]], "n_still_wrong": n[m, ENDS[1]], "n_ended_untested": n[m,
                             ENDS[2]],
                         "n_never_changed": n[m, ENDS[3]]} for m in models]
    final = [r for r in rows if r["version"] != "first"]
    tables["not_testable.csv"] = [{"model": m, "n_functions": len(s),
                                   "n_not_testable": sum(r["verdict"] == UNTESTED for r in s)}
                                  for m in models for s in [[r for r in final if r["model"] == m]]]
    kinds = Counter((r["kind"], r["model"], r["version"] != "first", r["verdict"]) for r in rows)
    tables["verdicts.csv"] = [{"kind": k, "model": m, "last_version": last, "verdict": v, "n_functions": n}
                              for (k, m, last, v), n in sorted(kinds.items())]
    return Result(
        name="repair",
        question="Do the models correct the functions that they wrote wrong?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure,
        draws=["wrong.csv", "not_testable.csv"],
        notes=["The verdicts are a recorded result; this analysis runs no code of a model.",
               "About 100 verdicts were read by eye, mostly wrong ones; the matcher was corrected three times on the "
               "way.", "Only functions that could be tested alone; versions between first and last were not tested."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    label, note, panel = (theme.TEXT[k] for k in ("label", "note", "panel"))
    wrong, untested = ({r["model"]: r for r in tables[k]} for k in ("wrong.csv", "not_testable.csv"))
    fig, (ax, bx) = theme.figure("double", 82, 1, 2, width_ratios=[1.65, 1])
    kinds = (("right", "n_corrected"), ("wrong", "n_still_wrong"), ("none", "n_ended_untested"))
    wide = 22
    for i, (m, token) in enumerate(theme.MODELS.items()):
        r, y = wrong[m], 3 * i
        squares = [o for o, k in kinds for _ in range(r[k])]
        for k, o in enumerate(squares):
            ax.add_patch(square(k % wide, y + k // wide, o))
        ax.text(-0.6, y + 0.94, token["label"], ha="right", va="center", fontsize=label)
        ax.text(wide + 0.5, y + 0.94, f"{r['n_corrected']} of {r['n_changed']}", va="center", fontsize=label)
        bx.barh(y + 0.94, r["n_never_changed"], height=1.6, color=theme.COLOR["muted"])
        bx.text(r["n_never_changed"] + 4, y + 0.94, r["n_never_changed"], va="center", fontsize=label)
        bx.text(228, y + 0.94, untested[m]["n_not_testable"], ha="right", va="center", fontsize=label)
    ax.text(wide + 0.5, -0.5, "corrected", va="bottom", fontsize=note)
    bx.text(228, -0.5, "last version\nnot testable", ha="right", va="bottom", fontsize=note, linespacing=1.2)
    ax.set(xlim=(-5.5, wide + 5), ylim=(17.6, -1.6), aspect="equal")
    ax.axis("off")
    bx.set(xlim=(0, 230), ylim=(17.6, -1.6), xticks=[0, 50, 100, 150])
    bx.minorticks_off()
    bx.set_yticks([3 * i + 0.94 for i in range(6)], [t["label"] for t in theme.MODELS.values()], fontsize=label)
    bx.tick_params(axis="y", which="both", length=0)
    bx.set_xlabel("Functions", x=0.33)
    bx.spines["bottom"].set_bounds(0, 170)
    ax.set_title("1  Wrong at first, changed later", fontsize=panel, loc="left")
    bx.set_title("2  Wrong, never changed", fontsize=panel, loc="left")
    fig.legend([Patch(**theme.area(theme.OUTCOMES[o])) for o, _k in kinds],
               ["last version correct", "last version still incorrect", "last version not testable"],
               loc="outside lower center", ncols=3, frameon=False, fontsize=note)
    card = theme.Card(
        "Do the models correct the functions that they wrote wrong?",
        "one square per changed function, beside the wrong functions that stayed as they were",
        (
            ("share of functions corrected", "leaves out the functions that were never changed"),
            ("flow from first to last verdict", "many branches with few functions"),
        ),
    )
    return theme.finish(fig, folder, "repair", card)
