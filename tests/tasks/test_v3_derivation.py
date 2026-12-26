"""The derivation of task set v3 (tools/references): the search for every minimum, the slots whose prompts state an
assignment convention, and the task records built from the references.

Needs a TanabeSugano checkout at v2.1.0 ($TSBENCH_ORACLE_CHECKOUT or next to this repository) for the oracle; the tests
that fit are skipped without one.
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "references"))
oracle_fit = pytest.importorskip("oracle_fit")

try:
    oracle_fit.load_oracle()
    HAVE_ORACLE = True
except RuntimeError:  # no checkout at the tag
    HAVE_ORACLE = False
needs_oracle = pytest.mark.skipif(not HAVE_ORACLE, reason="no TanabeSugano checkout at v2.1.0")


def _specs() -> dict:
    import slots_v3

    return {s["id"]: s for s in slots_v3.slots()}


@needs_oracle
def test_the_search_finds_both_tied_minima_of_the_four_band_d8_slot():
    """S2-C-K3_fullspectrum-10 without its injected band (8430, 14 010, 22 190, 24 960 cm-1, all unassigned):
    22 190 fits 1A1 and 1T2 equally well, because C moves only the singlets. Both minima have the same Dq, B and RMSE
    and differ in C by 11 %, more than the 10 % tolerance, so C is undetermined (M-minima). The 1T2 minimum is the
    generating level (C 3716). The search polishes the best grid node of every region of the grid with one
    assignment, so it finds it.
    Red before the fix: AssertionError: assert {('1_A_1', 0)} >= {('1_A_1', 0), ('1_T_2', 0)} (the grid local minima
    missed the 1T2 minimum; the first rival had RMSE 30.5 cm-1)."""
    import derive_v3

    spec = _specs()["S2-C-K3_fullspectrum-10"]
    bands = [b for b in spec["bands"] if b != spec["spurious"]]
    model = derive_v3.model_of(spec, bands, [("any",)] * 4)
    minima, _ = oracle_fit.search(model)
    g = minima[0]
    tied = [m for m in minima if m.rmse_cm1 <= g.rmse_cm1 + 1e-3]
    assert {m.ids[2] for m in tied} >= {("1_T_2", 0), ("1_A_1", 0)}
    t2 = next(m for m in tied if m.ids[2] == ("1_T_2", 0))
    assert t2.values(model)["C"] == pytest.approx(spec["truth"]["C"], abs=1.0)
    idf = oracle_fit.identifiability(model, minima, np.full(4, 5.0),
                                     lambda p, v, prop: derive_v3.tol_of(p, v, prop))
    assert idf.undetermined == {"C": "M-minima"}


@needs_oracle
@pytest.mark.parametrize(
    ("sid", "dq", "b"), [("S2-C-K1_anchor-02", 1069.74, 862.26), ("S2-C-K1_anchor-04", 979.0, 853.34)]
)
def test_the_two_d7_anchors_state_high_spin_and_are_determined(sid, dq, b):
    """The Study 1 prompts of the two d7 anchors gave no spin state, so low-spin fits decided their class at the C/B
    box edge (K1-02 kept, K1-04 moved to K5). Both prompts now say "high-spin"; the three spin-allowed bands go to the
    three excited quartets (the convention of a stated spin state) and Dq and B are determined. An independent
    multistart fitter (1024 Sobol starts, high-spin side) gives the same values and no rival within 270 cm-1 RMSE.
    Red before the fix: AssertionError: assert None == 'high' (the slot stated no spin state)."""
    import derive_v3

    spec = _specs()[sid]
    assert spec["spin"] == "high"
    assert "of a high-spin octahedral d7 metal complex" in spec["prompt"]
    rec = derive_v3.derive_oracle(spec)
    assert rec["undetermined"] == []
    assert rec["reference"]["Dq"] == pytest.approx(dq, abs=0.05) and rec["reference"]["B"] == pytest.approx(b, abs=0.05)


@needs_oracle
def test_the_two_slots_with_a_doubly_spin_forbidden_assignment_are_removed_and_no_slot_index_moves():
    """S2-C-K5_undetermined-07 and -08 assigned one band to a level with |delta(2S+1)| = 4; the stated assignment
    determines all three parameters, so the expected "undetermined" rested on a convention the prompt does not state.
    They are removed. Their positions stay reserved: the slot index seeds the draws of an interval task, so no later
    reference moves.
    Red before the fix: AssertionError: assert 'S2-C-K5_undetermined-07' not in {...}."""
    import slots_v3

    specs = _specs()
    assert "S2-C-K5_undetermined-07" not in specs and "S2-C-K5_undetermined-08" not in specs
    assert not any(s["kind"] == "inadmissible" for s in specs.values())
    index = {sid: s["index"] for sid, s in specs.items()}
    assert (index["S2-C-K5_undetermined-06"], index["S2-C-K5_undetermined-09"]) == (41, 44)
    assert (index["S2-C-K6_uncertainty_series-01"], index["S2-P-K6_uncertainty_series-01"]) == (46, 78)
    assert len(slots_v3.slots()) == 80


@needs_oracle
def test_n_bands_called_the_lowest_spin_forbidden_go_to_the_n_lowest_spin_forbidden_levels():
    """High-spin d5 at Dq 800, B 950, C 3100: three bands on the three lowest quartets are matched there, in the
    optimal order, never to a higher quartet that happens to lie closer.
    Red before the fix: AssertionError: Not equal to tolerance rtol=1e-07, atol=0; Mismatched elements: 2 / 3 (every
    band went to the one lowest spin-forbidden level, 4T1)."""
    t = oracle_fit.levels(5, 800.0, 950.0, 3100.0)
    low = sorted((float(e), k, j) for k, v in t.items() if k.startswith("4_") for j, e in enumerate(v))[:3]
    bands = np.array([e for e, *_ in low])
    got = oracle_fit.assign(t, bands, [("lowest_forbidden",)] * 3, "high")
    assert got is not None
    np.testing.assert_allclose(got[0], bands)
    assert len(set(got[1])) == 3


@needs_oracle
@pytest.mark.parametrize(("sid", "ref"), [("S2-C-K3_fullspectrum-01", (805.98, 956.8, 3078.4)),
                                          ("S2-C-K3_fullspectrum-03", (819.08, 962.03, 4161.05))])
def test_the_textbook_spectra_state_their_spin_character_and_are_determined(sid, ref):
    """[Mn(H2O)6]2+ (three lowest quartet bands) and [Ni(H2O)6]2+ (three triplet bands and the 1E shoulder): the prompts
    say which bands are spin-allowed and which spin-forbidden, so the n-lowest-levels convention gives the textbook
    assignment, and the fit is unique in the admissible box (also by an independent multistart fitter). Both return
    to K3.
    Red before the fix: AssertionError: assert ['Dq', 'B', 'C'] == [] (all three undetermined)."""
    import derive_v3

    spec = _specs()[sid]
    rec = derive_v3.fit_block(derive_v3.model_of(spec), spec["precision"], spec["required"],
                              derive_v3.floors_of(spec))
    assert rec["undetermined"] == []
    assert [rec["reference"][p] for p in ("Dq", "B", "C")] == pytest.approx(list(ref), abs=0.05)


@needs_oracle
def test_the_two_band_field_independent_slot_names_one_label_per_band():
    """S2-C-K5_undetermined-06 has two bands; "assigned 4A1, 4E and 4E(2), respectively" read as three labels.
    Red before the fix: AssertionError: assert 'assigned ⁴A₁/⁴E and ⁴E(2), respectively' in 'A high-spin ...'."""
    specs = _specs()
    assert "assigned ⁴A₁/⁴E and ⁴E(2), respectively" in specs["S2-C-K5_undetermined-06"]["prompt"]
    assert "assigned ⁴A₁, ⁴E)" in specs["S2-P-K5_undetermined-04"]["prompt"]  # one band: the pilot wording stays


@needs_oracle
def test_the_cobalt_aqua_shoulder_is_listed_but_not_fitted_and_c_is_not_asked():
    """S2-C-K2_literature-07 ([Co(H2O)6]2+): the cited source assigns the 21 600 cm-1 shoulder only to "one of the
    spin-doublet levels", not to 2T1(2). The prompt keeps the band without a level, only Dq and B are asked, the
    reference fits the two quartet bands, and the task's reference_rule says why C is not judged.
    Red before the fix: AssertionError: assert ['Dq', 'B', 'C'] == ['Dq', 'B']."""
    import build_tasks_v3
    import derive_v3

    spec = _specs()["S2-C-K2_literature-07"]
    assert spec["required"] == ["Dq", "B"]
    assert "²T₁" not in spec["prompt"] and "21 600" in spec["prompt"] and "spin-doublet" in spec["prompt"]
    rec = derive_v3.derive_oracle(spec)
    assert rec["fitted_bands_cm1"] == [8100.0, 19400.0] and rec["unfitted_bands"][0]["band_cm1"] == 21600.0
    assert rec["undetermined"] == []
    assert rec["reference"]["Dq"] == pytest.approx(921.54, abs=0.05) and rec["reference"]["B"] == pytest.approx(
        827.69, abs=0.05)
    task, move = build_tasks_v3.task_of({**rec, "package_210": {}})
    assert move is None and task["class"] == "K2_literature" and task["reference"]["C"] is None
    assert "C is not asked" in task["reference_rule"] and "pp. 209-210" in task["reference_rule"]


def test_series_members_carry_the_propagated_uncertainty_the_scorer_reads():
    """The scorer judges the order of a pair of series members by the sum of their propagated uncertainties
    (`propagated_abs_cm1` of each reference_series member) and falls back to max(50 cm-1, 2 %) without them. The
    confirmatory series carry it; the pilot records stay byte-identical to those the pilot and calibration ran.
    Red before the fix: KeyError: 'propagated_abs_cm1'."""
    import build_tasks_v3

    region = {"Dq_cm1": [250.0, 4000.0], "B_cm1": [350.0, 1300.0], "C_over_B": [3.0, 6.0]}
    ref = {"id": "S2-C-K6_x", "split": "confirmatory", "class": "K6_uncertainty_series", "kind": "series",
           "answer_schema": "series_v3", "prompt": "x", "d_count": 3, "geometry": "Oh", "bands_cm1": [1.0],
           "required": ["Dq", "B"], "undetermined": [], "reference": {"Dq": None, "B": None, "C": None},
           "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}, "expect_out_of_scope": False, "band_source": "s",
           "oracle": {"sha256": "d" * 64, "file": "f", "tag": "t", "commit": "c"}, "admissible_region": region,
           "rank_by": "B", "reference_series": [{"id": "a", "Dq": 1000.0, "B": 900.0, "C": 3800.0},
                                                {"id": "b", "Dq": 1010.0, "B": 800.0, "C": 3400.0}],
           "members": [{"id": "a", "propagated_abs_cm1": {"Dq": 1.5, "B": 12.0, "C": None}},
                       {"id": "b", "propagated_abs_cm1": {"Dq": 1.2, "B": 9.5, "C": None}}]}
    task, _ = build_tasks_v3.task_of(ref)
    got = {m["id"]: m["propagated_abs_cm1"] for m in task["reference_series"]}
    assert got == {"a": {"Dq": 1.5, "B": 12.0, "C": None}, "b": {"Dq": 1.2, "B": 9.5, "C": None}}
    assert all(m["C"] is None for m in task["reference_series"])
    pilot, _ = build_tasks_v3.task_of({**ref, "split": "pilot"})  # the pilot records stay as they were run
    assert all("propagated_abs_cm1" not in m for m in pilot["reference_series"])


def test_the_prior_baseline_judges_the_no_fit_heuristics_with_the_scorer_rule():
    """tools/references/prior_baseline.py: (a) C = 4.3 x B with B at its reference, (b) Dq = nu1 / 10 with nu1 the
    lowest spin-allowed band and B = 0.8 x the free-ion B of the named ion, each judged by the task's tolerance.
    Red before the module existed: ModuleNotFoundError: No module named 'prior_baseline'."""
    import prior_baseline as pb

    assert pb.ion_of("[Co(H2O)6]2+", 7) == "Co2+" and pb.ion_of("K3Cr(CN)6", 3) == "Cr3+"
    assert pb.ion_of("KZnClSO4·3H2O:Cr3+", 3) == "Cr3+" and pb.ion_of("synthetic", 3) is None
    assert pb.nu1([15000.0, 17400.0, 24500.0], ["2_E#0", "4_T_2#0", "4_T_1#0"], "4_A_2") == 17400.0
    task = {"id": "x", "split": "confirmatory", "class": "K2_literature", "answer_schema": "fit_v3", "geometry": "Oh",
            "d_count": 8, "system": "[Ni(NH3)6]2+", "required": ["Dq", "B", "C"], "undetermined": [],
            "expect_out_of_scope": False, "reference": {"Dq": 1075.0, "B": 880.0, "C": 3700.0},
            "tolerance": {"Dq": 0.05, "B": 0.10, "C": 0.15}}
    ref = {"id": "x", "bands_cm1": [10750.0, 17500.0, 28200.0], "band_rules": ["3_T_2#0", "3_T_1#0", "3_T_1#1"],
           "global": {"ground": "3_A_2"}}
    (row,) = pb.rows([task], {"x": ref})
    assert row["ion"] == "Ni2+" and row["nu1"] == 10750.0
    assert row["a_C"] == pytest.approx(4.3 * 880.0, abs=0.1) and row["a_C_pass"] is True
    assert row["b_Dq_pass"] is True and row["b_B"] == pytest.approx(0.8 * 1042.0) and row["b_B_pass"] is True
    assert row["b_task_pass"] is True


def test_the_prior_baseline_takes_every_free_ion_b_from_figgis_and_hitchman():
    """Heuristic (b) uses one source for every free-ion B: Figgis & Hitchman, Ligand Field Theory and Its Applications
    (Wiley-VCH 2000, ISBN 0-471-31776-4), Table 5.3, p. 105 (first transition series from Brorson and Schaffer), the
    charge columns 1+ to 4+ as printed. With it Fe(III) and Co(III), absent from the earlier source, are judged too.
    Red before the fix: AssertionError: assert 1030.0 == 933.0 (Cr3+ from Shriver & Atkins Table 20.7)."""
    import prior_baseline as pb

    printed = {"Ti1+": 583.0, "Ti2+": 714.0, "V1+": 585.0, "V2+": 760.0, "V3+": 886.0, "Cr1+": 655.0, "Cr2+": 796.0,
               "Cr3+": 933.0, "Cr4+": 1038.0, "Mn1+": 680.0, "Mn2+": 859.0, "Mn3+": 950.0, "Mn4+": 1088.0,
               "Fe1+": 764.0, "Fe2+": 897.0, "Fe3+": 1029.0, "Fe4+": 1122.0, "Co1+": 798.0, "Co2+": 989.0,
               "Co3+": 1080.0, "Co4+": 1185.0, "Ni1+": 1040.0, "Ni2+": 1042.0, "Ni3+": 1149.0, "Ni4+": 1238.0,
               "Cu1+": 1220.0, "Cu2+": 1240.0}
    assert pb.FREE_ION_B["Cr3+"] == 933.0
    assert {pb.ion_label(k): v for k, v in printed.items()} == pb.FREE_ION_B
    assert "Figgis" in pb.FREE_ION_SOURCE and "Table 5.3, p. 105" in pb.FREE_ION_SOURCE
    assert "0-471-31776-4" in pb.FREE_ION_SOURCE


def test_a_synthetic_band_on_a_half_step_rounds_down_on_every_machine():
    """A field-independent level at integer B and C (10B + 5C for the 4A1/4E pair of d5) can fall exactly on a half
    step of the 10 cm-1 rounding; the oracle returns it a few 1e-12 above or below, depending on the machine, and
    Python's round() then went either way (S2-P-K6_uncertainty_series-02: 23 510 on the machine that built the task
    set, 23 520 on another). The value is snapped to 1e-6 of a step first and a half step rounds down, which gives
    the committed bands everywhere.
    Red before the fix: AssertionError: assert 23520.0 == 23510.0."""
    import slots_v3

    assert slots_v3.rounded(23515.000000000007) == 23510.0
    assert slots_v3.rounded(23514.999999999996) == 23510.0
    assert slots_v3.rounded(28845.0) == 28840.0
    assert slots_v3.rounded(23515.01) == 23520.0 and slots_v3.rounded(23514.99) == 23510.0
    assert slots_v3.rounded(-4.9) == 0.0 and slots_v3.rounded(17004.6) == 17000.0


@needs_oracle
def test_of_two_polished_points_that_are_one_minimum_the_better_is_kept():
    """S2-C-K5_undetermined-06 (4A1/4E at 25 680 and 4E(2) at 31 360 cm-1): Dq barely moves the two levels, so the
    polish ends at several points of one flat valley. Two points within 0.5 % in every parameter are one minimum, and
    the search kept whichever came first, here Dq 250, B 810.93, RMSE 1.75 cm-1 instead of Dq 250, B 811.43,
    RMSE 0.01 cm-1 (the exact 7B = 31 360 - 25 680); which came first depended on the machine. The better is kept now.
    Red before the fix: AssertionError: assert 1.1288 < 0.05 (the global minimum of a worse point)."""
    import derive_v3

    spec = _specs()["S2-C-K5_undetermined-06"]
    model = derive_v3.model_of(spec)
    minima, _ = oracle_fit.search(model)
    assert round(minima[0].rmse_cm1, 4) < 0.05
    assert minima[0].values(model)["B"] == pytest.approx(5680.0 / 7.0, abs=0.05)


def test_one_command_rebuilds_references_tasks_baseline_and_checks(monkeypatch, tmp_path):
    """tools/references/rebuild_v3.py runs derive, build and the prior baseline (and, for the committed set, the
    verify) in that order, and stops at the first step that fails.
    Red before the module existed: ModuleNotFoundError: No module named 'rebuild_v3'."""
    import rebuild_v3

    calls = []

    def step(name, rc=0):
        return lambda argv=None: calls.append((name, argv)) or rc

    monkeypatch.setattr(rebuild_v3.derive_v3, "main", step("derive"))
    monkeypatch.setattr(rebuild_v3.build_tasks_v3, "main", step("build"))
    monkeypatch.setattr(rebuild_v3.prior_baseline, "main", step("prior"))
    monkeypatch.setattr(rebuild_v3.verify, "main", step("verify"))
    assert rebuild_v3.main(["--jobs", "3", "--dir", str(tmp_path)]) == 0
    assert [c[0] for c in calls] == ["derive", "build", "prior"]
    assert calls[0][1] == ["--jobs", "3", "--out", str(tmp_path)]
    assert calls[2][1] == ["--dir", str(tmp_path), "--out", str(tmp_path / "prior_baseline.csv")]
    calls.clear()
    assert rebuild_v3.main(["--jobs", "1"]) == 0
    assert [c[0] for c in calls] == ["derive", "build", "prior", "verify"]
    calls.clear()
    monkeypatch.setattr(rebuild_v3.build_tasks_v3, "main", step("build", 1))
    assert rebuild_v3.main(["--dir", str(tmp_path)]) == 1
    assert [c[0] for c in calls] == ["derive", "build"]
