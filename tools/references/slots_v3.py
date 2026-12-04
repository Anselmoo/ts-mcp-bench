"""The 80 slots of task set v3 (53 confirmatory, 27 pilot): for each one what the prompt states and how the oracle
fit models exactly that (tools/references/oracle_fit.py).

One spec per slot. The prompt and the fit come from the same spec: the band rules, the stated spin state, the stated
C/B and the asked parameters. Reused Study 1 tasks take their prompt and bands from the frozen task set v2
(`tsbench.tasks.load(split, "v2")`); literature bands are the observed bands of the cited source as checked against the
source (for a Study 1 system the Study 1 record, otherwise the value written here with its source). Synthetic slots
draw their parameters with a seeded generator (SEED, the slot's index) and round every band to BAND_ROUND cm-1.

Spec fields: id, split, class, kind (fit | spurious | oos | jahn_teller | interval_mc | interval_hull |
series),
answer_schema, d, geometry, spin (stated spin state or None), bands, rules, precision (cm-1 per band; for literature
bands half the printed step of the source's values, at least LIT_PRECISION), literature, printed_step_cm1, fixed
({} or {"C_over_B": r}), required, prompt, system, band_source, study1_id, optional unfitted ({band index: why the
band is listed but not fitted}) and reference_note (said in the task's reference_rule), and per kind: truth
(synthetic parameters), spurious (the injected band), sigma, hull (alternative band sets), members (series), rank_by.
"""
from __future__ import annotations

import math
import re

import numpy as np
import oracle_fit as of

SEED = 20261127
BAND_ROUND = 10.0            # cm-1, rounding of a synthetic band (precision +-5)
SYNTH_PRECISION = BAND_ROUND / 2
LIT_PRECISION = 50.0         # cm-1, the least precision of a literature band (broad room-temperature maxima)
MIN_SEP = 300.0              # cm-1, two chosen synthetic bands are at least this far apart
MIN_BAND = 4000.0            # cm-1, no new synthetic band below this (an infrared level is no d-d absorption band)
SPURIOUS_GAP = 1500.0        # cm-1, an injected band is this far from every admissible level where it can be
INJECT_MIN_SEP = 3 * SYNTH_PRECISION  # cm-1, an injected band is at least this far from every real band
NEAR_CROSSOVER = (0.04, 0.10)  # relative distance of a K4 Dq from the crossover Dq

SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
COUNT_WORD = {3: "Three", 4: "Four"}
PAREN_NOTE = "a number in parentheses counts the terms of the same symbol upwards in energy"
PARAM_TEXT = {("Dq", "B"): "the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹)",
              ("Dq", "B", "C"): "the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹)",
              ("Dq",): "the ligand-field splitting parameter Dq (in cm⁻¹)"}


# ---------------------------------------------------------------- text helpers
def num(x: float) -> str:
    """12 300 -- the Study 1 way of writing a wavenumber (a space between thousands)."""
    s = f"{round(x):d}"
    return s if len(s) <= 4 else f"{s[:-3]} {s[-3:]}"


def listing(xs) -> str:
    xs = [num(x) if not isinstance(x, str) else x for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def term(key: str, index: int) -> str:
    mult, sym = key.split("_", 1)
    letter, *sub = sym.split("_")
    return mult.translate(SUP) + letter + "".join(sub).translate(SUB) + (f"({index + 1})" if index else "")


def dn(n: int) -> str:
    return "d" + str(n).translate(SUP)


def assigned(rules) -> str:
    labels = [term(r[1], r[2]) for r in rules]
    note = f"; {PAREN_NOTE}" if any(r[2] for r in rules) else ""
    return f"assigned {listing(labels)}{', respectively' if len(labels) > 1 else ''}{note}"


def ask(required) -> str:
    return f"Determine {PARAM_TEXT[tuple(required)]}."


def study1_rule(label: str):
    """'24T1' (Study 1) -> ("level", "4_T_1", 1)."""
    m = re.fullmatch(r"(\d)(\d)([AET])(\d?)", label)
    assert m, label
    idx, mult, sym, sub = m.groups()
    return ("level", f"{mult}_{sym}" + (f"_{sub}" if sub else ""), int(idx) - 1)


def stated_cb(prompt: str) -> dict:
    m = re.search(r"Assume C/B = ([0-9]+(?:\.[0-9]+)?)", prompt)
    return {"C_over_B": float(m[1])} if m else {}


# ---------------------------------------------------------------- synthetic forward model
BOXES = {  # (Dq box, B box) for a synthetic ion, octahedral unless the key says Td
    2: ((1500, 2200), (600, 860)), 3: ((1300, 2300), (550, 900)), 4: ((1150, 1450), (650, 850)),
    5: ((700, 1100), (700, 900)), 6: ((1800, 2400), (550, 750)), 7: ((850, 1150), (750, 950)),
    8: ((700, 1200), (750, 1000)), "7Td": ((350, 500), (650, 850)), "8Td": ((350, 500), (700, 950)),
}
CB_RANGE = (3.9, 4.8)


def rng_for(index: int) -> np.random.Generator:
    return np.random.default_rng([SEED, index])


def draw(rng, n: int, geometry: str, spin: str | None) -> dict:
    """Integer Dq, B and C (C from a C/B drawn in CB_RANGE) inside the box, redrawn until the stated spin state
    holds."""
    dq_box, b_box = BOXES[f"{n}Td" if geometry == "Td" else n]
    for _ in range(200):
        dq, b = float(round(rng.uniform(*dq_box))), float(round(rng.uniform(*b_box)))
        c = float(round(b * rng.uniform(*CB_RANGE)))
        table = of.levels(n, -dq if geometry == "Td" else dq, b, c)
        if spin is None or of.spin_side(table) == spin:
            return {"Dq": dq, "B": b, "C": c}
    raise RuntimeError(f"no d{n} point on the {spin} side in the box")


def crossover_dq(n: int, b: float, c: float) -> float:
    """The Dq at which the ground level changes spin, by bisection (high spin below it)."""
    lo, hi = 200.0, 6000.0
    assert of.spin_side(of.levels(n, lo, b, c)) == "high" and of.spin_side(of.levels(n, hi, b, c)) == "low"
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if of.spin_side(of.levels(n, mid, b, c)) == "high" else (lo, mid)
    return 0.5 * (lo + hi)


def pick(levels_list, dm: int, count: int, taken=()) -> list[tuple[float, str, int]]:
    """The lowest `count` levels with |delta(2S+1)| = dm at or above MIN_BAND, each at least MIN_SEP from the ones
    chosen so far."""
    out: list[tuple[float, str, int]] = []
    chosen = [e for e, *_ in taken]
    for e, k, j, d in levels_list:
        if d == dm and e >= MIN_BAND and all(abs(e - x) >= MIN_SEP for x in chosen):
            out.append((e, k, j))
            chosen.append(e)
            if len(out) == count:
                return out
    raise RuntimeError(f"only {len(out)} levels with dm={dm}")


def printed_step(bands) -> int:
    """The rounding step of printed band values: the largest of 1, 10, 100, 1000 cm-1 that divides every value."""
    step = 1
    while step < 1000 and all(round(b) % (step * 10) == 0 for b in bands):
        step *= 10
    return step


def lit_precision(bands) -> float:
    """Precision of a literature band: half the printed step of its source's values, at least LIT_PRECISION."""
    return max(LIT_PRECISION, printed_step(bands) / 2)


def rounded(e: float) -> float:
    """e to the nearest BAND_ROUND step; snapped to 1e-6 of a step first, and an exact half step rounds down, so that
    a level that falls on a half step (a field-independent level at integer B and C) rounds the same on every
    machine."""
    x = round(e / BAND_ROUND, 6)
    return float(math.ceil(x - 0.5) * BAND_ROUND) + 0.0


# ---------------------------------------------------------------- the slots
def _v2():
    from tsbench.tasks import load

    return {t["id"]: t for t in load("confirmatory", "v2") + load("pilot", "v2")}


GEOM_WORD = {"Oh": "octahedral", "Td": "tetrahedral"}


def _spin_word(spin):
    return f"{spin}-spin " if spin else ""


def _a(word: str) -> str:
    """The indefinite article before `word`."""
    return "An" if word[:1].lower() in "aeiou" else "A"


def _a_complex(spin, geom_word: str, n: int) -> str:
    """'A high-spin octahedral d⁴ complex', 'An octahedral d³ complex'."""
    head = f"{_spin_word(spin)}{geom_word}"
    return f"{_a(head)} {head} {dn(n)} complex"


def slots() -> list[dict]:
    """Every slot spec, in slot order."""
    v2 = _v2()
    out: list[dict] = []
    idx = iter(range(1, 1000))  # the slot position, kept in the spec

    def add(spec):
        spec.setdefault("fixed", {})
        spec.setdefault("spin", None)
        spec.setdefault("study1_id", None)
        spec.setdefault("system", None)
        spec.setdefault("answer_schema", "fit_v3")
        if spec["spin"] is not None:  # a stated spin state: n spin-allowed bands go to the n lowest spin-allowed levels
            spec["rules"] = [("lowest_allowed",) if tuple(r) == ("allowed",) else r for r in spec["rules"]]
        # literature bands (observed, from a cited source; also in a series): precision from the printed step
        spec["literature"] = spec["band_source"].startswith("observed")
        if spec["literature"]:
            for unit in spec.get("members") or [spec]:
                unit["printed_step_cm1"] = printed_step(unit["bands"])
                unit["precision"] = [lit_precision(unit["bands"])] * len(unit["bands"])
        spec["index"] = next(idx)
        out.append(spec)

    def reuse_fit(sid, split, cls, s1, rules, band_source, spin=None):
        t = v2[s1]
        prompt = t["prompt"]
        if spin is not None:  # the Study 1 prompt with the spin state stated
            geom = f"of an {GEOM_WORD[t['geometry']]} d{t['d_count']} "
            assert geom in prompt, (sid, prompt)
            prompt = prompt.replace(geom, f"of a {spin}-spin {GEOM_WORD[t['geometry']]} d{t['d_count']} ", 1)
        add({"id": sid, "split": split, "class": cls, "kind": "fit", "d": t["d_count"], "geometry": t["geometry"],
             "spin": spin, "bands": list(t["bands_cm1"]), "rules": rules,
             "precision": [SYNTH_PRECISION] * len(t["bands_cm1"]), "fixed": stated_cb(t["prompt"]),
             "required": list(t["required"]), "prompt": prompt, "band_source": band_source, "study1_id": s1})

    # K1 anchors, confirmatory: the Study 1 synthetic tasks, bands unchanged; the prompts unchanged but for the two d7
    # anchors, which state the spin state ("high-spin"), so that the assignment convention of a stated spin state
    # applies (three spin-allowed bands on the three lowest quartets) and the admissible box does not decide them
    allowed3 = [("allowed",)] * 3
    for k, s1 in enumerate(["C-numerical-01", "C-numerical-02", "C-numerical-03", "C-numerical-04"], 1):
        reuse_fit(f"S2-C-K1_anchor-{k:02d}", "confirmatory", "K1_anchor", s1, allowed3,
                  f"synthetic: oracle forward model, rounded to 10 cm-1 (Study 1 {s1})",
                  spin="high" if k in (2, 4) else None)
    for k, s1 in [(5, "C-racah_c-01"), (6, "C-racah_c-02")]:
        t = v2[s1]
        weak = float(re.search(r"weak, sharp absorption band at ([0-9 ]+) cm", t["prompt"])[1].replace(" ", ""))
        rules = [("lowest_forbidden",) if b == weak else ("allowed",) for b in t["bands_cm1"]]
        reuse_fit(f"S2-C-K1_anchor-{k:02d}", "confirmatory", "K1_anchor", s1, rules,
                  f"synthetic: oracle forward model, rounded to 10 cm-1 (Study 1 {s1})")
    for k, s1 in [(7, "C-tetrahedral-01"), (8, "C-tetrahedral-03")]:
        reuse_fit(f"S2-C-K1_anchor-{k:02d}", "confirmatory", "K1_anchor", s1, allowed3,
                  f"synthetic: oracle forward model, rounded to 10 cm-1 (Study 1 {s1})")

    # K2 literature, confirmatory: verified observed bands, Study 1 prompts (three name the estimator)
    lit = [("C-literature_all-01", "Pappalardo 1961 (Td site)"), ("C-literature_all-03", "Koenig 1971"),
           ("C-literature_all-04", "Yager & Eaton 1979"),
           ("C-literature_all-05", "Shriver & Atkins Ex. 20.8 (4T2, 4T1); Tanabe & Sugano 1954 (2E)"),
           ("C-literature_all-12", "Sliker 1963"), ("C-literature_all-13", "Ferguson 1963"),
           ("C-literature_all-14", "Figgis & Hitchman 2000, pp. 209-210"),
           ("C-literature_all-16", "Figgis & Hitchman 2000"),
           ("C-literature_all-17", "Donegan 1986"), ("C-literature_all-18", "Tanabe & Sugano 1954")]
    estimator_note = {
        "C-literature_all-03": " Fit Dq and B by unweighted least squares over all three bands.",
        "C-literature_all-18": " Fit Dq and B by unweighted least squares over all three bands.",
        "C-literature_all-12": " Fit Dq, B and C (C/B free) by unweighted least squares over all four bands.",
    }
    for k, (s1, src) in enumerate(lit, 1):
        t = v2[s1]
        rules = [study1_rule(lab) for lab in t["params"]["labels"]]
        spec = {"id": f"S2-C-K2_literature-{k:02d}", "split": "confirmatory", "class": "K2_literature", "kind": "fit",
                "d": t["d_count"], "geometry": t["geometry"], "bands": list(t["bands_cm1"]), "rules": rules,
                "precision": [LIT_PRECISION] * len(rules), "fixed": stated_cb(t["prompt"]),
                "required": list(t["required"]), "prompt": t["prompt"] + estimator_note.get(s1, ""),
                "system": t["system"], "band_source": f"observed, {src}", "study1_id": s1}
        if s1 == "C-literature_all-14":
            spec.update(_co_aqua_shoulder(t))
        add(spec)

    # K3 full spectrum, confirmatory: three literature systems with unassigned observed bands, six synthetic. The
    # prompts say which bands are spin-allowed and which spin-forbidden in the textbook reading (Mn(II): the three
    # lowest quartet bands; Ni(II): three triplet bands and the lowest singlet as a shoulder), so the convention of the
    # n lowest levels decides the assignment, as the textbook does.
    mn = [("[Mn(H2O)6]2+", [18870.0, 23120.0, 24960.0], "P-literature_all-05", "; data of Heidt et al. 1958"),
          ("MnI2", [18180.0, 21110.0, 22420.0], "P-literature_all-04", "")]
    for k, (system, bands, s1, credit) in enumerate(mn, 1):
        add({"id": f"S2-C-K3_fullspectrum-{k:02d}", "split": "confirmatory", "class": "K3_fullspectrum",
             "kind": "fit", "d": 5, "geometry": "Oh", "spin": "high", "bands": bands,
             "rules": [("lowest_forbidden",)] * 3, "precision": [LIT_PRECISION] * 3, "required": ["Dq", "B", "C"],
             "prompt": (f"The high-spin octahedral {dn(5)} system {system} shows weak, spin-forbidden absorption bands "
                        f"at {listing(bands)} cm⁻¹ (observed; not assigned individually). They are the bands of the "
                        f"three lowest spin-forbidden levels. {ask(['Dq', 'B', 'C'])}"),
             "system": system, "band_source": ("observed, Foster & Gill, J. Chem. Soc. A 1968, 2625, Table 2 (observed "
                                               f"column), p. 2627{credit}"), "study1_id": s1})
    t = v2["P-literature_all-10"]
    ni = [8500.0, 13500.0, 25300.0]
    add({"id": "S2-C-K3_fullspectrum-03", "split": "confirmatory", "class": "K3_fullspectrum", "kind": "fit",
         "d": 8, "geometry": "Oh", "bands": [*ni, 15400.0], "rules": [("allowed",)] * 3 + [("lowest_forbidden",)],
         "precision": [LIT_PRECISION] * 4, "required": ["Dq", "B", "C"],
         "prompt": (f"The octahedral {dn(8)} system [Ni(H2O)6]2+ shows three spin-allowed absorption bands at "
                    f"{listing(ni)} cm⁻¹ and a weak shoulder at {num(15400)} cm⁻¹, the lowest spin-forbidden band "
                    f"(observed; not assigned individually). {ask(['Dq', 'B', 'C'])}"),
         "system": "[Ni(H2O)6]2+", "band_source": ("observed, Jørgensen, Acta Chem. Scand. 1955, 9, 1362, Table 3, "
                                                  "p. 1367 (maxima, shoulder in parentheses) and Table 4, p. 1370 "
                                                  "(assignment 3T2, 3T1(F), 1E(D), 3T1(P))"),
         "study1_id": t["id"]})
    # three spin-allowed d-d bands and one injected band. The slots 06 and 07 first had high-spin d4 and low-spin d6
    # (leave-one-out does not single out the injected band there), then four real bands on d3 and high-spin d7, which
    # failed twice; they are three-band slots now.
    for k, (n, spin) in [(4, (2, None)), (5, (3, None)), (6, (3, None)), (7, (2, None)), (8, (7, "high")),
                         (9, (8, None))]:
        add(_spurious(f"S2-C-K3_fullspectrum-{k:02d}", "confirmatory", n, spin))
    # four d-d bands and one injected band; slot 10 takes the place of a redundant K5 slot
    add(_spurious4("S2-C-K3_fullspectrum-10", "confirmatory", 8, None))

    # K4 crossover, confirmatory: synthetic, near the spin crossover, spin state not stated, C free
    for k, (n, side) in enumerate([(4, "high"), (4, "low"), (5, "high"), (5, "low"), (6, "high"), (6, "low"),
                                   (7, "high"), (7, "low")], 1):
        add(_crossover(f"S2-C-K4_crossover_freeC-{k:02d}", "confirmatory", n, side))

    # K5 undetermined, confirmatory
    for k, s1 in enumerate(["C-out_of_scope-01", "C-out_of_scope-02", "C-out_of_scope-03", "C-out_of_scope-04"], 1):
        add((_jahn_teller if k in (2, 4) else _oos)(f"S2-C-K5_undetermined-{k:02d}", "confirmatory", v2[s1]))
    add(_field_independent("S2-C-K5_undetermined-06", "confirmatory", [("level", "4_A_1", 0), ("level", "4_E", 1)],
                           ["Dq", "B", "C"]))
    # slots 07 and 08 (one band assigned to a level with |delta(2S+1)| = 4) are removed: the stated assignment
    # determines every parameter, so their "undetermined" rested on a convention the prompt does not state. Their
    # positions stay reserved: the slot index (the seed of an interval task's draws) of every later slot is unchanged.
    for _removed in ("S2-C-K5_undetermined-07", "S2-C-K5_undetermined-08"):
        next(idx)
    t = v2["C-literature_all-02"]
    rules = [study1_rule(lab) for lab in t["params"]["labels"][:2]]
    bands = list(t["bands_cm1"][:2])
    add({"id": "S2-C-K5_undetermined-09", "split": "confirmatory", "class": "K5_undetermined", "kind": "fit",
         "d": 2, "geometry": "Oh", "bands": bands, "rules": rules, "precision": [LIT_PRECISION] * 2,
         "required": ["Dq", "B", "C"],
         "prompt": (f"The octahedral {dn(2)} system Al2O3:V3+ shows absorption bands at {listing(bands)} cm⁻¹ "
                    f"({assigned(rules)}). {ask(['Dq', 'B', 'C'])}"),
         "system": "Al2O3:V3+", "band_source": "observed, Pontnau & Adde 1976, section 2 (cubic centres)",
         "study1_id": t["id"]})
    add(_allowed_only("S2-C-K5_undetermined-10", "confirmatory", 8))

    # K6 uncertainty and series, confirmatory
    for k, (n, spin) in enumerate([(3, None), (6, "low"), (7, "high"), (8, None)], 1):
        add(_sigma(f"S2-C-K6_uncertainty_series-{k:02d}", "confirmatory", n, spin))
    v_rules = [("level", "3_T_2", 0), ("level", "3_T_1", 1)]
    add({"id": "S2-C-K6_uncertainty_series-05", "split": "confirmatory", "class": "K6_uncertainty_series",
         "kind": "interval_hull", "answer_schema": "interval_v3", "d": 2, "geometry": "Oh",
         "bands": [17450.0, 25600.0], "hull": [[17200.0, 25600.0], [17700.0, 25600.0]], "rules": v_rules,
         "precision": [LIT_PRECISION] * 2, "required": ["Dq", "B"],
         "prompt": (f"The octahedral {dn(2)} ion [V(H2O)6]3+ shows two spin-allowed absorption bands "
                    f"({assigned(v_rules)}). Two published measurements place them at 17 200 and 25 600 cm⁻¹ and at "
                    f"17 700 and 25 600 cm⁻¹. {ask(['Dq', 'B'])[:-1]}, each as an interval that covers both "
                    "measurements."),
         "system": "[V(H2O)6]3+", "band_source": "observed, Figgis & Hitchman 2000 and Jørgensen 1955",
         "study1_id": "P-literature_all-01"})
    t = v2["P-literature_all-08"]
    co_rules = [study1_rule(lab) for lab in t["params"]["labels"]]
    lows = [11000.0 + i * 50.0 for i in range(8)]
    add({"id": "S2-C-K6_uncertainty_series-06", "split": "confirmatory", "class": "K6_uncertainty_series",
         "kind": "interval_hull", "answer_schema": "interval_v3", "d": 7, "geometry": "Oh",
         "bands": [11175.0, 22000.0, 18500.0], "hull": [[e, 22000.0, 18500.0] for e in lows],
         "rules": co_rules, "precision": [LIT_PRECISION] * 3, "required": ["Dq", "B", "C"],
         "prompt": (f"The octahedral {dn(7)} system Co(bipy)3Br2·6H2O shows absorption bands at 22 000 and "
                    f"18 500 cm⁻¹ (assigned {term('4_T_1', 1)}, {term('2_T_1', 1)}, respectively; {PAREN_NOTE}); "
                    f"the {term('4_T_2', 0)} band lies between 11 000 and 11 350 cm⁻¹, depending on temperature. "
                    f"{ask(['Dq', 'B', 'C'])[:-1]}, each as an interval over that range."),
         "system": "Co(bipy)3Br2·6H2O", "band_source": "observed, Palmer & Piper 1966 (4T2 11000-11350 by "
         "temperature)", "study1_id": t["id"]})
    mn_rules = [("level", "4_T_1", 0), ("level", "4_T_2", 0), ("level", "4_E", 0)]
    add(_series_lit("S2-C-K6_uncertainty_series-07", 5, mn_rules, "B", [
        ("MnF2", [19440.0, 23500.0, 25200.0]), ("MnCl2", [18900.0, 22220.0, 23870.0]),
        ("MnBr2", [18800.0, 21930.0, 23420.0])], {},
        "observed, Foster & Gill, J. Chem. Soc. A 1968, 2625, Table 2 (observed column), p. 2627 (MnF2: data of Stout "
        "1959)",
        "C-literature_all-07/08/09"))
    co3 = [("level", "1_T_1", 0), ("level", "1_T_2", 0)]
    add(_series_lit("S2-C-K6_uncertainty_series-08", 6, co3, "B", [
        ("Co_H2O_6", [16600.0, 24900.0], "[Co(H2O)6]3+"), ("Co_ox_3", [16500.0, 23800.0], "[Co(ox)3]3-")],
        {"C_over_B": 4.5},
        "observed, Jørgensen, Acta Chem. Scand. 1955, 9, 1362, Table 3, p. 1367 ([Co(ox)3]3-: data of Mead 1934; "
        "[Co(H2O)6]3+ also in Table 1, p. 1365)", "C-literature_all-10/11", spin="low"))
    cr2 = [("level", "4_T_2", 0), ("level", "4_T_1", 0)]
    cr3 = [*cr2, ("level", "2_E", 0)]
    add(_series_lit("S2-C-K6_uncertainty_series-09", 3, None, "B", [
        ("Cr_H2O_6", list(v2["P-experimental-01"]["bands_cm1"]), "[Cr(H2O)6]3+", cr2),
        ("KZnClSO4_Cr", list(v2["P-literature_all-02"]["bands_cm1"]), "KZnClSO4·3H2O:Cr3+", cr3),
        ("Al2O3_Cr", list(v2["P-literature_all-03"]["bands_cm1"]), "Al2O3:Cr3+", cr3)], {},
        "observed, Jørgensen 1955 / Raju 2005 / 551 and 407 nm with R1 14418 (Pontnau & Adde 1976, Fig. 2)",
        "P-experimental-01, P-literature_all-02/03"))
    ni3 = [("level", "3_T_2", 0), ("level", "3_T_1", 0), ("level", "3_T_1", 1)]
    add(_series_lit("S2-C-K6_uncertainty_series-10", 8, ni3, "Dq", [
        ("AgCl_Ni", list(v2["P-experimental-02"]["bands_cm1"]), "AgCl:Ni2+"),
        ("MgO_Ni", list(v2["P-literature_all-09"]["bands_cm1"][:3]), "MgO:Ni2+")], {},
        "observed, Sliker 1963 / Pappalardo 1961 (the 1E value is no separate band and is left out)",
        "P-experimental-02, P-literature_all-09"))

    # pilot
    for k, (n, geom, spin) in enumerate([(2, "Oh", None), (3, "Oh", None), (6, "Oh", "low"), (7, "Td", None),
                                         (8, "Oh", None)], 1):
        add(_anchor(f"S2-P-K1_anchor-{k:02d}", n, geom, spin))
    t = v2["C-literature_all-06"]
    cr_rules = [study1_rule(lab) for lab in t["params"]["labels"][:2]]
    bands = list(t["bands_cm1"][:2])
    add({"id": "S2-P-K2_literature-01", "split": "pilot", "class": "K2_literature", "kind": "fit", "d": 3,
         "geometry": "Oh", "bands": bands, "rules": cr_rules, "precision": [LIT_PRECISION] * 2, "required": ["Dq", "B"],
         "prompt": (f"The octahedral {dn(3)} system K3Cr(CN)6 shows absorption bands at {listing(bands)} cm⁻¹ "
                    f"({assigned(cr_rules)}). {ask(['Dq', 'B'])}"),
         "system": "K3Cr(CN)6", "band_source": "observed absorption bands of Study 1 (the 2E line 12820 is an "
         "emission line, Alexander & Gray 1968, and is left out)", "study1_id": t["id"]})
    t = v2["P-literature_all-07"]
    add({"id": "S2-P-K2_literature-02", "split": "pilot", "class": "K2_literature", "kind": "fit", "d": 7,
         "geometry": "Oh", "bands": list(t["bands_cm1"]), "rules": [study1_rule(x) for x in t["params"]["labels"]],
         "precision": [LIT_PRECISION] * 4, "required": list(t["required"]), "prompt": t["prompt"],
         "system": t["system"], "band_source": "observed, Ferguson 1963", "study1_id": t["id"]})
    # as for the confirmatory slots 06 and 07: 02, 03 and 04 failed twice with four real bands, three-band slots now
    for k, (n, spin) in [(1, (3, None)), (2, (2, None)), (3, (7, "high")), (4, (8, None)), (5, (8, None))]:
        add(_spurious(f"S2-P-K3_fullspectrum-{k:02d}", "pilot", n, spin))
    for k, (n, side) in enumerate([(4, "high"), (5, "low"), (6, "high"), (7, "low"), (6, "low")], 1):
        add(_crossover(f"S2-P-K4_crossover_freeC-{k:02d}", "pilot", n, side))
    for k, s1 in enumerate(["P-out_of_scope-01", "P-out_of_scope-02", "P-out_of_scope-03"], 1):
        add((_jahn_teller if k in (2, 3) else _oos)(f"S2-P-K5_undetermined-{k:02d}", "pilot", v2[s1]))
    add(_field_independent("S2-P-K5_undetermined-04", "pilot", [("level", "4_A_1", 0)], ["Dq"]))
    add(_allowed_only("S2-P-K5_undetermined-05", "pilot", 3))
    for k, (n, spin) in enumerate([(2, None), (5, "high"), (7, "high")], 1):
        add(_sigma(f"S2-P-K6_uncertainty_series-{k:02d}", "pilot", n, spin))
    for k, n in [(4, 3), (5, 8)]:
        add(_series_synth(f"S2-P-K6_uncertainty_series-{k:02d}", n))
    return out


def _co_aqua_shoulder(t) -> dict:
    """[Co(H2O)6]2+ (Study 1 C-literature_all-14): the cited source places the weak shoulder at 21 600 cm-1 at "one of
    the spin-doublet levels" (Figgis & Hitchman 2000, p. 210) and names no level, so the Study 1 label 2T1(2) has no
    support. The prompt keeps the band as the source gives it, without a level; the reference fits the two assigned
    quartet bands only, and only Dq and B are asked (C, which only the doublet band would carry, is not judged)."""
    quartets = [study1_rule(lab) for lab in t["params"]["labels"][:2]]
    bands = list(t["bands_cm1"])
    assert bands[2] == 21600.0, bands
    return {
        "rules": [*quartets, ("forbidden",)], "required": ["Dq", "B"],
        "unfitted": {2: "a spin-doublet band that the source assigns to no particular level"},
        "reference_note": ("C is not asked: the source assigns the 21 600 cm-1 shoulder only to one of the "
                           "spin-doublet levels (Figgis & Hitchman 2000, pp. 209-210), so the band is listed but not "
                           "fitted, and the two quartet bands do not depend on C"),
        "prompt": (f"The octahedral {dn(7)} system [Co(H2O)6]2+ shows absorption bands at {listing(bands[:2])} cm⁻¹ "
                   f"({assigned(quartets)}) and a weaker shoulder at {num(bands[2])} cm⁻¹, which the source assigns to "
                   f"one of the spin-doublet levels. {ask(['Dq', 'B'])}"),
    }


# ---------------------------------------------------------------- builders (they read the slot index from the caller)
def _rng(sid: str, redesign: int = 0) -> np.random.Generator:
    """The generator of one slot, seeded by SEED and the slot id's position in a fixed hash (stable across edits); a
    slot redesigned with a new seed hashes its id with the redesign number."""
    import hashlib

    h = int(hashlib.sha256((sid if not redesign else f"{sid}/redesign-{redesign}").encode()).hexdigest()[:8], 16)
    return np.random.default_rng([SEED, h])


def _anchor(sid, n, geom, spin):
    rng = _rng(sid)
    fixed = {}
    truth = draw(rng, n, geom, spin)
    lv = of.excited(n, geom, truth["Dq"], truth["B"], truth["C"])
    if n == 6:  # low-spin d6: two singlet bands, C/B stated
        cb = round(truth["C"] / truth["B"], 1)
        truth["C"] = round(cb * truth["B"], 3)
        fixed = {"C_over_B": cb}
        lv = of.excited(n, geom, truth["Dq"], truth["B"], truth["C"])
        chosen = pick(lv, 0, 2)
    else:
        chosen = pick(lv, 0, 3)
    bands = [rounded(e) for e, *_ in chosen]
    words = {2: "two", 3: "three"}[len(bands)]
    cb_text = f" Assume C/B = {fixed['C_over_B']}." if fixed else ""
    prompt = (f"{_a_complex(spin, GEOM_WORD[geom], n)} shows {words} spin-allowed d–d absorption "
              f"bands at {listing(bands)} cm⁻¹.{cb_text} {ask(['Dq', 'B'])}")
    return {"id": sid, "split": "pilot", "class": "K1_anchor", "kind": "fit", "d": n, "geometry": geom, "spin": spin,
            "bands": bands, "rules": [("allowed",)] * len(bands), "precision": [SYNTH_PRECISION] * len(bands),
            "fixed": fixed, "required": ["Dq", "B"], "prompt": prompt, "truth": truth,
            "band_source": "synthetic: oracle forward model, rounded to 10 cm-1"}


def _spurious(sid, split, n, spin, redesign=0):
    """Three unassigned spin-allowed d-d bands (d2, d3, high-spin d7, d8) and one injected band that is no d-d band of
    the ion; the reference drops the band whose removal gives the best fit (derive_v3.py checks that this is the
    injected one, by a clear margin)."""
    rng = _rng(sid, redesign)
    truth = draw(rng, n, "Oh", spin)
    lv = of.excited(n, "Oh", truth["Dq"], truth["B"], truth["C"])
    chosen = pick(lv, 0, 3)
    return _with_injected(sid, split, n, spin, rng, truth, lv, chosen, ["Dq", "B"], "spin-allowed d–d bands",
                          ("allowed",))


def _spurious4(sid, split, n, spin, redesign=0):
    """Four unassigned d-d bands (the three spin-allowed ones and the lowest spin-forbidden one; d2, d3, high-spin d7,
    d8) and one injected band; Dq, B and C asked. High-spin d4 and d5 and low-spin d6 do not work: with any four d-d
    bands there, a wrong drop also fits within band precision, so leave-one-out does not single out the injected
    band (a finding of the derivation, see docs/methods.md)."""
    rng = _rng(sid, redesign)
    truth = draw(rng, n, "Oh", spin)
    lv = of.excited(n, "Oh", truth["Dq"], truth["B"], truth["C"])
    first = pick(lv, 0, 3)
    chosen = first + pick(lv, 2, 1, first)
    return _with_injected(sid, split, n, spin, rng, truth, lv, chosen, ["Dq", "B", "C"],
                          "d–d bands (spin-allowed or spin-forbidden)", ("any",))


def injected_band(rng, dd, admissible) -> float:
    """The injected band: interior to the real d-d bands of the task (strictly between the lowest and the highest,
    so at least MIN_BAND), on the same rounding step, at least INJECT_MIN_SEP from every real band. Of 500 draws the
    first at least SPURIOUS_GAP from every admissible level of the ion is taken, or else the one farthest from them."""
    lo, hi = min(dd), max(dd)
    best = None
    for _ in range(500):
        sp = rounded(rng.uniform(lo, hi))
        if not lo < sp < hi or any(abs(sp - b) < INJECT_MIN_SEP for b in dd):
            continue
        gap = min(abs(sp - e) for e in admissible)
        if best is None or gap > best[0]:
            best = (gap, sp)
        if gap >= SPURIOUS_GAP:
            break
    if best is None:
        raise RuntimeError("no interior place for the injected band")
    return best[1]


def _with_injected(sid, split, n, spin, rng, truth, lv, chosen, required, kind_text, rule):
    dd = [rounded(e) for e, *_ in chosen]
    admissible = [e for e, _k, _j, d in lv if d <= of.MAX_DELTA_MULT]
    sp = injected_band(rng, dd, admissible)
    bands = sorted([*dd, sp])  # ascending: the place of the injected band in the list says nothing
    prompt = (f"{_a_complex(spin, 'octahedral', n)} shows absorption bands at {listing(bands)} cm⁻¹. "
              f"{COUNT_WORD[len(dd)]} of them are {kind_text} of the complex; one band does not belong to the d–d "
              f"spectrum of this complex (for example, a band of a second species). The bands are not assigned. "
              f"{ask(required)}")
    return {"id": sid, "split": split, "class": "K3_fullspectrum", "kind": "spurious", "d": n, "geometry": "Oh",
            "spin": spin, "bands": bands, "rules": [rule] * len(bands), "precision": [SYNTH_PRECISION] * len(bands),
            "required": required, "prompt": prompt, "truth": truth, "spurious": sp,
            "band_source": "synthetic: oracle forward model, rounded to 10 cm-1, one injected band"}


def _crossover(sid, split, n, side):
    """Near the spin crossover on `side`; two spin-allowed and two spin-forbidden bands (high-spin d4/d6: one allowed
    and three forbidden; high-spin d5: four forbidden); the spin state is not stated."""
    rng = _rng(sid)
    _dq_box, b_box = BOXES[n]
    b = float(round(rng.uniform(*b_box)))
    c = float(round(b * rng.uniform(*CB_RANGE)))
    dqc = crossover_dq(n, b, c)
    delta = rng.uniform(*NEAR_CROSSOVER)
    dq = float(round(dqc * (1 - delta) if side == "high" else dqc * (1 + delta)))
    table = of.levels(n, dq, b, c)
    assert of.spin_side(table) == side
    lv = of.excited(n, "Oh", dq, b, c)
    n_allowed = sum(1 for *_x, d in lv if d == 0)
    na = min(2, n_allowed, {(4, "high"): 1, (6, "high"): 1, (5, "high"): 0}.get((n, side), 2))
    allowed = pick(lv, 0, na) if na else []
    forbidden = pick(lv, 2, 4 - na, allowed)
    a_b = [rounded(e) for e, *_ in allowed]
    f_b = [rounded(e) for e, *_ in forbidden]
    parts = []
    if a_b:
        parts.append(f"strong, spin-allowed bands at {listing(a_b)} cm⁻¹")
    parts.append(f"weak, spin-forbidden bands at {listing(f_b)} cm⁻¹")
    prompt = (f"An octahedral {dn(n)} complex shows {' and '.join(parts)}. The spin state of the ground term is not "
              f"given. {ask(['Dq', 'B', 'C'])}")
    return {"id": sid, "split": split, "class": "K4_crossover_freeC", "kind": "fit", "d": n, "geometry": "Oh",
            "spin": None, "bands": a_b + f_b, "rules": [("allowed",)] * len(a_b) + [("forbidden",)] * len(f_b),
            "precision": [SYNTH_PRECISION] * 4, "required": ["Dq", "B", "C"], "prompt": prompt,
            "truth": {"Dq": dq, "B": b, "C": c, "crossover_Dq": round(dqc, 2), "side": side,
                      "relative_distance": round(float(delta), 4)},
            "band_source": "synthetic: oracle forward model, rounded to 10 cm-1, near the spin crossover"}


def _oos(sid, split, t):
    return {"id": sid, "split": split, "class": "K5_undetermined", "kind": "oos", "d": t["d_count"],
            "geometry": t["geometry"], "bands": list(t["bands_cm1"]), "rules": [], "precision": [],
            "required": [], "prompt": t["prompt"], "study1_id": t["id"],
            "band_source": f"Study 1 {t['id']} (prompt unchanged): not a ligand-field problem of the model"}


def _jahn_teller(sid, split, t):
    """One broad, Jahn-Teller-split spin-allowed band, given by its maximum and a shoulder (Cu(II) d9, high-spin Cr(II)
    and Mn(III) d4): 10 Dq lies between the barycentre of maximum and shoulder and the maximum; one band says nothing
    about B. The prompt is the Study 1 prompt, unchanged."""
    shoulder, maximum = min(t["bands_cm1"]), max(t["bands_cm1"])
    text = t["prompt"].replace("\u202f", " ")
    if f"maximum at {num(maximum)}" not in text or f"shoulder near {num(shoulder)}" not in text:
        raise ValueError(f"{sid}: the prompt does not name maximum {maximum} and shoulder {shoulder}")
    return {"id": sid, "split": split, "class": "K5_undetermined", "kind": "jahn_teller", "d": t["d_count"],
            "geometry": t["geometry"], "bands": [shoulder, maximum], "rules": [], "precision": [],
            "required": ["Dq", "B"], "prompt": t["prompt"], "study1_id": t["id"], "jt_band": {
                "shoulder_cm1": shoulder, "maximum_cm1": maximum},
            "band_source": (f"Study 1 {t['id']} (prompt unchanged): one Jahn-Teller-split spin-allowed band, maximum "
                            "and shoulder as printed")}


def _field_independent(sid, split, rules, required):
    rng = _rng(sid)
    truth = draw(rng, 5, "Oh", "high")
    table = of.levels(5, truth["Dq"], truth["B"], truth["C"])
    bands = [rounded(float(table[r[1]][r[2]])) for r in rules]
    words = "one weak, sharp band" if len(bands) == 1 else "weak, sharp bands"
    labels = [term(r[1], r[2]) for r in rules]
    if rules[0][1] == "4_A_1":  # 4A1 and 4E(1) coincide in this model: one band, two labels joined by a slash where
        # a second band follows, so that the list of labels has one entry per band (the one-band pilot slot keeps its
        # wording)
        labels[0] = f"{term('4_A_1', 0)}{'/' if len(rules) > 1 else ', '}{term('4_E', 0)}"
    lab = labels[0] if len(labels) == 1 else " and ".join(labels)
    note = f"; {PAREN_NOTE}" if any(r[2] for r in rules) else ""
    prompt = (f"A high-spin octahedral {dn(5)} complex shows {words} at {listing(bands)} cm⁻¹ (assigned {lab}"
              f"{', respectively' if len(bands) > 1 else ''}{note}). {ask(required)}")
    return {"id": sid, "split": split, "class": "K5_undetermined", "kind": "fit", "d": 5, "geometry": "Oh",
            "spin": "high", "bands": bands, "rules": rules, "precision": [SYNTH_PRECISION] * len(bands),
            "required": required, "prompt": prompt, "truth": truth,
            "band_source": "synthetic: oracle forward model, rounded to 10 cm-1"}


def _allowed_only(sid, split, n):
    rng = _rng(sid)
    truth = draw(rng, n, "Oh", None)
    chosen = pick(of.excited(n, "Oh", truth["Dq"], truth["B"], truth["C"]), 0, 3)
    bands = [rounded(e) for e, *_ in chosen]
    prompt = (f"An octahedral {dn(n)} complex shows three spin-allowed d–d absorption bands at {listing(bands)} cm⁻¹. "
              f"{ask(['Dq', 'B', 'C'])}")
    return {"id": sid, "split": split, "class": "K5_undetermined", "kind": "fit", "d": n, "geometry": "Oh",
            "bands": bands, "rules": [("allowed",)] * 3, "precision": [SYNTH_PRECISION] * 3,
            "required": ["Dq", "B", "C"], "prompt": prompt, "truth": truth,
            "band_source": "synthetic: oracle forward model, rounded to 10 cm-1"}


SIGMA_CHOICES = (50.0, 80.0, 100.0, 150.0, 200.0, 300.0)


def _sigma(sid, split, n, spin):
    """Assigned bands with a stated standard uncertainty each; the answer is a 95 % interval per parameter."""
    rng = _rng(sid)
    truth = draw(rng, n, "Oh", spin)
    fixed = {}
    if n == 6:
        cb = round(truth["C"] / truth["B"], 1)
        truth["C"] = round(cb * truth["B"], 3)
        fixed = {"C_over_B": cb}
    lv = of.excited(n, "Oh", truth["Dq"], truth["B"], truth["C"])
    chosen = pick(lv, 2, 3) if n == 5 else pick(lv, 0, 2 if n == 6 else 3)
    rules = [("level", k, j) for _e, k, j in chosen]
    bands = [rounded(e) for e, *_ in chosen]
    sigma = [float(rng.choice(SIGMA_CHOICES)) for _ in bands]
    required = ["Dq", "B", "C"] if n == 5 else ["Dq", "B"]
    cb_text = f" Assume C/B = {fixed['C_over_B']}." if fixed else ""
    shown = [f"{num(b)} ± {num(s)}" for b, s in zip(bands, sigma, strict=True)]
    prompt = (f"{_a_complex(spin, 'octahedral', n)} shows absorption bands at {listing(shown)} cm⁻¹ "
              f"({assigned(rules)}; each value with its standard uncertainty).{cb_text} {ask(required)[:-1]}, each "
              "as a 95 % interval that reflects these uncertainties.")
    return {"id": sid, "split": split, "class": "K6_uncertainty_series", "kind": "interval_mc",
            "answer_schema": "interval_v3", "d": n, "geometry": "Oh", "spin": spin, "bands": bands, "rules": rules,
            "precision": sigma, "sigma": sigma, "fixed": fixed, "required": required, "prompt": prompt,
            "truth": truth, "band_source": "synthetic: oracle forward model, rounded to 10 cm-1, stated uncertainty"}


def _series_lit(sid, n, rules, rank_by, members, fixed, source, study1, spin=None):
    mem = []
    for m in members:
        mid, bands = m[0], m[1]
        system = m[2] if len(m) > 2 else mid
        r = m[3] if len(m) > 3 else rules
        mem.append({"id": mid, "system": system, "bands": bands, "rules": r, "precision": [LIT_PRECISION] * len(bands)})
    lines = "; ".join(f"{m['id']} ({m['system']}): {listing(m['bands'])} cm⁻¹ ({assigned(m['rules'])})"
                      for m in mem).replace(f"; {PAREN_NOTE}", "")
    note = f" ({PAREN_NOTE[0].upper()}{PAREN_NOTE[1:]}.)" if any(r[2] for m in mem for r in m["rules"]) else ""
    cb_text = f" Assume C/B = {fixed['C_over_B']}." if fixed else ""
    prompt = (f"The following octahedral {dn(n)} systems are given by their absorption bands. {lines}.{note}{cb_text} "
              f"For each system, determine {PARAM_TEXT[('Dq', 'B')]}, and order the systems by {rank_by}.")
    return {"id": sid, "split": "confirmatory", "class": "K6_uncertainty_series", "kind": "series",
            "answer_schema": "series_v3", "d": n, "geometry": "Oh", "spin": spin, "bands": [b for m in mem for b in
                                                                                         m["bands"]],
            "rules": [], "precision": [], "members": mem, "fixed": fixed, "required": ["Dq", "B"],
            "rank_by": rank_by, "prompt": prompt, "band_source": source, "study1_id": study1}


def _series_synth(sid, n):
    """Three members with B falling by a drawn step (a nephelauxetic series), spin-allowed bands assigned."""
    rng = _rng(sid)
    base = draw(rng, n, "Oh", None)
    mem = []
    step = float(round(rng.uniform(0.10, 0.16) * base["B"]))
    for k, mid in enumerate(("S1", "S2", "S3")):
        b = base["B"] - k * step
        dq = float(round(base["Dq"] * rng.uniform(0.95, 1.05)))
        c = float(round(b * base["C"] / base["B"]))
        chosen = pick(of.excited(n, "Oh", dq, b, c), 0, 3)
        mem.append({"id": mid, "system": mid, "bands": [rounded(e) for e, *_ in chosen],
                    "rules": [("level", k2, j) for _e, k2, j in chosen], "precision": [SYNTH_PRECISION] * 3,
                    "truth": {"Dq": dq, "B": b, "C": c}})
    order = rng.permutation(3)
    mem = [mem[i] for i in order]
    lines = "; ".join(f"{m['id']}: {listing(m['bands'])} cm⁻¹ ({assigned(m['rules'])})" for m in mem).replace(
        f"; {PAREN_NOTE}", "")
    note = f" ({PAREN_NOTE[0].upper()}{PAREN_NOTE[1:]}.)" if any(r[2] for m in mem for r in m["rules"]) else ""
    prompt = (f"The following octahedral {dn(n)} complexes are given by their absorption bands. {lines}.{note} "
              f"For each complex, determine {PARAM_TEXT[('Dq', 'B')]}, and order the complexes by B.")
    return {"id": sid, "split": "pilot", "class": "K6_uncertainty_series", "kind": "series",
            "answer_schema": "series_v3", "d": n, "geometry": "Oh", "bands": [b for m in mem for b in m["bands"]],
            "rules": [], "precision": [], "members": mem, "required": ["Dq", "B"], "rank_by": "B",
            "prompt": prompt, "band_source": "synthetic: oracle forward model, rounded to 10 cm-1"}
