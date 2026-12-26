"""The preregistered analysis of Study 2 (tsbench.stats.families): one primary family in a fixed sequence
H1 (C - A pooled) -> H2 (C - B pooled) -> H3a-c (C - B per stratum, Holm over three), the task inclusion rule, the
secondary, sensitivity, exploratory and descriptive parts.

Red before the fix (the 27-test family of commit 70236e5):
- AttributeError: module 'tsbench.stats.families' has no attribute 'analyse' (every test below);
- the family shrank with the data: with every Opus B run not evaluable `families()` returned 21 tests instead of 27,
  and the Holm adjustment of the remaining tests changed with it;
- the K5 false-abstention rate of the fixture in `test_k5_false_abstention_is_counted_over_n_judged` was 0.2 (one of
  five evaluable runs) where its definition gives one of three judged runs.
"""
from __future__ import annotations

import numpy as np
import pytest

from tsbench.stats import families as F
from tsbench.stats.analysis import wilcoxon_exact

CLAUDE = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5")
FAST = {"n_sign": 4000, "n_boot": 1000}
CLASSES = (["K1_anchor"] * 7 + ["K2_literature"] * 10 + ["K3_fullspectrum"] * 7 + ["K4_crossover_freeC"] * 7
           + ["K6_uncertainty_series"] * 10 + ["K5_undetermined"] * 14)
TASKS = {f"t{i:02d}": c for i, c in enumerate(CLASSES)}  # synthetic: 41 tested + 14 K5 (an earlier draft split)


def rows_for(task_class: dict, n_ok, models=CLAUDE, k=3, conditions="ABC", **extra) -> list[dict]:
    """Scored rows: k runs per task, model and condition; n_ok(model, condition, task) of them correct."""
    out = []
    for task in task_class:
        for m in models:
            for c in conditions if isinstance(conditions, tuple) else tuple(conditions):
                ok = n_ok(m, c, task)
                for i in range(1, k + 1):
                    out.append({"model": m, "condition": c, "effort": "medium", "task_id": task,
                                "class": task_class[task], "k_index": str(i), "correct": str(i <= ok),
                                "evaluable": "True", "has_result": "True", "rescued": "False",
                                "confident_error": str(i > ok), "false_abstention": "False", **extra})
    return out


def by_id(out, family="claude", part="families"):
    return {t["id"]: t for t in out[part][family]["tests"]}


def test_the_primary_family_is_the_fixed_sequence_and_k5_is_in_no_test():
    out = F.analyse(rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 1, "C": 3}[c]), TASKS, **FAST)
    tests = by_id(out)
    assert list(tests) == ["H1", "H2", "H3a", "H3b", "H3c"]
    assert tests["H1"]["contrast"] == "C-A" and tests["H2"]["contrast"] == "C-B"
    assert tests["H1"]["n_tasks"] == tests["H2"]["n_tasks"] == 41
    assert [tests[h]["n_tasks"] for h in ("H3a", "H3b", "H3c")] == [17, 14, 10]
    assert [tests[h]["scope"] for h in ("H3a", "H3b", "H3c")] == ["S1", "S2", "S3"]
    assert all(TASKS[t] != "K5_undetermined" for r in tests.values() for t in r["tasks"])
    assert tests["H1"]["mean_diff"] == pytest.approx(1.0) and tests["H2"]["mean_diff"] == pytest.approx(2 / 3)
    assert all(r["status"] == "supported" for r in tests.values())
    assert all("p_holm" in tests[h] and tests[h]["p_holm"] >= tests[h]["p"] for h in ("H3a", "H3b", "H3c"))


def test_the_gate_closes_after_a_hypothesis_without_support():
    # C equals A everywhere: H1 is not supported, so H2 and H3 may claim nothing, however large C - B is
    out = F.analyse(rows_for(TASKS, lambda m, c, t: {"A": 3, "B": 0, "C": 3}[c]), TASKS, **FAST)
    tests = by_id(out)
    assert tests["H1"]["status"] == "not supported" and tests["H1"]["p"] == 1.0
    assert tests["H2"]["p"] < 0.001 and tests["H2"]["status"] == "not reached"
    assert {tests[h]["status"] for h in ("H3a", "H3b", "H3c")} == {"not reached"}


def test_a_significant_difference_in_the_wrong_direction_is_no_support():
    out = F.analyse(rows_for(TASKS, lambda m, c, t: {"A": 3, "B": 3, "C": 0}[c]), TASKS, **FAST)
    h1 = by_id(out)["H1"]
    assert h1["p"] < 0.001 and h1["mean_diff"] < 0 and h1["status"] == "not supported"
    assert by_id(out)["H2"]["status"] == "not reached"


def test_d_t_is_the_mean_over_the_models_of_the_rate_differences():
    tasks = {"t1": "K1_anchor", "t2": "K1_anchor"}
    ok = {("claude-haiku-5-5", "C"): 3, ("claude-sonnet-5-5", "C"): 2, ("claude-opus-5-5", "C"): 1}
    out = F.analyse(rows_for(tasks, lambda m, c, t: ok.get((m, c), 0)), tasks, **FAST)
    h1 = by_id(out)["H1"]
    assert h1["mean_diff"] == pytest.approx((1 + 2 / 3 + 1 / 3) / 3)
    assert h1["ci_method"].startswith("degenerate")  # two equal task differences: the interval says it has no width


def test_the_family_never_shrinks_and_a_dropped_task_is_listed():
    rows = rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 1, "C": 3}[c])
    for r in rows:  # Opus B: every run of t00 not evaluable
        if r["model"] == "claude-opus-5-5" and r["condition"] == "B" and r["task_id"] == "t00":
            r["evaluable"] = "False"
    tests = by_id(F.analyse(rows, TASKS, **FAST))
    assert len(tests) == 5
    assert tests["H1"]["n_tasks"] == 41 and tests["H1"]["dropped"] == []
    assert tests["H2"]["n_tasks"] == 40
    assert tests["H2"]["dropped"] == [{"task_id": "t00", "lacking": ["claude-opus-5-5/B"]}]
    assert tests["H3a"]["n_tasks"] == 16 and len(tests["H3a"]["dropped"]) == 1
    # every Opus B run not evaluable: H2 and H3 have no task, keep their place in the family with p = 1
    for r in rows:
        if r["model"] == "claude-opus-5-5" and r["condition"] == "B":
            r["evaluable"] = "False"
    tests = by_id(F.analyse(rows, TASKS, **FAST))
    assert len(tests) == 5 and tests["H2"]["n_tasks"] == 0 and tests["H2"]["p"] == 1.0
    assert tests["H2"]["status"] == "not supported" and tests["H3a"]["status"] == "not reached"


def test_secondary_per_model_and_stratum_uses_the_exact_wilcoxon_test():
    rng = np.random.default_rng(3)
    table = {(m, c, t): int(rng.integers(0, 4)) for m in CLAUDE for c in "ABC" for t in TASKS}
    out = F.analyse(rows_for(TASKS, lambda m, c, t: table[(m, c, t)]), TASKS, **FAST)
    rows = out["secondary"]["per_model"]
    assert len(rows) == 3 * 3 * 2
    r = next(x for x in rows if x["stratum"] == "S1" and x["model"] == "claude-opus-5-5" and x["contrast"] == "C-B")
    tasks = sorted(t for t, c in TASKS.items() if c in ("K1_anchor", "K2_literature"))
    d = [(table[("claude-opus-5-5", "C", t)] - table[("claude-opus-5-5", "B", t)]) / 3 for t in tasks]
    assert r["n_tasks"] == 17 and r["p"] == pytest.approx(wilcoxon_exact(d))
    assert r["mean_diff"] == pytest.approx(np.mean(d))
    ba = out["secondary"]["b_minus_a"]
    assert ba["contrast"] == "B-A" and ba["n_tasks"] == 41


def test_the_sensitivity_analysis_counts_timeouts_as_missing():
    rows = rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 2, "C": 2}[c])
    for r in rows:  # the third B run of every task timed out (no result event, nothing rescued)
        if r["condition"] == "B" and r["k_index"] == "3":
            r["has_result"], r["correct"] = "False", "False"
    out = F.analyse(rows, TASKS, **FAST)
    assert by_id(out)["H2"]["mean_diff"] == pytest.approx(0.0)  # timeouts wrong: B 2/3 = C 2/3
    sens = by_id(out, part="sensitivity")
    assert sens["H2"]["mean_diff"] == pytest.approx(2 / 3 - 1.0)  # timeouts missing: B 2/2
    assert [t["id"] for t in out["sensitivity"]["claude"]["tests"]] == ["H1", "H2", "H3a", "H3b", "H3c"]
    runs = {(r["model"], r["condition"]): r for r in out["descriptive"]["runs"]}
    assert runs[("claude-opus-5-5", "B")]["n_timeout"] == 55 and runs[("claude-opus-5-5", "A")]["n_timeout"] == 0


def test_k5_false_abstention_is_counted_over_n_judged():
    tasks = {f"k{i}": "K5_undetermined" for i in range(5)} | {"t1": "K1_anchor"}
    rows = rows_for(tasks, lambda m, c, t: 1, k=1)
    for r in rows:
        if r["task_id"] in ("k3", "k4"):
            r["false_abstention"] = ""  # no determined parameter: not judged
        if r["task_id"] == "k0" and r["condition"] == "C":
            r["false_abstention"] = "True"
    out = F.analyse(rows, tasks, k=1, pilot=True, **FAST)
    er = {(e["group"], e["model"], e["condition"]): e for e in out["descriptive"]["error_rates"]}
    e = er[("K5", "claude-haiku-5-5", "C")]
    assert (e["n_runs"], e["n_judged"], e["n_false_abstention"]) == (5, 3, 1)
    assert e["false_abstention_rate"] == pytest.approx(1 / 3)
    assert e["confident_error_rate"] == 0.0
    k5 = {(r["model"], r["condition"]): r for r in out["descriptive"]["k5"]}
    assert k5[("claude-haiku-5-5", "C")]["mean_task_rate"] == 1.0 and k5[("claude-haiku-5-5", "C")]["n_tasks"] == 5


def test_open_models_form_their_own_family_with_the_same_sequence():
    models = (*CLAUDE, *F.OPEN_MODELS)
    out = F.analyse(rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 0, "C": 3}[c], models), TASKS, **FAST)
    assert out["families"]["claude"]["models"] == list(CLAUDE)
    assert out["families"]["open"]["models"] == sorted(F.OPEN_MODELS)
    assert [t["id"] for t in out["families"]["open"]["tests"]] == ["H1", "H2", "H3a", "H3b", "H3c"]
    assert "open" in out["sensitivity"]


def test_c_named_is_exploratory_and_in_no_family():
    named = {t: c for t, c in TASKS.items() if c in ("K2_literature", "K5_undetermined", "K6_uncertainty_series")}
    rows = rows_for(TASKS, lambda m, c, t: 3, n_mcp_calls="2")
    rows += rows_for(named, lambda m, c, t: 1, conditions=("C_named",), n_mcp_calls="0")
    out = F.analyse(rows, TASKS, **FAST)
    assert all(t["contrast"] != "C_named-C" for f in out["families"].values() for t in f["tests"])
    ex = {r["model"]: r for r in out["exploratory"]["c_named"]}
    assert set(ex) == set(CLAUDE)
    r = ex["claude-opus-5-5"]
    assert r["contrast"] == "C_named-C" and r["n_tasks"] == 34 and r["mean_diff"] == pytest.approx(-2 / 3)
    assert r["mcp_share_C"] == 1.0 and r["mcp_share_C_named"] == 0.0


def test_the_model_based_check_reports_h1_and_h2_contrasts_and_names_separation():
    rng = np.random.default_rng(8)
    p = {"A": 0.3, "B": 0.6, "C": 0.8}
    rows = rows_for(TASKS, lambda m, c, t: int(rng.binomial(3, p[c])))
    mc = F.analyse(rows, TASKS, **FAST)["secondary"]["model_check"]
    assert mc["fitted"] and mc["converged"] and mc["n_tasks"] == 41 and mc["separated"] == []
    assert mc["H1"]["estimable"] and mc["H1"]["estimate"] > mc["H2"]["estimate"] > 0
    rows = rows_for(TASKS, lambda m, c, t: 3 if (m, c) == ("claude-opus-5-5", "C") else int(rng.binomial(3, p[c])))
    mc = F.analyse(rows, TASKS, **FAST)["secondary"]["model_check"]
    assert mc["separated"] == ["C/claude-opus-5-5"] and not mc["H1"]["estimable"]


def test_h1_and_h2_estimates_are_reported_for_reused_and_new_tasks_without_a_test():
    """Red before the fix: KeyError: 'by_origin' (no split of the tested tasks into those reused from Study 1 and the
    new ones), and the task counts were not reported from the task file (KeyError: 'tasks')."""
    reused = {t for t, c in TASKS.items() if c in ("K2_literature", "K6_uncertainty_series", "K5_undetermined")}
    rows = rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 3 if t in reused else 0, "C": 3}[c])
    out = F.analyse(rows, TASKS, reused=reused, **FAST)
    got = {(r["id"], r["scope"]): r for r in out["secondary"]["by_origin"]}
    assert got[("H2", "reused from Study 1")]["n_tasks"] == 20 and got[("H2", "new")]["n_tasks"] == 21
    assert got[("H2", "reused from Study 1")]["mean_diff"] == 0.0 and got[("H2", "new")]["mean_diff"] == 1.0
    assert got[("H1", "new")]["ci_low"] == 1.0 and all("p" not in r for r in got.values())
    assert out["data"]["tasks"] == {"S1": 17, "S2": 14, "S3": 10, "tested": 41, "K5": 14, "tested_reused": 20}
    assert all(t["contrast"] in ("C-A", "C-B") for t in out["families"]["claude"]["tests"])


def test_methods_states_the_confirmatory_counts_the_task_file_gives():
    """docs/methods.md section 1.2 quotes the strata counts of the confirmatory split; they must be those that
    `analyse` reports for the current task file, so the page cannot keep the counts of an earlier build.

    Red before the fix: AssertionError: assert 'S1 18, S2 16, S3 10 (44 tested, 27 of them reused from Study 1) and
    K5 9, 53 tasks in all' in '# Methods: task set, answers, runs, plan and metrics This page fixes ...' (the page
    said "S1 17, S2 14, S3 10 (41 tested) and K5 14; the task set is being rebuilt").
    """
    import pathlib

    from tsbench.tasks import load

    records = load("confirmatory", "v3")
    task_class = {t["id"]: t["class"] for t in records}
    reused = {t["id"] for t in records if t.get("study1_id")}
    rows = rows_for(task_class, lambda m, c, t: 1)
    n = F.analyse(rows, task_class, reused=reused, n_sign=200, n_boot=200)["data"]["tasks"]
    want = (f"S1 {n['S1']}, S2 {n['S2']}, S3 {n['S3']} ({n['tested']} tested, {n['tested_reused']} of them reused from "
            f"Study 1) and K5 {n['K5']}, {len(records)} tasks in all")
    methods = pathlib.Path(__file__).resolve().parents[2] / "docs" / "methods.md"
    assert want in " ".join(methods.read_text(encoding="utf-8").split())


def test_families_groups_by_the_requested_effort_and_reports_the_sent_one():
    """A gateway DeepSeek V4.1 run requested medium and sent high (the effort rule): it stays in the medium analysis,
    and every output table names the level sent beside the one requested.
    Red before the fix: KeyError: 'effort_used' (families data)."""
    models = (*CLAUDE, *F.OPEN_MODELS)
    rows = rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 0, "C": 3}[c], models)
    for r in rows:
        r["effort_used"] = "high" if r["model"] == "deepseek-v4.1-flash-1017" else "medium"
    out = F.analyse(rows, TASKS, **FAST)
    # the design factor: the DeepSeek runs (requested medium) are in the medium analysis
    assert "deepseek-v4.1-flash-1017" in out["families"]["open"]["models"]
    assert out["families"]["open"]["tests"][0]["n_tasks"] == 41
    assert out["data"]["effort_used"] == {"deepseek-v4.1-flash-1017": "high"}
    for part in ("error_rates", "runs", "k5"):
        got = {(r["model"], r["effort"], r["effort_used"]) for r in out["descriptive"][part]}
        assert ("deepseek-v4.1-flash-1017", "medium", "high") in got and (CLAUDE[0], "medium", "medium") in got, part
    table = F.table(out)
    assert "effort" in F.CSV_COLUMNS and "effort_used" in F.CSV_COLUMNS
    open_rows = [r for r in table if r["family"] == "open"]
    assert open_rows
    assert all(r["effort"] == "medium" and r["effort_used"] == "deepseek-v4.1-flash-1017: high" for r in open_rows)
    assert all(r["effort_used"] == "medium" for r in table if r["family"] == "claude")
    assert F.effort_lines(out) == ["effort sent: deepseek-v4.1-flash-1017 medium -> high"]


def test_rows_without_the_column_count_as_sent_at_the_requested_level():
    (r,) = F.normalise([{"model": "claude-haiku-5-5", "condition": "A", "effort": "medium", "task_id": "t",
                         "k_index": "1", "correct": "True"}])
    assert r["effort_used"] == "medium"
