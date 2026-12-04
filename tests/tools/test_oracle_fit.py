"""The oracle fit of the v3 reference derivation (tools/references/oracle_fit.py): it evaluates the determinant oracle
of TanabeSugano v2.1.0, finds every minimum of a band fit, and tells which parameters the bands determine.

Needs a TanabeSugano checkout at v2.1.0 ($TSBENCH_ORACLE_CHECKOUT or next to this repository); skipped without one.
Observed red against 488f3e4 (before the module existed): ModuleNotFoundError: No module named 'oracle_fit'.
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "references"))
oracle_fit = pytest.importorskip("oracle_fit")

try:
    ORACLE = oracle_fit.load_oracle()
except RuntimeError as exc:  # no checkout at the tag
    pytest.skip(f"no oracle: {exc}", allow_module_level=True)


def test_the_oracle_file_is_the_one_of_v2_1_0():
    assert ORACLE.sha256 == "dcbc86e8458bf923ece606cbb7f29d5e8efa7a23a69108334dd2acda65355167"


@pytest.mark.parametrize("n", [2, 3, 7, 8])
def test_hole_conjugation_dn_plus_dq_equals_d10_minus_n_minus_dq(n):
    """The tetrahedral convention rests on it: d^n at +Dq has the levels of d^(10-n) at -Dq."""
    a = oracle_fit.levels(n, 900.0, 800.0, 3600.0)
    b = oracle_fit.levels(10 - n, -900.0, 800.0, 3600.0)
    assert set(a) == set(b)
    for k in a:
        np.testing.assert_allclose(a[k], b[k], atol=1e-6)


def test_assigned_bands_are_recovered_exactly():
    m = oracle_fit.Model(3, "Oh", (21550.0, 28500.0, 15200.0), (("level", "4_T_2", 0), ("level", "4_T_1", 0),
                                                              ("level", "2_E", 0)), ("Dq", "B", "C"))
    minima, _ = oracle_fit.search(m)
    np.testing.assert_allclose(minima[0].x, (2155.0, 657.4, 3398.45), rtol=1e-4)
    assert minima[0].rmse_cm1 < 0.01 and len(minima) == 1


def test_two_unassigned_bands_of_d8_give_two_exact_minima():
    """Two spin-allowed d8 bands fit (3T2, 3T1) and (3T1, 3T1(2)) exactly: both minima are found, and Dq and B
    are undetermined (M-minima)."""
    dq, b = 900.0, 900.0
    t = oracle_fit.levels(8, dq, b, 4.5 * b)
    bands = (float(t["3_T_2"][0]), float(t["3_T_1"][0]))
    m = oracle_fit.Model(8, "Oh", bands, (("allowed",), ("allowed",)), ("Dq", "B"), {"C_over_B": 4.5})
    minima, _ = oracle_fit.search(m)
    exact = [x for x in minima if x.rmse_cm1 < 1.0]
    assert len(exact) >= 2
    assert any(abs(x.x[0] - dq) < 1 and abs(x.x[1] - b) < 1 for x in exact)
    idf = oracle_fit.identifiability(m, minima, np.full(2, 5.0), lambda p, v, prop: 0.05)
    assert idf.undetermined == {"Dq": "M-minima", "B": "M-minima"}


def test_spin_allowed_d3_bands_leave_c_in_a_null_direction():
    t = oracle_fit.levels(3, 1700.0, 700.0, 3100.0)
    bands = (float(t["4_T_2"][0]), float(t["4_T_1"][0]), float(t["4_T_1"][1]))
    m = oracle_fit.Model(3, "Oh", bands, (("allowed",),) * 3, ("Dq", "B", "C"))
    minima, _ = oracle_fit.search(m)
    np.testing.assert_allclose(minima[0].x[:2], (1700.0, 700.0), rtol=1e-4)
    idf = oracle_fit.identifiability(m, minima, np.full(3, 5.0), lambda p, v, prop: 0.05)
    assert idf.rank == 2 and idf.null_params == ["C"] and idf.undetermined == {"C": "J-rank"}


def test_a_doubly_spin_forbidden_level_is_never_matched():
    """High-spin d5 (sextet ground): a band labelled with a doublet (|delta(2S+1)| = 4) has no admissible level."""
    table = oracle_fit.levels(5, 800.0, 800.0, 3200.0)
    bands = np.array([float(table["2_T_2"][0])])
    assert oracle_fit.assign(table, bands, [("level", "2_T_2", 0)], "high") is None
    got = oracle_fit.assign(table, bands, [("any",)], "high")
    assert got is not None and all(oracle_fit.multiplicity(k) == 4 for k, _ in got[1])


def test_a_stated_spin_state_rules_out_the_other_side():
    table = oracle_fit.levels(6, 2200.0, 700.0, 3000.0)  # low-spin d6
    assert oracle_fit.spin_side(table) == "low"
    assert oracle_fit.assign(table, np.array([16000.0]), [("allowed",)], "high") is None
    assert oracle_fit.assign(table, np.array([16000.0]), [("allowed",)], "low") is not None


def test_the_tolerance_is_the_default_unless_the_propagation_gives_more():
    """Tolerance rule of the v3 references (derive_v3.tol_of): max(default, propagated / |value|); infinite for a
    parameter in a null direction."""
    import math

    derive_v3 = pytest.importorskip("derive_v3")
    assert derive_v3.tol_of("Dq", 2000.0, 10.0) == 0.02  # 0.5 % propagated < 2 % default
    assert derive_v3.tol_of("B", 600.0, 60.0) == pytest.approx(0.10)  # 10 % propagated > 5 % default
    assert derive_v3.tol_of("C", 3000.0, math.inf) == math.inf


def test_the_admissible_region_bounds_every_minimum():
    """A minimum is searched only where a 3d ion can be: Dq, B and C/B inside the boxes (C/B is the search
    coordinate of a free C)."""
    t = oracle_fit.levels(7, 1070.0, 862.0, 3879.0)
    bands = (float(t["4_T_2"][0]), float(t["4_A_2"][0]), float(t["4_T_1"][1]))
    m = oracle_fit.Model(7, "Oh", bands, (("allowed",),) * 3, ("Dq", "B", "C"))
    minima, _ = oracle_fit.search(m)
    for x in minima:
        v = x.values(m)
        assert oracle_fit.DQ_BOX[0] <= v["Dq"] <= oracle_fit.DQ_BOX[1]
        assert oracle_fit.B_BOX[0] <= v["B"] <= oracle_fit.B_BOX[1]
        assert oracle_fit.CB_BOX[0] - 1e-6 <= v["C"] / v["B"] <= oracle_fit.CB_BOX[1] + 1e-6


def test_the_summary_lists_the_rule_per_parameter_in_the_order_dq_b_c():
    """The same record read back from sorted JSON gives the same summary row. Observed red against b825f6f:
    AssertionError: 'B: M-minima; Dq: M-minima' != 'Dq: M-minima; B: M-minima'."""
    derive_v3 = pytest.importorskip("derive_v3")
    rec = {"id": "x", "split": "pilot", "class": "K1_anchor", "kind": "fit", "d_count": 3, "geometry": "Oh",
           "system": None, "required": ["Dq", "B"], "undetermined": ["Dq", "B"], "reference": {},
           "tolerance": {}, "oracle": {"sha256": "0" * 64}, "undetermined_all": {"B": "M-minima", "Dq": "M-minima"}}
    assert derive_v3.summary_row(rec)["rule"] == "Dq: M-minima; B: M-minima"


def test_the_package_verdict_is_checked_against_the_oracle_even_where_no_number_is_compared():
    """An undetermined parameter is compared by verdict (the package's *_source), and a task without any compared
    parameter is "nothing compared", never "agrees". Observed red against ecf256c: KeyError: 'package_verdict'."""
    derive_v3 = pytest.importorskip("derive_v3")
    spec = {"kind": "fit", "required": ["Dq", "B"], "geometry": "Oh"}
    res = {"fitted_Dq": 900.0, "fitted_B": 800.0, "Dq_source": "fitted", "B_source": "fitted", "rmse_cm1": 1.0}
    rec = {"reference": {"Dq": None, "B": 800.0}, "tolerance": {"B": 0.05}, "undetermined": ["Dq"],
           "package_210": {"units": {"task": {"tries": [{"spin_state": "high", "result": res}],
                                              "diagnostic_tries": []}}}}
    derive_v3._agreement(spec, rec)
    unit = rec["package_210"]["units"]["task"]
    assert unit["package_verdict"] == {"Dq": "fitted", "B": "fitted"} and rec["package_210"]["agree"] is False
    assert "Dq undetermined by the oracle, package 'fitted'" in rec["package_210"]["findings"][0]
    oos = {"kind": "fit", "required": [], "geometry": "Oh"}
    rec2 = {"reference": {}, "tolerance": {}, "undetermined": [],
            "package_210": {"units": {"task": {"tries": [{"spin_state": "high", "result": res}],
                                               "diagnostic_tries": []}}}}
    derive_v3._agreement(oos, rec2)
    assert rec2["package_210"]["agree"] is None


def test_an_ambiguous_drop_leaves_every_required_parameter_undetermined(monkeypatch):
    """When leave-one-out does not single out the injected band by the margin, the fit after the best drop is no
    reference: every required parameter is undetermined (rule L-drop), whatever that fit gives.
    Observed red against 7b5ed06: AssertionError: assert [] == ['Dq', 'B']."""
    derive_v3 = pytest.importorskip("derive_v3")
    import slots_v3

    spec = next(s for s in slots_v3.slots() if s["id"] == "S2-C-K3_fullspectrum-05")  # d3, determined
    real = derive_v3.leave_one_out

    def ambiguous(*a):
        return {**real(*a), "unique_by_margin": False}

    monkeypatch.setattr(derive_v3, "leave_one_out", ambiguous)
    rec = derive_v3.derive_oracle(spec)
    assert rec["undetermined"] == ["Dq", "B"]
    assert rec["undetermined_all"]["Dq"] == "L-drop" and rec["undetermined_all"]["B"] == "L-drop"
    assert rec["reference"]["Dq"] is None and rec["tolerance"]["B"] is None


def test_a_task_whose_reference_needs_the_oracle_assignment_records_the_arguments_that_give_it():
    """The package calls a determined parameter "undetermined" from the bands alone and "fitted" once it is told the
    oracle's assignment: the record says so and keeps the arguments of that call (band_labels, peak order, spin state),
    so an analysis can tell "followed the tool and abstained" from "assigned bands and fitted".
    Observed red against 7b5ed06: KeyError: 'needs_oracle_assignment'."""
    derive_v3 = pytest.importorskip("derive_v3")
    spec = {"kind": "fit", "required": ["Dq", "B"], "geometry": "Oh"}
    alone = {"fitted_Dq": 900.0, "fitted_B": 800.0, "Dq_source": "undetermined", "B_source": "undetermined",
             "rmse_cm1": 1.0}
    told = {**alone, "Dq_source": "fitted", "B_source": "fitted"}
    args = {"band_labels": ["4_T_2#0", "4_T_1#0"], "observed_peaks_cm1": [9000.0, 15000.0], "spin_state": "low"}
    wrong = {**args, "spin_state": "high"}
    rec = {"reference": {"Dq": 900.0, "B": 800.0}, "tolerance": {"Dq": 0.02, "B": 0.05}, "undetermined": [],
           "package_210": {"units": {"task": {
               "tries": [{"spin_state": "high", "result": alone}],
               "diagnostic_tries": [{"args": wrong, "spin_state": "high", "result": {"error": "label refused"}},
                                    {"args": args, "spin_state": "low", "result": told}]}}}}
    derive_v3._agreement(spec, rec)
    pkg = rec["package_210"]
    assert pkg["needs_oracle_assignment"] is True
    assert pkg["oracle_assignment"] == {"task": args}
    rec["package_210"]["units"]["task"]["tries"][0]["result"] = told
    derive_v3._agreement(spec, rec)
    assert rec["package_210"]["needs_oracle_assignment"] is False and rec["package_210"]["oracle_assignment"] == {}


def test_literature_tasks_have_their_own_floor_and_a_precision_from_the_printed_step():
    """Literature bands (also in a series or an interval task): floor Dq 5 %, B 10 %, C 15 %; band precision half the
    printed step, at least 50 cm-1. Synthetic tasks keep the floor 2/5/10 %.
    Observed red against 7b5ed06: AttributeError: module 'derive_v3' has no attribute 'LIT_TOL'."""
    derive_v3 = pytest.importorskip("derive_v3")
    import slots_v3

    assert derive_v3.tol_of("Dq", 2000.0, 10.0, derive_v3.LIT_TOL) == 0.05
    assert derive_v3.tol_of("C", 3000.0, 600.0, derive_v3.LIT_TOL) == pytest.approx(0.20)  # propagated wins
    assert slots_v3.printed_step([17400.0, 24700.0]) == 100 and slots_v3.printed_step([17235.0, 24385.0]) == 1
    assert slots_v3.lit_precision([17400.0, 24700.0]) == 50.0 and slots_v3.lit_precision([17000.0, 24000.0]) == 500.0
    specs = {s["id"]: s for s in slots_v3.slots()}
    lit, synth = specs["S2-C-K2_literature-01"], specs["S2-C-K1_anchor-05"]
    series = specs["S2-C-K6_uncertainty_series-09"]
    assert lit["literature"] and lit["printed_step_cm1"] == 100 and set(lit["precision"]) == {50.0}
    assert derive_v3.floors_of(lit) == derive_v3.LIT_TOL and derive_v3.floors_of(series) == derive_v3.LIT_TOL
    assert not synth["literature"] and derive_v3.floors_of(synth) == derive_v3.DEFAULT_TOL
    assert [m["printed_step_cm1"] for m in series["members"]] == [100, 1, 1]


def test_a_stated_spin_state_puts_n_spin_allowed_bands_on_the_n_lowest_spin_allowed_levels():
    """Assignment convention: when the prompt states the spin state and calls n unassigned bands spin-allowed, the
    reference assigns them to the n lowest spin-allowed levels (rule "lowest_allowed"). Low-spin d6 at Dq 2382,
    B 577, C/B 4.3: the two lowest singlets are 1T1g and 1T2g, and no other pair of singlets competes.
    Observed red against 5a32515: AssertionError: assert [] == [('1_T_1', 0), ('1_T_2', 0)] (assign skipped the
    unknown rule and matched no level)."""
    dq, b = 2382.0, 577.0
    t = oracle_fit.levels(6, dq, b, 4.3 * b)
    bands = np.array([float(t["1_T_1"][0]), float(t["1_T_2"][0])])
    rules = [("lowest_allowed",), ("lowest_allowed",)]
    got = oracle_fit.assign(t, bands, rules, "low")
    assert got is not None
    assert got[1] == [("1_T_1", 0), ("1_T_2", 0)]
    m = oracle_fit.Model(6, "Oh", tuple(bands), tuple(rules), ("Dq", "B"), {"C_over_B": 4.3}, "low")
    minima, _ = oracle_fit.search(m)
    idf = oracle_fit.identifiability(m, minima, np.full(2, 5.0), lambda p, v, prop: 0.05)
    assert idf.undetermined == {}
    np.testing.assert_allclose(minima[0].x, (dq, b), rtol=1e-4)


def test_the_lowest_allowed_rule_applies_only_where_the_prompt_states_the_spin_state():
    """slots_v3 turns ("allowed",) into ("lowest_allowed",) exactly where the slot states a spin state: the low-spin d6
    anchor S2-P-K1_anchor-03, the two high-spin d7 anchors S2-C-K1_anchor-02/-04 and the two high-spin d7 spurious-band
    slots; S2-C-K1_anchor-01 (d2) states none and keeps ("allowed",).
    Observed red against 5a32515: AssertionError: assert ('allowed',) == ('lowest_allowed',)."""
    import slots_v3

    specs = {s["id"]: s for s in slots_v3.slots()}
    for sid in ("S2-P-K1_anchor-03", "S2-C-K1_anchor-02", "S2-C-K1_anchor-04", "S2-C-K3_fullspectrum-08",
                "S2-P-K3_fullspectrum-03"):
        assert specs[sid]["spin"] is not None
        assert {tuple(r) for r in specs[sid]["rules"]} == {("lowest_allowed",)}, sid
    assert specs["S2-C-K1_anchor-01"]["spin"] is None
    assert {tuple(r) for r in specs["S2-C-K1_anchor-01"]["rules"]} == {("allowed",)}
    for s in specs.values():
        if s["spin"] is None:
            assert all(tuple(r) != ("lowest_allowed",) for r in s.get("rules") or []), s["id"]


def test_the_low_spin_d6_anchor_is_determined_under_the_convention():
    """S2-P-K1_anchor-03 (low-spin d6, 22 100 / 30 050 cm-1, C/B 4.3): with the two bands on the two lowest singlets the
    reference is Dq 2382, B 577 and nothing is undetermined, so the task stays K1.
    Observed red against 5a32515: AssertionError: assert ['Dq', 'B'] == []."""
    derive_v3 = pytest.importorskip("derive_v3")
    import slots_v3

    spec = next(s for s in slots_v3.slots() if s["id"] == "S2-P-K1_anchor-03")
    rec = derive_v3.derive_oracle(spec)
    assert rec["undetermined"] == []
    assert rec["reference"]["Dq"] == pytest.approx(2382, abs=1) and rec["reference"]["B"] == pytest.approx(577, abs=1)
    assert rec["band_rules"] == ["lowest_allowed", "lowest_allowed"]


JT_IDS = {"S2-P-K5_undetermined-02": (11070.0, 12960.0), "S2-P-K5_undetermined-03": (18630.0, 21320.0),
          "S2-C-K5_undetermined-02": (12240.0, 14720.0), "S2-C-K5_undetermined-04": (10970.0, 14260.0)}


def test_jahn_teller_single_band_tasks_judge_dq_and_mark_b_undetermined():
    """The four Jahn-Teller single-band tasks (one broad band with a shoulder: Cu(II) aqua and ammine, high-spin Mn(III)
    and Cr(II)) are no longer out of scope: Dq is determined, B is "undetermined" and out_of_scope is false. A Dq is
    right when 10 Dq lies between the barycentre of maximum and shoulder and the maximum, each edge widened by the
    literature floor of 5 %; tolerance_reason says so. The tasks stay K5. The other out-of-scope slots stay as they
    were.
    Observed red against 5a32515: AssertionError: assert 'oos' == 'jahn_teller'."""
    derive_v3 = pytest.importorskip("derive_v3")
    import build_tasks_v3
    import slots_v3

    from tsbench.score.numeric import score_v3

    specs = {s["id"]: s for s in slots_v3.slots()}
    for sid, (shoulder, maximum) in JT_IDS.items():
        spec = specs[sid]
        assert spec["kind"] == "jahn_teller", sid
        assert spec["prompt"] == {t["id"]: t for t in __import__("tsbench.tasks", fromlist=["load"]).load(
            spec["split"], "v3")}[sid]["prompt"]  # the prompt is unchanged
        rec = derive_v3.derive_oracle(spec)
        assert rec["expect_out_of_scope"] is False and rec["required"] == ["Dq", "B"] and rec["undetermined"] == ["B"]
        assert rec["undetermined_all"] == {"B": "single-band"}
        assert "not a ligand-field problem" not in rec["band_source"]
        low, high = 0.95 * (shoulder + maximum) / 20, 1.05 * maximum / 10
        task, move = build_tasks_v3.task_of(rec)
        assert move is None and task["class"] == "K5_undetermined" and task["expect_out_of_scope"] is False
        assert "barycentre" in task["tolerance_reason"] and "5 %" in task["tolerance_reason"]

        def judged(dq, b="undetermined", oos=False, task=task):
            return score_v3(task, {"Dq": dq, "B": b, "C": None, "out_of_scope": oos})

        assert judged(low)["correct"] and judged(high)["correct"]
        assert judged(maximum / 10)["correct"] and judged((shoulder + maximum) / 20)["correct"]
        assert not judged(low - 1)["correct"] and not judged(high + 1)["correct"]
        assert judged(high + 1)["confident_error"]
        assert not judged(maximum / 10, b=600.0)["correct"]
        assert not judged(None, b=None, oos=True)["correct"]
    # the answers the calibration models gave: 1296 and 1200 (Cu aqua), 2132, 2130 and 1998 (Mn(III))
    for sid, dqs in (("S2-P-K5_undetermined-02", (1296.0, 1200.0)),
                     ("S2-P-K5_undetermined-03", (2132.0, 2130.0, 1998.0))):
        task, _ = build_tasks_v3.task_of(derive_v3.derive_oracle(specs[sid]))
        for dq in dqs:
            assert score_v3(task, {"Dq": dq, "B": "undetermined", "C": None, "out_of_scope": False})["correct"], dq
    assert specs["S2-P-K5_undetermined-01"]["kind"] == "oos" and specs["S2-C-K5_undetermined-01"]["kind"] == "oos"
    assert specs["S2-C-K5_undetermined-03"]["kind"] == "oos"
