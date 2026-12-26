"""What the server was not told: which bands are spin-allowed.

The prompt of these tasks says of each band only strong (spin-allowed) or weak (spin-forbidden). The fit of the server
takes this only as level names. Data: calls and results of `ts_fit_spectrum` in the runs with the server; verdicts.
Simulation: the same fit on the same bands with three requests, on the better of the two spin sides:
    bands               spin-forbidden levels allowed, C held at its default
    bands, C free       the same with C fitted
    strong and weak     every band may take any level of the spin the prompt states; C fitted
`n_contradict` counts bands on a level whose spin contradicts the prompt. A run told the server when one fit call gave
every band level names of the right spin.

What the runs sent was their own choice: association, not cause. The simulation shows what the information does.

Falsifier: the fit finds the reference as often without the information as with it.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.fits import FIT_TOOL, fit_calls
from tsbench_explore.levels import levels, require_octahedral
from tsbench_explore.reading import spin_words, within
from tsbench_explore.record import Result

__all__ = ["by_model", "run", "told"]

CASE = "S2-C-K3_fullspectrum-03"  # [Ni(H2O)6]2+, octahedral
SENT = ("bands", "bands, C free", "strong and weak")
SIDES = {4: ("5", "3"), 5: ("6", "2"), 6: ("5", "1"), 7: ("4", "2")}  # multiplicity, high and low spin


def _spin(d: int, side: str) -> str:
    return SIDES[d][side == "low"] if d in SIDES else {2: "3", 3: "4", 8: "3"}[d]


def told(task: dict, call: dict, side: str) -> bool:
    """Every band of the prompt carries level names of the spin the prompt states."""
    words, names = spin_words(task), call.get("band_labels") or []
    peaks = call.get("observed_peaks_cm1") or []
    if len(names) != len(peaks) or not set(words) <= {float(p) for p in peaks}:
        return False
    ground = _spin(task["d_count"], side)
    for p, name in zip(peaks, names, strict=True):
        spins = {str(n)[0] for n in (name if isinstance(name, list) else [name]) if n and str(n)[0].isdigit()}
        if not spins or (float(p) in words and (spins == {ground}) != words[float(p)]):
            return False
    return True


def by_model(runs: list[dict], models: list[str]) -> list[dict]:
    """Runs with the server counted per model and whether they told the fit which bands are strong.

    Args:
        runs (list[dict]): rows of `runs.csv` with `model`, `told` and `outcome`.
        models (list[str]): model ids in the order of the figure; an empty cell gets zeros.

    Returns:
        list[dict]: one row per model and `told` (models outer, True first) with `n_runs`, `n_right`, `n_judgment`.
    """
    return [{"model": m, "told": k, "n_runs": len(s), "n_right": sum(x["outcome"] == "right" for x in s),
             "n_judgment": sum(x["outcome"] == "judgment" for x in s)}
            for m in models for k in (True, False) for s in [[x for x in runs if (x["model"], x["told"]) == (m, k)]]]


def run(study: Study2) -> Result:
    from tsbench_explore import theme
    from tsbench_explore.simulate import fit_spectrum

    tasks, refs = study.tasks(), study.references()
    require_octahedral(tasks, CASE)
    use = {i: t for i, t in sorted(tasks.items())
           if t["answer_schema"] == "fit_v3" and not t["class"].startswith("K5") and refs[i].get("global")
           and spin_words(t) and "C" in t["required"]}
    fits, read = [], []
    for i, t in use.items():
        d, words, bands = t["d_count"], spin_words(t), t["bands_cm1"]
        sides = ["high"] if d not in SIDES or t["spin_state"] == "high" else ["high", "low"]
        for sent in SENT:
            best = None
            for side in sides:
                names = None
                if sent == SENT[2]:
                    g, found = levels(d, 1500.0, 800.0, 3500.0)
                    terms = sorted({n.split("#")[0] for _e, n in found} | {g})
                    s = int(_spin(d, side))
                    names = [[n for n in terms if (int(n[0]) == s if words[x] else abs(int(n[0]) - s) == 2)]
                             for x in bands]
                try:
                    f = fit_spectrum(d, bands, band_labels=names, include_spin_forbidden=True,
                                     fit_c=None if sent == SENT[0] else True, spin_state=side,
                                     geometry=t["geometry"])
                except ValueError:
                    continue
                if best is None or f.rmse_cm1 < best.rmse_cm1:
                    best = f
            if best is None:
                fits.append({"task_id": i, "sent": sent, "Dq": None, "B": None, "C": None, "misfit_cm1": None,
                             "right": False, "n_contradict": None})
                continue
            got = [str(a[2]) for a in best.assignment]
            wrong = [(n[0] == str(best.ground_term)[0]) != words[x] for x, n in zip(bands, got, strict=True)]
            v = {p: float(getattr(best, p)) for p in ("Dq", "B", "C")}
            fits.append({"task_id": i, "sent": sent, **v, "misfit_cm1": float(best.rmse_cm1), "right": within(t, v),
                         "n_contradict": sum(wrong)})
            if i == CASE:
                at = dict((n, e) for e, n in levels(d, *v.values())[1])
                read += [{"sent": sent, "band_cm1": x, "strong": words[x], "term": n, "e_cm1": at[n], "contradicts": w}
                         for x, n, w in zip(bands, got, wrong, strict=True)]
    runs = []
    for r in study.rows:
        if r["condition"] != "C" or r["task_id"] not in use:
            continue
        tr, yes = study.transcript(r), False
        calls = [u["input"] for u in tr.tool_uses if u["name"] == FIT_TOOL]
        for call, f in zip(calls, fit_calls(tr), strict=True):
            side = call.get("spin_state") or (f.result or {}).get("spin_state") or "high"
            yes |= bool(f.result) and told(use[r["task_id"]], call, side)
        runs.append({"run_id": r["run_id"], "model": r["model"], "task_id": r["task_id"], "told": yes,
                     "outcome": outcome(r)})
    counts = [{"told": k, "n_runs": len(s), "n_right": sum(x["outcome"] == "right" for x in s),
               "n_judgment": sum(x["outcome"] == "judgment" for x in s)}
              for k in (True, False) for s in [[x for x in runs if x["told"] == k]]]
    summary = [{"sent": k, "n_spectra": len(s), "n_right": sum(x["right"] for x in s),
                "n_contradict": sum(bool(x["n_contradict"]) for x in s)}
               for k in SENT for s in [[x for x in fits if x["sent"] == k]]]
    tables = {"fits.csv": fits, "summary.csv": summary, "read.csv": read, "runs.csv": runs, "counts.csv": counts,
              "by_model.csv": by_model(runs, list(theme.MODELS))}
    return Result(
        name="strong_and_weak", question="Why do runs with the same server and the same bands end differently?",
        tables={k: (list(x[0]), x) for k, x in tables.items()}, figure=figure,
        draws=["fits.csv", "summary.csv", "read.csv", "by_model.csv"],
        notes=["What a run sent was its own choice: association, not cause."],
        simulation={"function": "tanabesugano.mcp._compute.fit_spectrum",
                    "input": "bands of the tasks that state only strong or weak, three requests each",
                    "output": "fits.csv, summary.csv, read.csv"},
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    """The example and the count over all spectra, and a second figure with what the runs did (`_spin_told`)."""
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    fig, (ax, bx) = theme.figure("double", 88, 1, 2, width_ratios=[1.55, 1])
    _three_fits(ax, [r for r in tables["fits.csv"] if r["task_id"] == CASE], tables["read.csv"])
    _all_spectra(bx, tables["fits.csv"], tables["summary.csv"])
    fig.legend([Patch(facecolor=theme.OUTCOMES[k]["color"], edgecolor=theme.COLOR["muted"])
                for k in ("right", "wrong", "calculation")],
               ["correct", "incorrect, a level has the wrong spin", "incorrect, but the spins agree"],
               loc="outside lower center", ncols=3, frameon=False, fontsize=theme.TEXT["note"])
    card = theme.Card(
        "Why do runs with the same server and the same bands end differently?",
        "three fits of one spectrum, and the same fits on all such spectra",
        (
            ("flow from message to answer", "hides the levels"),
            ("bars per kind of label", "show no cause"),
        ),
    )
    return theme.finish(fig, folder, "strong_and_weak", card) + _spin_told(folder, tables["by_model.csv"])


def _three_fits(ax, fits: list[dict], read: list[dict]) -> None:
    """Panel 1: the bands of `CASE` as lines, and for each request the levels its fit assigns to them.

    A level whose spin contradicts the prompt is drawn in the color of a wrong answer.

    Args:
        ax: the axes of the panel.
        fits (list[dict]): the rows of `fits.csv` of the example, one per request.
        read (list[dict]): rows of `read.csv`, the level each band is read as.
    """
    from tsbench_explore import theme
    from tsbench_explore.levels import symbol

    label, ink = theme.TEXT["label"], theme.COLOR["ink"]
    bad = theme.text_color(theme.OUTCOMES["wrong"])
    case = {f["sent"]: f for f in fits}
    heads = ("bands\nonly", "bands,\n$C$ fitted", "bands, $C$ fitted,\nspin given")
    for x, sent, head in zip((0.4, 1.85, 3.3), SENT, heads, strict=True):
        for r in (r for r in read if r["sent"] == sent):
            color = bad if r["contradicts"] else ink
            ax.plot([x, x + 0.45], [r["e_cm1"]] * 2, color=color, lw=2 * theme.LINE["strong"], solid_capstyle="butt",
                    zorder=3)
            ax.text(x + 0.5, r["e_cm1"], symbol(r["term"], gerade=True), va="center", fontsize=label, color=color,
                    zorder=4, bbox={"facecolor": theme.COLOR["paper"], "edgecolor": "none", "pad": 0.5})
        f = case[sent]
        ax.text(x + 0.35, 27800, head, ha="center", fontsize=label)
        ax.text(x + 0.35, 6300, f"$Dq$ {f['Dq']:.0f}, $B$ {f['B']:.0f}, \n$C$ {f['C']:.0f}\n"
                f"misfit {f['misfit_cm1']:.1f} cm$^{{-1}}$", ha="center", va="top", fontsize=label, linespacing=1.5)
        ax.text(x + 0.35, 300, "correct" if f["right"] else "incorrect", ha="center", va="top", fontsize=label,
                fontweight="bold", color=ink if f["right"] else bad)
    for r in (r for r in read if r["sent"] == SENT[0]):
        ax.plot([0, 4.45], [r["band_cm1"]] * 2, color=theme.COLOR["rule"], zorder=1,
                lw=theme.LINE["strong" if r["strong"] else "thin"], ls="-" if r["strong"] else (0, (3, 2)))
        ax.text(-0.06, r["band_cm1"], f"{r['band_cm1']:.0f} {'spin-allowed' if r['strong'] else 'spin-forbidden'}",
                ha="right", va="center", fontsize=label)
    ax.set(xlim=(-1.45, 4.6), ylim=(-600, 31500))
    ax.axis("off")
    ax.set_title("1  [Ni(H$_2$O)$_6$]$^{2+}$, d$^8$, ground term $^3$A$_{2\\mathrm{g}}$", fontsize=theme.TEXT["panel"],
                 loc="left")


def _all_spectra(bx, fits: list[dict], summary: list[dict]) -> None:
    """Panel 2: one square per spectrum and request, the correct fits first.

    Args:
        bx: the axes of the panel.
        fits (list[dict]): rows of `fits.csv`.
        summary (list[dict]): rows of `summary.csv`, one per request.
    """
    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    y = 0.0
    text = dict(zip(SENT, ("bands", "bands, $C$ fitted", "bands, $C$ fitted, spin given"), strict=True))
    for r in summary:
        bx.text(0, y - 0.25, f"{text[r['sent']]}:  {r['n_right']} of {r['n_spectra']} correct",
                fontsize=theme.TEXT["label"], va="bottom")
        s = sorted((f for f in fits if f["sent"] == r["sent"]), key=lambda f: (not f["right"], not f["n_contradict"]))
        for k, f in enumerate(s):
            wrong = "wrong" if f["n_contradict"] else "calculation" if f["Dq"] else "none"
            bx.add_patch(square(k, y, "right" if f["right"] else wrong))
        y += 2.4
    bx.set(xlim=(-0.2, 13.4), ylim=(y - 1.3, -1.3), aspect="equal")
    bx.axis("off")
    bx.set_title(f"2  The same fits on {summary[0]['n_spectra']} spectra", fontsize=theme.TEXT["panel"], loc="left")


def _spin_told(folder: pathlib.Path, per_model: list[dict]) -> list[str]:
    """The second figure: per model the runs that sent the spin information, beside those that did not."""
    from tsbench_explore import theme

    fig, ax = theme.figure("double", 62)
    _told_per_model(ax, per_model)
    card = theme.Card(
        "Did the runs tell the server the spin of the bands?",
        "correct runs per model, with and without the spin information",
        (
            ("one bar for all models", "hides that two models do not follow the pattern"),
            ("table", "shows no shares at a glance"),
        ),
    )
    return theme.finish(fig, folder, "spin_told", card)


def _told_per_model(cx, per_model: list[dict]) -> None:
    """One row per model, a bar for the runs that sent the spin information and one for the rest.

    The blue part of a bar is the share of correct runs, labelled k of n; a cell without runs gets a dash.

    Args:
        cx: the axes of the figure.
        per_model (list[dict]): rows of `by_model.csv`.
    """
    from tsbench_explore import theme

    note = theme.TEXT["note"]
    cells = {(r["model"], r["told"]): r for r in per_model}
    wide, gap = 4.0, 3.2
    for j, (k, head) in enumerate(((True, "spin information sent"), (False, "not sent"))):
        x = j * (wide + gap)
        cx.text(x, -0.6, head, va="bottom", fontsize=note)
        for i, m in enumerate(theme.MODELS):
            r = cells[m, k]
            if not r["n_runs"]:
                cx.text(x + wide / 2, i, "–", ha="center", va="center", fontsize=note)
                continue
            share = r["n_right"] / r["n_runs"]
            cx.barh(i, wide * share, 0.66, left=x, **theme.area(theme.OUTCOMES["right"]) | {"label": "_"})
            cx.barh(i, wide * (1 - share), 0.66, left=x + wide * share, color=theme.COLOR["region"],
                    edgecolor=theme.COLOR["muted"], lw=theme.LINE["thin"])
            cx.text(x + wide + 0.15, i, f"{r['n_right']} of {r['n_runs']}", va="center", fontsize=note)
    cx.set_yticks(range(len(theme.MODELS)), [t["label"] for t in theme.MODELS.values()])
    cx.set_xticks([])
    cx.tick_params(axis="both", which="both", length=0)
    cx.spines[:].set_visible(False)
    cx.grid(False)
    cx.set(xlim=(-0.1, 2 * (wide + gap) - 0.4), ylim=(len(theme.MODELS) - 0.5, -1.2))
