"""Does what one example shows hold for every comparable spectrum?

Four figures show one spectrum that was picked by hand after the study. Here the same quantity is computed for every
spectrum of the task set on which it is defined.

Data: names sent, fits returned and verdicts of all runs with the server (transcripts, scores.csv), bands and levels of
the reference (task records). Computation, per spectrum: share of runs right among those that assigned every band and
those that did not; the same for runs that saw a fit of every band with a misfit under 1.5 cm-1 and those that never
did (`fits.uses_every_band`); both only where each group has at least 3 runs. Simulation: misfit at the reference with
Dq or B 10 % too high; smallest misfit any Dq and B can reach with C 30 % too low or too high. Tetrahedral spectra
enter with a negative Dq. C is that of the key, else of the reference fit, else the ratio C/B that the task gives.

In most spectra without a spin-forbidden band the energies do not contain C, so an error in C moves no level. In
low-spin d6 the spin-allowed bands do depend on C (1T1g = 10Dq - C in a strong field). There C is hidden and not absent:
with two bands, Dq and B absorb its error (`C_30_off_held` is the misfit with both held). A spectrum whose reference
misses the bands by more than 300 cm-1 would be left out and listed in `left_out.csv`; there is none.

Two figures: `other_cases` for naming and for a nearly exact fit, `other_cases_b` for the cost of a wrong Dq, B or C. In
each the hand-picked example is marked.

Falsifier: the example is the only spectrum that shows its effect.
"""

from __future__ import annotations

import itertools
import pathlib

from tsbench_explore import misfit_landscape, named_levels, run_strips, what_fixes_c
from tsbench_explore.data import Study2
from tsbench_explore.fits import FIT_TOOL, fit_calls, uses_every_band
from tsbench_explore.reading import signed
from tsbench_explore.record import Result

__all__ = ["direction", "hidden", "run", "within_model"]

AT_LEAST = 3
MISSES = 300.0


def direction(yes: tuple[int, int], no: tuple[int, int]) -> str:
    """ "higher", "equal" or "lower": share right of the first group against the second, as (right, runs)."""
    a, b = yes[0] * no[1], no[0] * yes[1]
    return "higher" if a > b else "lower" if a < b else "equal"


def _named(tr, n_bands: int) -> bool:
    calls = (u["input"] for u in tr.tool_uses if u["name"] == FIT_TOOL)
    return any(len(n := c.get("band_labels") or []) == n_bands and all(n) for c in calls)


def _groups(study: Study2, tasks: dict) -> tuple[list[dict], list[dict]]:
    """The two comparisons per spectrum, and the single runs behind them.

    Args:
        study (Study2): the verified run data.
        tasks (dict): the task records by id.

    Returns:
        tuple[list[dict], list[dict]]: the rows of `groups.csv`, and those of `group_runs.csv` with one row per run and
            comparison: its model, the group it chose (`yes`) and whether it is `right`.
    """
    out, n, runs = [], {}, []
    for r in study.rows:
        bands = tasks[r["task_id"]].get("bands_cm1")
        if r["condition"] != "C" or not bands:
            continue
        tr = study.transcript(r)
        fits = [f for f in fit_calls(tr) if f.result]
        right = r["correct"] == "True"
        who = {"task_id": r["task_id"], "model": r["model"], "k_index": r["k_index"]}
        if any(u["name"] == FIT_TOOL for u in tr.tool_uses):
            named = _named(tr, len(bands))
            n.setdefault(("names", r["task_id"], named), []).append(right)
            runs.append({"what": "names", **who, "yes": named, "right": right})
        if fits:
            good = any(uses_every_band(f, tasks[r["task_id"]]) and f.result["rmse_cm1"] < run_strips.GOOD for f in fits)
            n.setdefault(("good fit", r["task_id"], good), []).append(right)
            runs.append({"what": "good fit", **who, "yes": good, "right": right})
    example = {"names": named_levels.TASK, "good fit": run_strips.TASK}
    for what, i in sorted({k[:2] for k in n}):
        yes, no = (n.get((what, i, v), []) for v in (True, False))
        if min(len(yes), len(no)) >= AT_LEAST:
            out.append(
                {
                    "what": what,
                    "task_id": i,
                    "d": tasks[i]["d_count"],
                    "n_yes": len(yes),
                    "n_yes_right": sum(yes),
                    "n_no": len(no),
                    "n_no_right": sum(no),
                    "direction": direction((sum(yes), len(yes)), (sum(no), len(no))),
                    "example": i == example[what],
                }
            )
    kept = {(r["what"], r["task_id"]) for r in out}
    return out, [r for r in runs if (r["what"], r["task_id"]) in kept]


def hidden(cost: dict) -> bool:
    """The bands depend on C, but Dq and B absorb an error in it: only the misfit with both held shows the error."""
    return cost["C_30_off"] <= 1 < cost["C_30_off_held"]


def within_model(group_runs: list[dict]) -> list[dict]:
    """The same comparison inside one model: only pairs of model and spectrum with runs in both groups.

    Args:
        group_runs (list[dict]): rows of `group_runs.csv`.

    Returns:
        list[dict]: per comparison the number of pairs (`n_pairs`), those whose runs fall in both groups (`n_mixed`),
            and how often the first group of a mixed pair has the higher, equal or lower share right.
    """
    out = []
    for what in ("names", "good fit"):
        pairs: dict[tuple[str, str], dict[bool, list[bool]]] = {}
        for r in group_runs:
            if r["what"] == what:
                pairs.setdefault((r["task_id"], r["model"]), {True: [], False: []})[r["yes"]].append(r["right"])
        found = [direction(*((sum(p[v]), len(p[v])) for v in (True, False))) for p in pairs.values() if all(p.values())]
        out.append({"what": what, "n_pairs": len(pairs), "n_mixed": len(found),
                    **{f"n_{k}": found.count(k) for k in ("higher", "equal", "lower")}})
    return out


def _c_of(ref: dict, record: dict) -> float:
    """C of a spectrum in cm-1: from the key, else from the reference fit, else the ratio C/B that the task gives.

    Args:
        ref (dict): Dq, B and C of the key.
        record (dict): the reference record with the fit (`global`) and the parameters the task fixes (`fixed`).
    """
    return ref.get("C") or record["global"].get("C") or record["fixed"]["C_over_B"] * ref["B"]


def run(study: Study2) -> Result:
    tasks, refs = study.tasks(), study.references()
    groups, group_runs = _groups(study, tasks)
    costs, left_out = [], []
    for i, t in sorted(tasks.items()):
        ref, fit = t["reference"] or {}, (refs[i] or {}).get("global") or {}
        if not (ref.get("Dq") and ref.get("B") and fit.get("levels")):
            continue
        d, bands, c = t["d_count"], refs[i]["fitted_bands_cm1"], _c_of(ref, refs[i])
        dq = signed(t, ref["Dq"])

        def off(x, y, names, d=d, dq=dq, b=ref["B"], c=c, bands=bands):
            return misfit_landscape.misfit(d, dq * x, b * y, c, list(names), bands)

        names = min(itertools.permutations(fit["levels"]), key=lambda p: off(1, 1, p))
        base = off(1, 1, names)
        if base > MISSES:
            left_out.append({"task_id": i, "d": d, "misfit_cm1": base})
            continue
        at = [what_fixes_c.misfit(d, bands, list(names), c * k, (dq, ref["B"])) for k in (1, 0.7, 1.3)]
        held = min(misfit_landscape.misfit(d, dq, ref["B"], c * k, list(names), bands) for k in (0.7, 1.3))
        costs.append(
            {
                "task_id": i,
                "d": d,
                "geometry": t["geometry"],
                "misfit_cm1": base,
                "Dq_10_high": off(1.1, 1, names),
                "B_10_high": off(1, 1.1, names),
                "C_30_off": min(at[1:]) - at[0],
                "C_30_off_held": held - base,
                "n_bands": len(bands),
                "spin_forbidden_band": any(n[0] != fit["ground"][0] for n in names),
                "example_B": i == misfit_landscape.TASK,
                "example_C": i in what_fixes_c.TASKS,
            }
        )
    summary = [
        {
            "what": w,
            "n_spectra": len(s),
            **{f"n_{k}": sum(r["direction"] == k for r in s) for k in ("higher", "equal", "lower")},
        }
        for w in ("names", "good fit")
        for s in [[r for r in groups if r["what"] == w]]
    ]
    summary.append(
        {
            "what": "Dq costs more than B",
            "n_spectra": len(costs),
            "n_higher": sum(r["Dq_10_high"] > r["B_10_high"] for r in costs),
            "n_equal": 0,
            "n_lower": sum(r["Dq_10_high"] < r["B_10_high"] for r in costs),
        }
    )
    for forbidden in (False, True):
        s = [r for r in costs if r["spin_forbidden_band"] == forbidden]
        summary.append(
            {
                "what": f"C matters, {'with' if forbidden else 'without'} a spin-forbidden band",
                "n_spectra": len(s),
                "n_higher": sum(r["C_30_off"] > 1 for r in s),
                "n_equal": sum(r["C_30_off"] <= 1 for r in s),
                "n_lower": 0,
            }
        )
    allowed = [r for r in costs if not r["spin_forbidden_band"]]
    summary += [{"what": w, "n_spectra": len(allowed), "n_higher": n, "n_equal": len(allowed) - n, "n_lower": 0}
                for w, n in (("bands depend on C, without a spin-forbidden band", sum(hidden(r) for r in allowed)),
                             ("as many bands as Dq and B, without a spin-forbidden band",
                              sum(r["n_bands"] <= 2 for r in allowed)))]
    left_out = left_out or [{"task_id": "", "d": None, "misfit_cm1": None}]
    tables = {"groups.csv": groups, "costs.csv": costs, "summary.csv": summary, "left_out.csv": left_out,
              "group_runs.csv": group_runs, "within_model.csv": within_model(group_runs)}
    return Result(
        name="other_cases",
        question="Does what one example shows hold for every comparable spectrum?",
        tables={k: (list(v[0]), v) for k, v in tables.items()},
        figure=figure,
        draws=["groups.csv", "costs.csv", "group_runs.csv"],
        notes=["The runs chose themselves whether to send names and how often to fit: association, not cause."],
        simulation={
            "function": "tanabesugano.mcp._compute.compute_point",
            "input": "every spectrum with a reference: Dq or B 10 % high, C 30 % low or high",
            "output": "costs.csv",
        },
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    return _what_runs_did(folder, tables) + _cost(folder, tables)


def _what_runs_did(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    """`other_cases`: runs that assigned every band, or saw a nearly exact fit, against the others, per spectrum."""
    from tsbench_explore import theme

    ink, rule, paper = (theme.COLOR[k] for k in ("ink", "rule", "paper"))
    note, thin, models = theme.TEXT["note"], theme.LINE["thin"], list(theme.MODELS)
    good, wrong = (theme.text_color(theme.OUTCOMES[k]) for k in ("right", "wrong"))
    fig, axs = theme.figure("double", 104, 1, 2)
    heads = {
        "names": ("Assigning the bands", "every band assigned", "not assigned"),
        "good fit": ("Seeing a nearly exact fit", "saw one", "never saw one"),
    }
    for ax, (what, (title, yes, no)) in zip(axs, heads.items(), strict=True):
        rows = [r for r in tables["groups.csv"] if r["what"] == what]
        for y, r in enumerate(rows):
            a, b = r["n_yes_right"] / r["n_yes"], r["n_no_right"] / r["n_no"]
            ax.plot([a, b], [y, y], color=ink if r["example"] else rule, lw=1.6 if r["example"] else thin, zorder=1)
            ax.plot(b, y, "o", ms=5, mfc=paper, mec=ink, mew=0.8, zorder=2)
            ax.plot(a, y, "o", ms=3.2, mfc=ink, mec=ink, mew=0, zorder=3)
            ax.text(
                -0.07,
                y,
                f"d$^{r['d']}$  {r['task_id'][5:7]}-{r['task_id'][-2:]}",
                ha="right",
                va="center",
                fontsize=note,
                fontweight="bold" if r["example"] else "normal",
            )
            for at, side in ((1.12, True), (2.02, False)):
                own = [q for q in tables["group_runs.csv"]
                       if (q["what"], q["task_id"], q["yes"]) == (what, r["task_id"], side)]
                own.sort(key=lambda q: (models.index(q["model"]), q["k_index"]))
                for j, q in enumerate(own):
                    ax.plot(at + 0.063 * j, y, **what_fixes_c.shaped(q["model"], good if q["right"] else wrong, 2.9))
        ax.set_title(title, fontsize=theme.TEXT["label"], loc="left")
        ax.text(1.09, -0.75, yes, va="bottom", fontsize=note)
        ax.text(1.99, -0.75, no, va="bottom", fontsize=note)
        last = 2.02 + 0.063 * (max(r["n_no"] for r in rows) - 1)  # the longest row of runs must fit
        ax.set(xlim=(-0.05, max(2.85, last + 0.05)), ylim=(len(rows) - 0.4, -2.2), yticks=[], xticks=[0, 0.5, 1])
        ax.minorticks_off()
        ax.set_xlabel("Share of correct runs", x=0.19)
        ax.spines["left"].set_visible(False)
        ax.spines["bottom"].set_bounds(0, 1)
        handles = [
            ax.plot([], [], "o", ms=3.2, mfc=ink, mec=ink, mew=0)[0],
            ax.plot([], [], "o", ms=5, mfc=paper, mec=ink, mew=0.8)[0],
        ]
        ax.legend(handles, [yes, no], loc="lower left", fontsize=note, frameon=False, ncols=2,
                  bbox_to_anchor=(0.45, -0.16))
    shapes = [axs[0].plot([], [], **what_fixes_c.shaped(m, ink, 4))[0] for m in models]
    shapes += [axs[0].plot([], [], "s", ms=4, mew=0, color=k)[0] for k in (good, wrong)]
    names = [*(t["label"] for t in theme.MODELS.values()), "run correct", "run wrong"]
    fig.legend(shapes, names, loc="outside lower center", ncols=8, frameon=False, fontsize=note)
    card = theme.Card(
        "Do runs do better on every spectrum when they assign the bands or see a nearly exact fit?",
        "one row per comparable spectrum with both groups and every run, the example in bold",
        (
            ("one check per figure", "the reader cannot see at once which examples hold"),
            ("one common effect size", "hides on which spectra nothing changes"),
        ),
    )
    return theme.finish(fig, folder, "other_cases", card)


def _cost(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    """`other_cases_b`: how far the levels move off the bands when Dq, B or C is wrong, per spectrum."""
    from tsbench_explore import theme

    ink, rule, grid, paper = (theme.COLOR[k] for k in ("ink", "rule", "grid", "paper"))
    note, thin = theme.TEXT["note"], theme.LINE["thin"]
    fig, (ax, bx) = theme.figure("double", 74, 1, 2)
    ax.plot([100, 4000], [100, 4000], color=rule, lw=thin)
    for r in tables["costs.csv"]:
        own = r["example_B"]
        ax.plot(r["B_10_high"], r["Dq_10_high"], "o" if r["geometry"] == "Oh" else "v", ms=5 if own else 3.6, mew=0.8,
                mec=ink, mfc=ink if own else paper)
        if r["Dq_10_high"] < r["B_10_high"]:
            side = -1 if r["task_id"].endswith("K1_anchor-07") else 1  # K1-08 stands right beside it
            ax.annotate(f"{r['task_id'][5:7]}-{r['task_id'][-2:]}", (r["B_10_high"], r["Dq_10_high"]), (4 * side, -1),
                        textcoords="offset points", va="center", ha="left" if side > 0 else "right", fontsize=note)
    ax.set(
        xscale="log",
        yscale="log",
        xlim=(150, 1500),
        ylim=(300, 4500),
        xlabel="Misfit with $B$ 10 % high (cm$^{-1}$, log scale)",
        ylabel="Misfit with $Dq$ 10 % high\n(cm$^{-1}$, log scale)",
    )
    ax.set_title("An error in $Dq$ against one in $B$", fontsize=theme.TEXT["label"], loc="left")
    ax.text(480, 345, "below the line:\n$B$ costs more", fontsize=note, ha="center", va="center")
    for k, forbidden in enumerate((False, True)):
        rows = sorted(
            (r for r in tables["costs.csv"] if r["spin_forbidden_band"] == forbidden), key=lambda r: (hidden(r),
                r["C_30_off"])
        )
        for j, r in enumerate(rows):
            own = r["example_C"]
            bx.plot(
                k + 0.75 * (j / max(len(rows) - 1, 1) - 0.5),
                r["C_30_off"],
                "o",
                ms=5 if own else 3.2,
                mew=0.8,
                mec=ink,
                mfc=ink if own else paper,
                clip_on=False,
            )
            if hidden(r):
                bx.annotate(f"low-spin d$^{r['d']}$\n{r['task_id'][5:7]}-{r['task_id'][-2:]}",
                            (k + 0.75 * (j / max(len(rows) - 1, 1) - 0.5), r["C_30_off"]), (0, 6),
                            textcoords="offset points", ha="center", va="bottom", fontsize=note)
    bx.axvline(0.5, color=grid, lw=thin)
    bx.set_title("A wrong $C$", fontsize=theme.TEXT["label"], loc="left")
    bx.set(xlim=(-0.5, 1.5), ylim=(-40, None), ylabel="Extra misfit with $C$ 30 % off (cm$^{-1}$)")
    bx.set_xticks([0, 1], ["only spin-allowed bands", "with a spin-forbidden band"])
    bx.tick_params(axis="x", which="both", length=0)
    dots = [ax.plot([], [], "o", ms=5 if own else 3.2, mew=0.8, mec=ink, mfc=ink if own else paper)[0]
            for own in (True, False)]
    dots += ax.plot([], [], "v", ms=3.6, mew=0.8, mec=ink, mfc=paper)
    fig.legend(dots, ["example", "octahedral spectrum", "tetrahedral spectrum"], loc="outside lower center", ncols=3,
    frameon=False, fontsize=note)
    card = theme.Card(
        "Which wrong parameter do the bands of a spectrum show?",
        "one point per spectrum, the misfit of one error against that of the other, and the misfit of a wrong C",
        (
            ("one curve per spectrum", "the curves cover each other"),
            ("mean misfit per parameter", "hides the single spectrum"),
        ),
    )
    return theme.finish(fig, folder, "other_cases_b", card)
