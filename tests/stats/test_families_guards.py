"""The guards of the Study 2 analysis (tsbench.stats.families.prepare and main): model ids, duplicates, complete k
layers, k 3, the pilot label and the exit status.

Red before the fix (commit 9f7b52f, the family without guards):
- dated ids: `analyse` on rows whose Claude ids end in -20261001 returned a primary family with no model whose five
  tests claimed 41, 41, 17, 14 and 10 tasks with an undefined mean ("RuntimeWarning: Mean of empty slice");
- an unknown Claude id was silently treated as no model at all: "Failed: DID NOT RAISE AnalysisError", and `main`
  exited 0 ("AssertionError: assert 0 == 2");
- k 1 data, a missing run and a run listed twice with two verdicts were analysed without a word (no AnalysisError);
- AttributeError: module 'tsbench.stats.families' has no attribute 'prepare' / 'model_alias'.
"""
from __future__ import annotations

import csv
import json

import pytest
from test_families import CLAUDE, FAST, TASKS, rows_for

from tsbench.stats import families as F

COMPLETE = rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 1, "C": 3}[c])


def test_dated_ids_are_mapped_to_their_aliases_and_reported():
    rows = [{**r, "model": r["model"] + "-20261001"} for r in COMPLETE]
    out = F.analyse(rows, TASKS, **FAST)
    assert out["families"]["claude"]["models"] == list(CLAUDE)
    assert out["families"]["claude"]["tests"][0]["n_tasks"] == 41
    assert out["data"]["model_ids"] == {m + "-20261001": m for m in CLAUDE}


def test_an_unknown_claude_id_is_an_error():
    rows = [{**r, "model": "claude-opus-5-6"} if r["model"] == "claude-opus-5-5" else r for r in COMPLETE]
    with pytest.raises(F.AnalysisError, match="unknown Claude model id 'claude-opus-5-6'"):
        F.analyse(rows, TASKS, **FAST)


def test_a_primary_family_without_all_three_claude_models_is_an_error():
    rows = [r for r in COMPLETE if r["model"] != "claude-sonnet-5-5"]
    with pytest.raises(F.AnalysisError, match="needs the models"):
        F.analyse(rows, TASKS, **FAST)


def test_k_below_three_needs_the_pilot_flag_and_the_output_says_pilot():
    rows = rows_for(TASKS, lambda m, c, t: 1, k=1)
    with pytest.raises(F.AnalysisError, match="below the preregistered 3"):
        F.analyse(rows, TASKS, k=1, **FAST)
    out = F.analyse(rows, TASKS, k=1, pilot=True, **FAST)
    assert out["pilot"] and out["label"].startswith("PILOT DATA")


def test_a_missing_run_is_an_error_unless_accepted_and_then_listed():
    rows = [r for r in COMPLETE if not (r["model"] == "claude-haiku-5-5" and r["condition"] == "B"
                                        and r["task_id"] == "t05" and r["k_index"] == "3")]
    with pytest.raises(F.AnalysisError, match="incomplete k layers.*claude-haiku-5-5/B 1"):
        F.analyse(rows, TASKS, **FAST)
    out = F.analyse(rows, TASKS, accept_missing=True, **FAST)
    assert out["data"]["missing_runs"] == {"claude-haiku-5-5/B": 1}
    assert out["data"]["k_layers"]["claude"] == 2


def test_a_task_of_the_split_without_any_run_is_missing_too():
    rows = [r for r in COMPLETE if r["task_id"] != "t40"]
    with pytest.raises(F.AnalysisError, match="incomplete k layers"):
        F.analyse(rows, TASKS, **FAST)


def test_runs_beyond_k_are_left_out_and_counted():
    extra = [{**r, "k_index": "4", "correct": "False"} for r in COMPLETE
             if r["condition"] == "C" and r["k_index"] == "1"]
    out = F.analyse(COMPLETE + extra, TASKS, **FAST)
    assert out["data"]["runs_beyond_k"] == len(extra)
    assert out["families"]["claude"]["tests"][0]["mean_diff"] == pytest.approx(1.0)


def test_a_repeated_run_counts_once_and_conflicting_verdicts_are_an_error():
    out = F.analyse(COMPLETE + COMPLETE[:10], TASKS, **FAST)
    assert out["data"]["duplicates_dropped"] == 10
    assert out["families"]["claude"]["tests"][0]["mean_diff"] == pytest.approx(1.0)
    flipped = [{**COMPLETE[0], "correct": str(COMPLETE[0]["correct"] != "True")}]
    with pytest.raises(F.AnalysisError, match="appears twice with different verdicts"):
        F.analyse(COMPLETE + flipped, TASKS, **FAST)


def write(path, rows):
    cols = list(rows[0])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def test_main_exits_2_on_a_guard_and_1_without_any_test(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("tsbench.tasks.load", lambda split, version: [{"id": t, "class": c} for t, c in TASKS.items()])
    f = tmp_path / "scores.csv"
    write(f, [{**r, "model": "claude-x-1"} for r in COMPLETE])
    assert F.main(["--scores", str(f), "--split", "confirmatory"]) == 2
    assert "unknown Claude model id" in capsys.readouterr().err
    write(f, [{**r, "task_id": "elsewhere"} for r in COMPLETE])
    assert F.main(["--scores", str(f), "--split", "confirmatory"]) == 2
    with pytest.raises(SystemExit):
        F.main(["--scores", str(f), "--split", "pilot"])  # the pilot split needs --pilot


def test_main_writes_a_pilot_labelled_file_with_the_environment(tmp_path, monkeypatch):
    monkeypatch.setattr("tsbench.tasks.load", lambda split, version: [{"id": t, "class": c} for t, c in TASKS.items()])
    f = tmp_path / "scores.csv"
    write(f, rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 0, "C": 1}[c], k=1))
    assert F.main(["--scores", str(f), "--split", "pilot", "--pilot", "--k", "1", "--out", str(tmp_path)]) == 0
    data = json.loads((tmp_path / "families.json").read_text(encoding="utf-8"))
    assert data["pilot"] is True and data["label"].startswith("PILOT DATA")
    assert set(data["environment"]) == {"python", "numpy", "scipy"}
    assert [t["id"] for t in data["families"]["claude"]["tests"]] == ["H1", "H2", "H3a", "H3b", "H3c"]
    assert (tmp_path / "families.csv").read_text(encoding="utf-8").startswith("analysis,family,id")


def test_pilot_selects_the_pilot_split_and_k_1_unless_given(tmp_path, monkeypatch):
    """`--pilot` alone analyses the pilot split at k 1; `--split` and `--k` still override it.

    Red before the fix: AssertionError: assert 2 == 0 (`--pilot` alone analysed the confirmatory split at k 3)."""
    seen = []
    monkeypatch.setattr("tsbench.tasks.load",
                        lambda split, version: seen.append(split) or [{"id": t, "class": c} for t, c in TASKS.items()])
    got = []
    orig = F.analyse
    monkeypatch.setattr(F, "analyse", lambda rows, tc, effort, k, **kw: got.append(k) or orig(rows, tc, effort, k,
                                                                                               **kw))
    f = tmp_path / "scores.csv"
    write(f, rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 0, "C": 1}[c], k=1))
    assert F.main(["--scores", str(f), "--pilot"]) == 0
    assert seen == ["pilot"] and got == [1]
    write(f, rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 0, "C": 1}[c], k=2))
    assert F.main(["--scores", str(f), "--pilot", "--split", "confirmatory", "--k", "2"]) == 0
    assert seen[-1] == "confirmatory" and got[-1] == 2
    assert F.parse_args(["--scores", "x"]).split == "confirmatory" and F.parse_args(["--scores", "x"]).k == 3


def test_scores_with_no_task_of_the_split_name_no_missing_model(capsys, tmp_path, monkeypatch):
    """Scores of another split hold no run of a task of this one: the message says so and names no model as missing.

    Red before the fix: AssertionError: assert ('no run of a task of the split' in 'the primary family needs the
    models claude-haiku-5-5, claude-sonnet-5-5, claude-opus-5-5; the scores hold no run of a task of the split' and
    '--split' in ...)."""
    with pytest.raises(F.AnalysisError) as e:
        F.analyse([{**r, "task_id": "elsewhere"} for r in COMPLETE], TASKS, **FAST)
    msg = str(e.value)
    assert "no run of a task of the split" in msg and "--split" in msg
    assert not any(m in msg for m in CLAUDE) and "needs the models" not in msg


OPEN = ("qwen3.6-35b-a3b", "gemma-4-31b-it", "deepseek-v4.1-flash-1017")


def _models_named(out) -> set:
    """Every model id anywhere in the analysis output."""
    found = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(k)
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif isinstance(x, str) and (x in CLAUDE or x in OPEN):
            found.add(x)
    walk(out)
    return found


def test_open_only_scores_give_only_the_open_family_and_no_claude_output():
    """Scores of the open-weight run set alone are analysed as the open-weight family alone, H1 -> H2 -> H3.

    Red before the fix: AssertionError: assert ['claude', 'open'] == ['open'] (an empty Claude family was tested on NaN
    differences: H1 mean None, p 1e-05, exit 0)."""
    rows = rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 1, "C": 3}[c], OPEN)
    out = F.analyse(rows, TASKS, **FAST)
    assert list(out["families"]) == ["open"] and list(out["sensitivity"]) == ["open"]
    assert [t["id"] for t in out["families"]["open"]["tests"]] == ["H1", "H2", "H3a", "H3b", "H3c"]
    assert all(t["status"] == "supported" for t in out["families"]["open"]["tests"])
    assert not _models_named(out) & set(CLAUDE)
    assert all(r["family"] in ("open", "") for r in F.table(out))


def test_claude_only_scores_give_only_the_claude_family():
    """Red before the fix: none for this case (it already held); kept with the other two so the three cases of the
    family rule are tested together."""
    out = F.analyse(COMPLETE, TASKS, **FAST)
    assert list(out["families"]) == ["claude"] and list(out["sensitivity"]) == ["claude"]
    assert not _models_named(out) & set(OPEN)


def test_both_run_sets_give_two_families_each_gated_on_its_own():
    """The Claude family passes H1 and H2; the open-weight family fails H1, so its H2 and H3 are not reached. Neither
    gate reads the other family.

    Red before the fix: none (this case already held); kept with the other two cases of the family rule."""
    rows = COMPLETE + rows_for(TASKS, lambda m, c, t: 1, OPEN)
    out = F.analyse(rows, TASKS, **FAST)
    assert list(out["families"]) == ["claude", "open"]
    assert out["families"]["open"]["models"] == sorted(OPEN)
    claude, open_ = by_status(out, "claude"), by_status(out, "open")
    assert claude["H1"] == claude["H2"] == "supported"
    assert open_["H1"] == "not supported" and open_["H2"] == open_["H3a"] == "not reached"


def by_status(out, family):
    return {t["id"]: t["status"] for t in out["families"][family]["tests"]}


def test_an_incomplete_or_unknown_open_weight_family_is_an_error():
    """Red before the fix: Failed: DID NOT RAISE <class 'tsbench.stats.families.AnalysisError'> (two of the three
    open-weight models, or an unknown model id, were analysed as an open-weight family)."""
    rows = rows_for(TASKS, lambda m, c, t: 1, OPEN[:2])
    with pytest.raises(F.AnalysisError, match="open-weight family needs the models"):
        F.analyse(rows, TASKS, **FAST)
    rows = COMPLETE + rows_for(TASKS, lambda m, c, t: 1, ("llama-9",))
    with pytest.raises(F.AnalysisError, match="unknown model id 'llama-9'"):
        F.analyse(rows, TASKS, **FAST)


def test_a_nan_difference_is_never_tested():
    """Red before the fix: Failed: DID NOT RAISE <class 'tsbench.stats.families.AnalysisError'> (`pooled` over no
    model gave d_t = NaN for every task and p = 1e-05)."""
    with pytest.raises(F.AnalysisError, match="not a number"):
        F.pooled({}, [], ["t00"], "A", **FAST)


def test_main_exits_2_for_open_only_scores_with_a_model_missing(tmp_path, monkeypatch, capsys):
    """Red before the fix: AssertionError: assert 0 == 2."""
    monkeypatch.setattr("tsbench.tasks.load", lambda split, version: [{"id": t, "class": c} for t, c in TASKS.items()])
    f = tmp_path / "scores.csv"
    write(f, rows_for(TASKS, lambda m, c, t: 1, OPEN[1:]))
    assert F.main(["--scores", str(f), "--split", "confirmatory"]) == 2
    assert "open-weight family needs the models" in capsys.readouterr().err
