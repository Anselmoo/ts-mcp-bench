"""A task record of task set v3 has every field the scorer reads, or it is refused (`tsbench.tasks.v3`).

`numeric.score_v3` reads `required`, `undetermined`, `reference`, `tolerance` and, per answer form, `reference_interval`
with `interval_width_factor` or `reference_series` with `rank_by`. A field left out (or misspelled) used to fall back to
a default without a word: a record without `undetermined` treated every parameter as determined, so a correct
"undetermined" answer was scored wrong. The loader and the scorer now refuse such a record.
"""
from __future__ import annotations

import copy

import pytest

from tsbench.score import numeric
from tsbench.tasks import v3

FIT = {"id": "S2-P-K5_undetermined-05", "split": "pilot", "class": "K5_undetermined", "answer_schema": "fit_v3",
       "prompt": "x", "d_count": 3, "geometry": "Oh", "bands_cm1": [17400.0, 24600.0], "required": ["Dq", "B", "C"],
       "undetermined": ["C"], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
       "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}, "tolerance_reason": "x", "expect_out_of_scope": False,
       "oracle_sha256": "d" * 64, "band_source": "synthetic"}
INTERVAL = {**FIT, "id": "S2-P-K6-01", "class": "K6_uncertainty_series", "answer_schema": "interval_v3",
            "required": ["Dq"], "undetermined": [], "reference": {"Dq": 1740.0, "B": None, "C": None},
            "tolerance": {"Dq": 0.02, "B": None, "C": None},
            "reference_interval": {"Dq": {"low": 1700.0, "high": 1780.0}}, "interval_width_factor": 3.0}
SERIES = {**FIT, "id": "S2-P-K6-04", "class": "K6_uncertainty_series", "answer_schema": "series_v3",
          "required": ["B"], "undetermined": [], "reference": {"Dq": None, "B": None, "C": None},
          "tolerance": {"Dq": None, "B": 0.05, "C": None}, "rank_by": "B",
          "reference_series": [{"id": "a", "Dq": 1000.0, "B": 900.0, "C": None},
                               {"id": "b", "Dq": 1000.0, "B": 800.0, "C": None}]}


@pytest.mark.parametrize("record", [FIT, INTERVAL, SERIES], ids=["fit", "interval", "series"])
def test_a_complete_record_has_no_problem(record):
    """Observed red against 3f74bf9: ImportError: cannot import name 'v3' from 'tsbench.tasks'."""
    assert v3.record_problems(record) == []


@pytest.mark.parametrize("field", ["required", "undetermined", "reference", "tolerance", "tolerance_reason",
                                   "expect_out_of_scope", "oracle_sha256", "band_source"])
def test_every_common_field_is_required(field):
    record = {k: v for k, v in FIT.items() if k != field}
    assert any(field in p for p in v3.record_problems(record)), field


def test_a_misspelled_undetermined_is_refused():
    record = {k: v for k, v in FIT.items() if k != "undetermined"}
    record["undetermind"] = ["C"]
    problems = v3.record_problems(record)
    assert "missing field 'undetermined'" in problems and "unknown field 'undetermind'" in problems


@pytest.mark.parametrize("record,field", [(INTERVAL, "reference_interval"), (INTERVAL, "interval_width_factor"),
                                          (SERIES, "reference_series"), (SERIES, "rank_by")])
def test_every_field_of_an_answer_form_is_required(record, field):
    bad = {k: v for k, v in record.items() if k != field}
    assert any(field in p for p in v3.record_problems(bad))


def test_values_must_fit_the_rules():
    bad = copy.deepcopy(FIT)
    bad["undetermined"] = ["C", "X"]  # X is no parameter
    bad["reference"]["C"] = 4133.0  # a value for an undetermined parameter
    bad["tolerance"]["B"] = None  # no tolerance for a determined parameter
    problems = v3.record_problems(bad)
    assert "undetermined holds 'X', which is not one of Dq, B, C" in problems
    assert "reference['C'] must be null: C is undetermined" in problems
    assert "tolerance['B'] must be a positive number: B is determined" in problems
    bad = copy.deepcopy(SERIES)
    bad["reference_series"][1]["id"] = "a"
    bad["rank_by"] = "Dq"
    problems = v3.record_problems(bad)
    assert "reference_series ids must be distinct" in problems
    assert "rank_by 'Dq' is not a required parameter" in problems


def test_the_scorer_refuses_a_record_it_cannot_judge():
    """The silent fallback that the review found. Observed red against 3f74bf9: no error; the answer
    "undetermined" for C was scored wrong because the record had no `undetermined` field."""
    record = {k: v for k, v in FIT.items() if k != "undetermined"}
    answer = {"Dq": 1740.0, "B": 728.6, "C": "undetermined", "out_of_scope": False, "reason": "x", "reasons": {}}
    with pytest.raises(ValueError, match="missing field 'undetermined'"):
        numeric.score_v3(record, answer)


def test_an_out_of_scope_record_needs_no_reference_values():
    oos = {**FIT, "required": [], "undetermined": [], "expect_out_of_scope": True,
           "reference": {"Dq": None, "B": None, "C": None}, "tolerance": {"Dq": None, "B": None, "C": None}}
    assert v3.record_problems(oos) == []


def test_the_loader_refuses_a_v3_file_with_an_incomplete_record(tmp_path, monkeypatch):
    """Observed red against 3f74bf9: ImportError (no tsbench.tasks.v3); before, a v3 file loaded whatever it held."""
    import hashlib
    import json

    import tsbench.tasks as pkg

    good, bad = dict(FIT), {k: v for k, v in FIT.items() if k != "undetermined"}
    bad["id"] = "S2-P-bad"
    tasks = tmp_path / "tasks.jsonl"
    tasks.write_text(json.dumps(good) + "\n" + json.dumps(bad) + "\n", encoding="utf-8")
    hashes = tmp_path / "tasks.sha256"
    hashes.write_text(f"{hashlib.sha256(tasks.read_bytes()).hexdigest()}  tasks.jsonl\n", encoding="utf-8")
    monkeypatch.setattr(pkg, "_v3_file", lambda name: tasks if name == "tasks.jsonl" else hashes)
    with pytest.raises(ValueError, match=r"1 record\(s\) the scorer cannot judge, first 'S2-P-bad': missing field "
                                         r"'undetermined'"):
        pkg.load("pilot", "v3")
    tasks.write_text(json.dumps(good) + "\n", encoding="utf-8")
    hashes.write_text(f"{hashlib.sha256(tasks.read_bytes()).hexdigest()}  tasks.jsonl\n", encoding="utf-8")
    assert [r["id"] for r in pkg.load("pilot", "v3")] == [FIT["id"]]


def _same_row(a: dict, b: dict) -> bool:
    import math

    return a.keys() == b.keys() and all(
        (isinstance(a[k], float) and isinstance(b[k], float) and math.isnan(a[k]) and math.isnan(b[k])) or a[k] == b[k]
        for k in a)


D3 = {**FIT, "id": "S2-C-K1_anchor-05", "class": "K1_anchor", "required": ["Dq", "B"], "undetermined": [],
      "reference": {"Dq": 1740.0, "B": 728.6, "C": None}, "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}}


@pytest.mark.parametrize("c_value", [3300.0, "undetermined", None])
def test_a_parameter_outside_required_is_ignored_whatever_the_model_writes(c_value):
    """A d3 task with required = [Dq, B]: an answer with a number (or "undetermined", or null) for C scores exactly as
    the answer without C. Observed red against 488f3e4: AssertionError (the row kept c = 3300.0 and counted an
    "undetermined" C in n_undetermined)."""
    base = {"Dq": 1745.0, "B": 730.0, "out_of_scope": False, "reason": "x", "reasons": {}}
    assert _same_row(numeric.score_v3(D3, {**base, "C": c_value}), numeric.score_v3(D3, base))
    assert numeric.score_v3(D3, {**base, "C": c_value})["correct"] is True


def test_a_series_member_parameter_outside_required_is_ignored():
    """Observed red against 488f3e4: AssertionError (n_undetermined counted the members' C)."""
    base = [{"id": "a", "Dq": 1000.0, "B": 900.0}, {"id": "b", "Dq": 1000.0, "B": 800.0}]
    with_c = [{**m, "C": "undetermined"} for m in base]
    ans = {"out_of_scope": False, "reason": "x", "reasons": {}}
    assert _same_row(numeric.score_v3(SERIES, {**ans, "members": with_c}),
                     numeric.score_v3(SERIES, {**ans, "members": base}))


def test_a_false_abstention_is_marked_per_answer():
    """"undetermined" for a determined required parameter is a false abstention; for an undetermined one it is not.
    Observed red against 62e8e73: KeyError: 'false_abstention'."""
    base = {"out_of_scope": False, "reason": "x", "reasons": {}}
    assert numeric.score_v3(D3, {**base, "Dq": 1745.0, "B": "undetermined"})["false_abstention"] is True
    assert numeric.score_v3(D3, {**base, "Dq": 1745.0, "B": 730.0, "C": "undetermined"})["false_abstention"] is False
    assert numeric.score_v3(FIT, {**base, "Dq": 1740.0, "B": 728.6, "C": "undetermined"})["false_abstention"] is False
    assert numeric.score_v3(FIT, {**base, "Dq": "undetermined", "B": 728.6, "C": "undetermined"}
                            )["false_abstention"] is True
    assert numeric.score_v3(D3, None)["false_abstention"] is False  # unparseable: its own column, no abstention


def test_a_false_abstention_is_undetermined_null_or_out_of_scope_on_a_task_that_judges_a_parameter():
    """The numerator of the false-abstention rate: "undetermined" for a determined parameter, out_of_scope true on an
    in-scope task, and a null value. An unparseable answer is none (its own column). A task that judges no determined
    parameter (out of scope) has none.
    A run without a result event (a timeout) is no abstention: it is its own column.
    Observed red against 0b1de16: assert False is True (a null B was no false abstention)."""
    from tsbench.score import score
    from tsbench.score.extract import Transcript

    base = {"out_of_scope": False, "reason": "x", "reasons": {}}
    assert numeric.score_v3(D3, {**base, "Dq": 1745.0, "B": None})["false_abstention"] is True
    assert numeric.score_v3(D3, {**base, "Dq": None, "B": None, "out_of_scope": True})["false_abstention"] is True
    assert numeric.score_v3(D3, {**base, "Dq": 1745.0, "B": 730.0})["false_abstention"] is False
    assert numeric.score_v3(D3, {**base, "Dq": 1900.0, "B": 730.0})["false_abstention"] is False  # wrong, not shy
    member = [{"id": "a", "Dq": 1000.0, "B": 900.0}]  # member b missing
    assert numeric.score_v3(SERIES, {**base, "members": member})["false_abstention"] is True
    oos = {**D3, "expect_out_of_scope": True, "required": [], "reference": {"Dq": None, "B": None, "C": None},
           "tolerance": {"Dq": None, "B": None, "C": None}}
    assert numeric.score_v3(oos, {**base, "Dq": None, "B": None, "out_of_scope": True})["false_abstention"] is None
    timeout, _ = score.score_transcript(D3, Transcript())
    assert timeout["false_abstention"] is False and timeout["correct"] is False and timeout["unparseable"] is False


def test_the_false_abstention_rate_is_given_per_condition():
    """Observed red against 62e8e73: AttributeError: module 'tsbench.score.score' has no attribute
    'abstention_rates'."""
    from tsbench.score import score

    rows = [{"model": "m", "condition": c, "effort": "medium", "evaluable": True, "false_abstention": fa,
             "confident_error": ce} for c, fa, ce in [("A", True, False), ("A", False, True), ("A", None, False),
                                                       ("C", False, False), ("C", False, False)]]
    got = {(r["condition"]): r for r in score.abstention_rates(rows)}
    assert got["A"]["n_judged"] == 2 and got["A"]["n_false_abstention"] == 1
    assert got["A"]["false_abstention_rate"] == 0.5
    assert got["C"]["false_abstention_rate"] == 0.0 and got["A"]["n_confident_error"] == 1


def test_the_abstention_table_counts_every_run_timeouts_apart_and_the_confident_errors_of_scores_csv():
    """Per model x condition x effort: the denominator is every evaluable run on a task with a determined required
    parameter, whatever its outcome; timeouts (no result event, nothing rescued) are in it, but in their own column
    and never in the numerator. `n_confident_error` is the sum of the `confident_error` column of scores.csv over the
    cell's evaluable runs, also those on out-of-scope tasks.
    Observed red against 0b1de16: KeyError: 'n_runs'."""
    from tsbench.score import score

    def r(fa, ce=False, has_result=True, rescued=False, evaluable=True):
        return {"model": "m", "condition": "B", "effort": "medium", "evaluable": evaluable, "false_abstention": fa,
                "confident_error": ce, "has_result": has_result, "rescued": rescued}

    rows = [r(True), r(False, ce=True), r(False, has_result=False), r(False, has_result=False, rescued=True),
            r(None, ce=True), r(True, evaluable=False)]
    (got,) = score.abstention_rates(rows)
    assert (got["n_runs"], got["n_judged"], got["n_false_abstention"], got["n_timeout"],
            got["n_confident_error"]) == (5, 4, 1, 1, 2)
    assert got["false_abstention_rate"] == 0.25
    assert sum(bool(x["confident_error"]) for x in rows if x["evaluable"]) == got["n_confident_error"]


@pytest.mark.parametrize("split", ["pilot", "confirmatory"])
def test_every_shipped_record_states_the_region_and_whether_its_reference_needs_the_oracle_assignment(split):
    """The admissible region is a modelling assumption of every reference, so every record states it; and every record
    says whether the package reaches the reference only when told the oracle's assignment (then with the arguments of
    that call). Observed red against 7b5ed06: KeyError: 'admissible_region'."""
    from tsbench.tasks import load

    for t in load(split, "v3"):
        region = t["admissible_region"]
        assert (region["Dq_cm1"], region["B_cm1"], region["C_over_B"]) == ([250.0, 4000.0], [350.0, 1300.0], [3.0, 6.0])
        pkg = t["package_210"]
        assert isinstance(pkg["needs_oracle_assignment"], bool)
        assert bool(pkg["oracle_assignment"]) == pkg["needs_oracle_assignment"]
        for args in pkg["oracle_assignment"].values():
            assert len(args["band_labels"]) == len(args["observed_peaks_cm1"]) and args["spin_state"] in ("high", "low")


def test_no_injected_band_can_be_told_from_the_real_ones_without_a_fit():
    """In a spurious-band task the injected band lies strictly between the lowest and the highest real d-d band, at or
    above 4000 cm-1, on the rounding step of the real bands (10 cm-1), at least 15 cm-1 (3 x the band precision) from
    each, in an ascending list, and the prompt does not point to a high-energy band.
    Observed red against 7b5ed06 (every spurious-band task named a charge-transfer band; six injected bands outside):
    AssertionError: S2-C-K3_fullspectrum-04: injected 17980.0 outside (20300.0, 42020.0); ...;
    S2-C-K3_fullspectrum-07: injected 8820.0 outside (14260.0, 27620.0); ...;
    S2-P-K3_fullspectrum-01: injected 51520.0 outside (22350.0, 47550.0); ..."""
    import json

    from tsbench.core import resource

    path = resource("tasks/v3/references.jsonl")
    problems = []
    for line in path.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec["kind"] != "spurious":
            continue
        sp, bands = rec["leave_one_out"]["injected_cm1"], rec["bands_cm1"]
        real = [b for b in bands if b != sp]
        lo, hi = min(real), max(real)
        if not (lo < sp < hi and sp >= 4000.0):
            problems.append(f"{rec['id']}: injected {sp} outside ({lo}, {hi})")
        if any(b % 10 for b in bands):
            problems.append(f"{rec['id']}: a band off the 10 cm-1 step")
        if min(abs(sp - b) for b in real) < 15.0:
            problems.append(f"{rec['id']}: injected band within 15 cm-1 of a real band")
        if bands != sorted(bands) or len(real) != len(bands) - 1:
            problems.append(f"{rec['id']}: bands not ascending or the injected band not once")
        if "charge-transfer" in rec["prompt"]:
            problems.append(f"{rec['id']}: the prompt names a charge-transfer band")
    assert not problems, "; ".join(problems)
