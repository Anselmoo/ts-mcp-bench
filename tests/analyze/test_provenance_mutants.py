"""Tests for src/tsbench/analyze/provenance.py that pin what a mutation run left open: the run fields, source counts,
`n_traced` and score columns `main` writes into `runs.csv`, the run fields of `numbers.csv`, the rows of
`by_group.csv`, the program name of its command line, the fitted match that wins over an echoed default, and the
class of a fit source that the table of not-fitted sources does not name.

The run folder of the `main` tests holds four runs in condition B: a fit task whose answer has two tool numbers and a
weak one, a crossover task whose answer has a typed number and two numbers of the prompt, a run of a task id the split
does not know (no task record, no row in `scores.csv`), and a batch task whose answer carries a traced top-level `B`.
Each "Observed red" line names a mutant of the mutation run, its change, and the failure this test showed against it.
"""
from __future__ import annotations

import pathlib

import pytest
from analyze_runs import bash, read_csv, result, write_run, write_scores

from tsbench.analyze import provenance

NUMERICAL = "m/B/medium/P-numerical-01-k1"
CROSSOVER = "m/B/medium/P-crossover-01-k1"
UNKNOWN = "m/B/high/Z-unknown-01-k1"
BATCH = "m/B/medium/P-batch-01-k1"


def _main(tmp_path: pathlib.Path) -> dict[str, list[dict]]:
    """The rows of `numbers.csv`, `runs.csv` and `by_group.csv` that `main` writes for the four runs."""
    runs, out = tmp_path / "runs", tmp_path / "out"
    computed = "python3 - <<'EOF'\nprint(2 * 1022.0, 2 * 351.0, 3 * 4)\nEOF"
    write_run(runs, NUMERICAL, [*bash("a", computed, "2044.0 702.0 12"),
                                *result({"Dq": 2044.0, "B": 702.0, "C": 12.0, "out_of_scope": False, "reason": "f"})])
    write_run(runs, CROSSOVER, [*bash("a", "python3 -c 'print(2044.0)'", "2044.0"),
                                *result({"Dq": 2044.0, "B": 807.0, "C": 3509.0, "out_of_scope": False, "reason": "f"})])
    write_run(runs, UNKNOWN, [*bash("a", "python3 a.py", "2044.0"),
                              *result({"Dq": 2044.0, "B": 702.0, "C": None, "out_of_scope": False, "reason": "f"})])
    write_run(runs, BATCH, [*bash("a", "python3 a.py", "2044.0 1500.0"),
                            *result({"values": [{"Dq": 1500.0}], "B": 2044.0})])
    write_scores(runs, [{"run_id": NUMERICAL, "correct": "True", "n_reported": "3", "n_traced": "2"},
                        {"run_id": CROSSOVER, "correct": "False", "n_reported": "1", "n_traced": "0"},
                        {"run_id": BATCH, "correct": "False", "n_reported": "4", "n_traced": "5"}])
    assert provenance.main(["--runs", str(runs), "--out", str(out)]) == 0
    return {name: read_csv(out / f"{name}.csv") for name in ("numbers", "runs", "by_group")}


def _by_run(rows: list[dict], *columns: str) -> dict[str, tuple[str, ...]]:
    """The given columns of each `runs.csv` row, keyed by run id."""
    return {r["run_id"]: tuple(r[c] for c in columns) for r in rows}


def test_runs_csv_counts_the_sources_of_each_run(tmp_path):
    """Each run row counts its numbers per source; two tool numbers of one run count twice, and the numbers of the
    crossover answer that the prompt writes are counted in `n_in_prompt`. The tuples are (n_numbers, n_tool,
    n_typed, n_weak, n_none, n_in_prompt).

    Observed red against mutant provenance.x_main__mutmut_21 (numbers_of gets task None): AssertionError: crossover
    ('3', '0', '1', '0', '2', '0') != ('3', '0', '1', '0', '2', '2').
    Observed red against mutant provenance.x_main__mutmut_50 (count = 1 instead of += 1): AssertionError: crossover
    ('3', '0', '1', '0', '1', '2') != ('3', '0', '1', '0', '2', '2').
    Observed red against mutant provenance.x_main__mutmut_51 (count -= 1): AssertionError: unknown task
    ('2', '-1', '0', '0', '-1', '0') != ('2', '1', '0', '0', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_54 (count += 2): AssertionError: numerical
    ('3', '4', '0', '2', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_71 (key "XXn_numbersXX"): AssertionError: numerical
    ('', '2', '0', '1', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_72 (key "N_NUMBERS"): AssertionError: unknown task
    ('', '1', '0', '0', '1', '0') != ('2', '1', '0', '0', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_73 (key "XXn_toolXX"): AssertionError: crossover
    ('3', '', '1', '0', '2', '2') != ('3', '0', '1', '0', '2', '2').
    Observed red against mutant provenance.x_main__mutmut_74 (key "N_TOOL"): AssertionError: numerical
    ('3', '', '0', '1', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_75 (count["XXtoolXX"]): AssertionError: numerical
    ('3', '0', '0', '1', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_76 (count["TOOL"]): AssertionError: unknown task
    ('2', '0', '0', '0', '1', '0') != ('2', '1', '0', '0', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_77 (key "XXn_typedXX"): AssertionError: crossover
    ('3', '0', '', '0', '2', '2') != ('3', '0', '1', '0', '2', '2').
    Observed red against mutant provenance.x_main__mutmut_78 (key "N_TYPED"): AssertionError: batch
    ('2', '2', '', '0', '0', '0') != ('2', '2', '0', '0', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_79 (count["XXtypedXX"]): AssertionError: crossover
    ('3', '0', '0', '0', '2', '2') != ('3', '0', '1', '0', '2', '2').
    Observed red against mutant provenance.x_main__mutmut_80 (count["TYPED"]): AssertionError: crossover
    ('3', '0', '0', '0', '2', '2') != ('3', '0', '1', '0', '2', '2').
    Observed red against mutant provenance.x_main__mutmut_81 (key "XXn_weakXX"): AssertionError: numerical
    ('3', '2', '0', '', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_82 (key "N_WEAK"): AssertionError: numerical
    ('3', '2', '0', '', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_83 (count["XXweakXX"]): AssertionError: numerical
    ('3', '2', '0', '0', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_84 (count["WEAK"]): AssertionError: numerical
    ('3', '2', '0', '0', '0', '0') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_85 (key "XXn_noneXX"): AssertionError: unknown task
    ('2', '1', '0', '0', '', '0') != ('2', '1', '0', '0', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_86 (key "N_NONE"): AssertionError: batch
    ('2', '2', '0', '0', '', '0') != ('2', '2', '0', '0', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_87 (count["XXnoneXX"]): AssertionError: unknown task
    ('2', '1', '0', '0', '0', '0') != ('2', '1', '0', '0', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_88 (count["NONE"]): AssertionError: crossover
    ('3', '0', '1', '0', '0', '2') != ('3', '0', '1', '0', '2', '2').
    Observed red against mutant provenance.x_main__mutmut_89 (key "XXn_in_promptXX"): AssertionError: numerical
    ('3', '2', '0', '1', '0', '') != ('3', '2', '0', '1', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_90 (key "N_IN_PROMPT"): AssertionError: batch
    ('2', '2', '0', '0', '0', '') != ('2', '2', '0', '0', '0', '0').
    Observed red against mutant provenance.x_main__mutmut_60 ((run.task and {})): AttributeError: 'NoneType' object
    has no attribute 'get' (the run without a task record).
    """
    got = _by_run(_main(tmp_path)["runs"], "n_numbers", "n_tool", "n_typed", "n_weak", "n_none", "n_in_prompt")
    assert got == {UNKNOWN: ("2", "1", "0", "0", "1", "0"), BATCH: ("2", "2", "0", "0", "0", "0"),
                   CROSSOVER: ("3", "0", "1", "0", "2", "2"), NUMERICAL: ("3", "2", "0", "1", "0", "0")}


def test_both_tables_carry_the_fields_of_the_run(tmp_path):
    """`runs.csv` and every row of `numbers.csv` name the run's task, class and verdict; `runs.csv` also its effort.
    The run of an unknown task has an empty class and verdict. The `runs.csv` tuples are (model, condition, effort,
    task_id, class, correct).

    Observed red against mutant provenance.x_main__mutmut_34 (key "XXtask_idXX"): AssertionError: crossover
    ('m', 'B', 'medium', '', 'crossover', 'False') != ('m', 'B', 'medium', 'P-crossover-01', 'crossover', 'False').
    Observed red against mutant provenance.x_main__mutmut_35 (key "TASK_ID"): AssertionError: unknown task
    ('m', 'B', 'high', '', '', '') != ('m', 'B', 'high', 'Z-unknown-01', '', '').
    Observed red against mutant provenance.x_main__mutmut_36 (key "XXclassXX"): AssertionError: batch
    ('m', 'B', 'medium', 'P-batch-01', '', 'False') != ('m', 'B', 'medium', 'P-batch-01', 'batch', 'False').
    Observed red against mutant provenance.x_main__mutmut_37 (key "CLASS"): AssertionError: batch
    ('m', 'B', 'medium', 'P-batch-01', '', 'False') != ('m', 'B', 'medium', 'P-batch-01', 'batch', 'False').
    Observed red against mutant provenance.x_main__mutmut_69 (key "XXeffortXX"): AssertionError: crossover
    ('m', 'B', '', 'P-crossover-01', 'crossover', 'False') != ('m', 'B', 'medium', 'P-crossover-01', ...).
    Observed red against mutant provenance.x_main__mutmut_70 (key "EFFORT"): AssertionError: numerical
    ('m', 'B', '', 'P-numerical-01', 'numerical', 'True') != ('m', 'B', 'medium', 'P-numerical-01', ...).
    Observed red against mutant provenance.x_main__mutmut_60 ((run.task and {})): AttributeError: 'NoneType' object
    has no attribute 'get'.
    """
    written = _main(tmp_path)
    assert _by_run(written["runs"], "model", "condition", "effort", "task_id", "class", "correct") == {
        UNKNOWN: ("m", "B", "high", "Z-unknown-01", "", ""),
        BATCH: ("m", "B", "medium", "P-batch-01", "batch", "False"),
        CROSSOVER: ("m", "B", "medium", "P-crossover-01", "crossover", "False"),
        NUMERICAL: ("m", "B", "medium", "P-numerical-01", "numerical", "True")}
    assert [(n["run_id"], n["task_id"], n["class"], n["correct"], n["path"]) for n in written["numbers"]] == [
        (UNKNOWN, "Z-unknown-01", "", "", "Dq"), (UNKNOWN, "Z-unknown-01", "", "", "B"),
        (BATCH, "P-batch-01", "batch", "False", "values[0].Dq"), (BATCH, "P-batch-01", "batch", "False", "B"),
        (CROSSOVER, "P-crossover-01", "crossover", "False", "Dq"),
        (CROSSOVER, "P-crossover-01", "crossover", "False", "B"),
        (CROSSOVER, "P-crossover-01", "crossover", "False", "C"),
        (NUMERICAL, "P-numerical-01", "numerical", "True", "Dq"),
        (NUMERICAL, "P-numerical-01", "numerical", "True", "B"),
        (NUMERICAL, "P-numerical-01", "numerical", "True", "C")]


def test_n_traced_is_counted_for_the_fit_schema_only(tmp_path):
    """`n_traced` counts the traced Dq, B and C of a run whose task has the fit schema; a run without a task record
    counts as fit schema. The batch run is 0 although its top-level `B` is traced.

    Observed red against mutant provenance.x_main__mutmut_56 (.get(None, "fit")): AssertionError: batch ('1',) !=
    ('0',).
    Observed red against mutant provenance.x_main__mutmut_57 (.get("answer_schema", None)): AssertionError: unknown
    task ('0',) != ('1',).
    Observed red against mutant provenance.x_main__mutmut_59 (.get("answer_schema", )): AssertionError: unknown task
    ('0',) != ('1',).
    Observed red against mutant provenance.x_main__mutmut_60 ((run.task and {})): AttributeError: 'NoneType' object
    has no attribute 'get'.
    Observed red against mutant provenance.x_main__mutmut_61 (key "XXanswer_schemaXX"): AssertionError: batch
    ('1',) != ('0',).
    Observed red against mutant provenance.x_main__mutmut_62 (key "ANSWER_SCHEMA"): AssertionError: batch ('1',) !=
    ('0',).
    Observed red against mutant provenance.x_main__mutmut_63 (default "XXfitXX"): AssertionError: unknown task
    ('0',) != ('1',).
    Observed red against mutant provenance.x_main__mutmut_64 (default "FIT"): AssertionError: unknown task ('0',) !=
    ('1',).
    Observed red against mutant provenance.x_main__mutmut_97 (if fit_schema or True): AssertionError: batch ('1',)
    != ('0',).
    Observed red against mutant provenance.x_main__mutmut_103 (else 1): AssertionError: batch ('1',) != ('0',).
    """
    assert _by_run(_main(tmp_path)["runs"], "n_traced") == {UNKNOWN: ("1",), BATCH: ("0",), CROSSOVER: ("1",),
                                                           NUMERICAL: ("3",)}


def test_by_group_counts_the_fit_schema_runs_only(tmp_path):
    """`by_group.csv` holds the runs of the fit schema, the run without a task record included, and leaves the batch
    run out. The tuples are (parameter, origin, n_runs, n_correct, n_wrong).

    Observed red against mutant provenance.x_main__mutmut_56 (.get(None, "fit")): AssertionError: At index 1 diff:
    ('B', 'tool', '2', '1', '1') != ('B', 'tool', '1', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_57 (.get("answer_schema", None)): AssertionError: At index
    0 diff: ('B', 'none', '1', '0', '1') != ('B', 'none', '2', '0', '2').
    Observed red against mutant provenance.x_main__mutmut_59 (.get("answer_schema", )): AssertionError: At index 0
    diff: ('B', 'none', '1', '0', '1') != ('B', 'none', '2', '0', '2').
    Observed red against mutant provenance.x_main__mutmut_60 ((run.task and {})): AttributeError: 'NoneType' object
    has no attribute 'get'.
    Observed red against mutant provenance.x_main__mutmut_61 (key "XXanswer_schemaXX"): AssertionError: At index 1
    diff: ('B', 'tool', '2', '1', '1') != ('B', 'tool', '1', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_62 (key "ANSWER_SCHEMA"): AssertionError: At index 1 diff:
    ('B', 'tool', '2', '1', '1') != ('B', 'tool', '1', '1', '0').
    Observed red against mutant provenance.x_main__mutmut_63 (default "XXfitXX"): AssertionError: At index 0 diff:
    ('B', 'none', '1', '0', '1') != ('B', 'none', '2', '0', '2').
    Observed red against mutant provenance.x_main__mutmut_64 (default "FIT"): AssertionError: At index 0 diff:
    ('B', 'none', '1', '0', '1') != ('B', 'none', '2', '0', '2').
    """
    got = [(g["parameter"], g["origin"], g["n_runs"], g["n_correct"], g["n_wrong"])
           for g in _main(tmp_path)["by_group"]]
    assert got == [("B", "none", "2", "0", "2"), ("B", "tool", "1", "1", "0"), ("C", "none", "1", "0", "1"),
                   ("C", "null", "1", "0", "1"), ("C", "weak", "1", "1", "0"), ("Dq", "tool", "2", "1", "1"),
                   ("Dq", "typed", "1", "0", "1")]


def test_the_score_columns_copy_scores_csv_or_stay_empty(tmp_path):
    """`n_traced_scores` and `n_reported_scores` copy the run's row of `scores.csv`; a run without such a row (and
    without a task record to score it) leaves both empty.

    Observed red against mutant provenance.x_main__mutmut_112 (n_traced default "XXXX"): AssertionError: unknown task
    ('XXXX', '') != ('', '').
    Observed red against mutant provenance.x_main__mutmut_113 (key "XXn_reported_scoresXX"): AssertionError:
    numerical ('2', '') != ('2', '3').
    Observed red against mutant provenance.x_main__mutmut_114 (key "N_REPORTED_SCORES"): AssertionError: batch
    ('5', '') != ('5', '4').
    Observed red against mutant provenance.x_main__mutmut_115 (.get(None, "")): AssertionError: batch ('5', '') !=
    ('5', '4').
    Observed red against mutant provenance.x_main__mutmut_117 (.get("")): AssertionError: batch ('5', '') !=
    ('5', '4').
    Observed red against mutant provenance.x_main__mutmut_119 (.get("XXn_reportedXX", "")): AssertionError: batch
    ('5', '') != ('5', '4').
    Observed red against mutant provenance.x_main__mutmut_120 (.get("N_REPORTED", "")): AssertionError: crossover
    ('0', '') != ('0', '1').
    Observed red against mutant provenance.x_main__mutmut_121 (n_reported default "XXXX"): AssertionError: unknown
    task ('', 'XXXX') != ('', '').
    Observed red against mutant provenance.x_main__mutmut_60 ((run.task and {})): AttributeError: 'NoneType' object
    has no attribute 'get'.
    """
    assert _by_run(_main(tmp_path)["runs"], "n_traced_scores", "n_reported_scores") == {
        UNKNOWN: ("", ""), BATCH: ("5", "4"), CROSSOVER: ("0", "1"), NUMERICAL: ("2", "3")}


def test_the_usage_names_the_command(tmp_path, capsys, monkeypatch):
    """A refused call prints the usage under the name of the command. Colour is switched off, as argparse of Python
    3.14 colours the usage when FORCE_COLOR or PYTHON_COLORS asks for it.

    Observed red against mutant provenance.x_main__mutmut_2 (prog None): AssertionError: usage: pytest [-h] --runs
    RUNS --out OUT [--split {pilot,confirmatory}].
    Observed red against mutant provenance.x_main__mutmut_8 (prog "XXtsbench analyze provenanceXX"): AssertionError:
    usage: XXtsbench analyze provenanceXX [-h] --runs RUNS --out OUT.
    Observed red against mutant provenance.x_main__mutmut_9 (prog "TSBENCH ANALYZE PROVENANCE"): AssertionError:
    usage: TSBENCH ANALYZE PROVENANCE [-h] --runs RUNS --out OUT.
    """
    monkeypatch.setenv("PYTHON_COLORS", "0")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    with pytest.raises(SystemExit) as stop:
        provenance.main(["--runs", str(tmp_path / "missing"), "--out", str(tmp_path / "out")])
    usage = capsys.readouterr().err.splitlines()[0]
    assert stop.value.code == 2
    assert usage.startswith("usage: tsbench analyze provenance "), usage


def test_a_fitted_match_wins_over_a_later_echoed_default():
    """The answer equals a value one fit determined and a later call echoed as its default: it is `copied` with the
    source `fitted`, which is tool credit, in either call order.

    Observed red against mutant provenance.x__fit_relation__mutmut_36 (the fitted match no longer wins, matched[-1]
    always): AssertionError: At index 0 diff: 'copied_default' != 'copied'.
    """
    fitted = [{"B": 700.0, "sources": {"B": "fitted"}}, {"B": 700.0, "sources": {"B": "default"}}]
    assert provenance._fit_relation("B", 700.0, fitted) == ("copied", 700.0, 0.0, "fitted")
    assert provenance._fit_relation("B", 700.0, fitted[::-1]) == ("copied", 700.0, 0.0, "fitted")


def test_a_source_the_table_does_not_name_keeps_its_name():
    """A copied value whose fit source is not `default`, `given` or `undetermined` is `tool_<source>`, no tool
    credit and never empty.

    Observed red against mutant provenance.x_origin__mutmut_19 (default None): AssertionError: assert None ==
    'tool_estimated'.
    Observed red against mutant provenance.x_origin__mutmut_21 (no default): AssertionError: assert None ==
    'tool_estimated'.
    Observed red against mutant provenance.x_origin__mutmut_27 (default prefix "XXtool_XX"): AssertionError: assert
    'XXtool_XXestimated' == 'tool_estimated'.
    Observed red against mutant provenance.x_origin__mutmut_28 (default prefix "TOOL_"): AssertionError: assert
    'TOOL_estimated' == 'tool_estimated'.
    Observed red against mutant provenance.x_origin__mutmut_30 (default uses removesuffix): AssertionError: assert
    'tool_copied_estimated' == 'tool_estimated'.
    Observed red against mutant provenance.x_origin__mutmut_31 (default removes "XXcopied_XX"): AssertionError:
    assert 'tool_copied_estimated' == 'tool_estimated'.
    Observed red against mutant provenance.x_origin__mutmut_32 (default removes "COPIED_"): AssertionError: assert
    'tool_copied_estimated' == 'tool_estimated'.
    """
    relation = provenance._fit_relation("C", 4133.0, [{"C": 4133.0, "sources": {"C": "estimated"}}])
    assert relation == ("copied_estimated", 4133.0, 0.0, "estimated")
    assert provenance.origin({"source": "tool", "fit_relation": relation[0]}) == "tool_estimated"
