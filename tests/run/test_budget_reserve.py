"""The reserve of the budget guard before the first block of a model: costs measured in earlier run sets
(`--cost-samples`, the pilot and calibration run sets that `tsbench plan estimate` reads), and the refusal of a
confirmatory run that has no such source.

Red before the fix:
- `run_cost_p90` took no earlier samples: "TypeError: run_cost_p90() takes 3 positional arguments but 4 were given";
- `tsbench run` knew no `--cost-samples`: "SystemExit: 2" with "unrecognized arguments: --cost-samples", and without it
  the first block of a model reserved 0, so a run set with a budget of USD 1.0 started a block whose runs had cost
  USD 2.0 each in the pilot;
- a confirmatory run without a reserve source started: "Failed: DID NOT RAISE <class 'SystemExit'>".
"""
from __future__ import annotations

import csv
import json
import pathlib

import pytest

from tsbench import plan as P
from tsbench.run import runner
from tsbench.tasks import load

HAIKU, OPUS = "claude-haiku-5-5", "claude-opus-5-5"


def scores_dir(path: pathlib.Path, rows) -> pathlib.Path:
    """A run set folder with a scores.csv of (model, condition, class, cost_usd) rows."""
    path.mkdir(parents=True)
    with open(path / "scores.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "condition", "class", "subtype", "cost_usd", "wall_time_s"])
        for model, cond, cls, cost in rows:
            w.writerow([model, cond, cls, "", cost, 10.0])
    return path


def test_earlier_samples_give_the_first_block_of_a_model_its_p90():
    prior = {(HAIKU, "A"): [1.0, 2.0, 3.0, 4.0, 5.0], (HAIKU, "B"): [10.0]}
    assert runner.run_cost_p90({}, HAIKU, "A", prior) == pytest.approx(4.6)
    assert runner.run_cost_p90({}, HAIKU, "C", prior) == pytest.approx(runner.p90([1.0, 2.0, 3.0, 4.0, 5.0, 10.0]))
    assert runner.run_cost_p90({}, OPUS, "A", prior) == 0.0  # no sample of the model anywhere
    # booked and earlier samples of the same model x condition: the larger p90 is reserved
    assert runner.run_cost_p90({(HAIKU, "A"): [0.5]}, HAIKU, "A", prior) == pytest.approx(4.6)
    assert runner.run_cost_p90({(HAIKU, "A"): [9.0]}, HAIKU, "A", prior) == pytest.approx(9.0)
    # without earlier samples nothing changes
    assert runner.run_cost_p90({(HAIKU, "A"): [1.0, 3.0]}, HAIKU, "A") == pytest.approx(2.8)
    block = [{"model": HAIKU, "condition": "A"}, {"model": HAIKU, "condition": "B"}]
    assert runner.block_reserve_usd(block, {}, prior) == pytest.approx(14.6)


def test_read_cost_samples_uses_the_rule_of_plan_estimate(tmp_path, capsys):
    """The folders are pooled per model x condition, as in `tsbench plan estimate`; rows without a cost are
    skipped."""
    a = scores_dir(tmp_path / "pilot", [(HAIKU, "A", "K1_anchor", 1.0), (HAIKU, "B", "K1_anchor", 2.0),
                                        (HAIKU, "B", "K1_anchor", "")])
    b = scores_dir(tmp_path / "calibration", [(HAIKU, "B", "K2_literature", 5.0)])
    assert runner.read_cost_samples([a, b]) == {(HAIKU, "A"): [1.0], (HAIKU, "B"): [2.0, 5.0]}
    with pytest.raises(runner.Abort):
        runner.read_cost_samples([tmp_path / "nowhere"])
    assert capsys.readouterr().err == f"runner: {tmp_path / 'nowhere' / 'scores.csv'} not found\n"


def test_the_first_block_reserves_the_p90_of_the_earlier_runs(tmp_path, monkeypatch, capsys):
    """Each pilot run of the model x condition cost USD 2.0, so the first block reserves 2.0 > 1.0 and never starts,
    although this run set has booked nothing yet."""
    monkeypatch.setenv("FAKE_COST_USD", "0.3")
    samples = scores_dir(tmp_path / "pilot", [(HAIKU, "A", "closed_form", 2.0)] * 3)
    out = tmp_path / "runs"
    rc = runner.main(["--split", "pilot", "--models", HAIKU, "--conditions", "A", "--effort", "medium", "--k", "1",
                      "--budget-usd", "1.0", "--out", str(out), "--dry-run", "--limit", "2",
                      "--cost-samples", str(samples)])
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    first = runner.run_id_of(HAIKU, "A", "medium", load("pilot")[0]["id"], 1)
    assert rc == runner.EX_TEMPFAIL and m["counts"]["done"] == 0 and m["counts"]["not_run_budget"] == 2
    assert m["budget_stop"] == {"run_id": first, "spent_usd": 0.0, "reserve_usd": 2.0, "budget_usd": 1.0}
    assert m["cost_samples"]["models_conditions"] == [[HAIKU, "A", 3]]
    assert (out / "inputs" / "cost_samples" / "scores.csv").is_file()
    assert '--cost-samples "$HERE/cost_samples"' in (out / "inputs" / "commands.sh").read_text(encoding="utf-8")


def _confirmatory(tmp_path, models=(HAIKU,)):
    tasks = [dict(t, split="confirmatory") for t in load("pilot")[:1]]
    plan = P.build_plan(tasks, {"split": "confirmatory", "models": list(models), "conditions": ["A"],
                                "efforts": ["medium"], "k": 1, "budget_usd": 1.0, "limit": 1})
    plan.header["preregistration_doi"] = "10.1234/x"
    clear = tmp_path / "clear" / "plan.jsonl"
    P.write_plan(plan, clear, markdown=False)
    deposit = tmp_path / "deposit" / P.SEALED_NAME
    deposit.parent.mkdir()
    P.write_sealed(plan, deposit)
    return ["--plan", str(clear), "--out", str(tmp_path / "conf"), "--dry-run", "--i-have-preregistered",
            "10.1234/x", "--sealed-plan", str(deposit)]


def test_a_confirmatory_run_without_a_reserve_source_is_refused(tmp_path, capsys):
    argv = _confirmatory(tmp_path)
    with pytest.raises(SystemExit) as e:
        runner.main(argv)
    assert e.value.code == 2
    assert capsys.readouterr().err.startswith("runner: a confirmatory run needs --cost-samples")
    assert not (tmp_path / "conf").exists()


def test_a_confirmatory_run_refuses_samples_without_a_model_of_the_plan(tmp_path, capsys):
    argv = _confirmatory(tmp_path, models=(HAIKU, OPUS))
    samples = scores_dir(tmp_path / "pilot", [(HAIKU, "A", "closed_form", 0.1)])
    with pytest.raises(SystemExit):
        runner.main([*argv, "--cost-samples", str(samples)])
    assert f"no cost sample of {OPUS}" in capsys.readouterr().err


def test_a_confirmatory_run_with_samples_runs(tmp_path):
    argv = _confirmatory(tmp_path)
    samples = scores_dir(tmp_path / "pilot", [(HAIKU, "A", "closed_form", 0.1)])
    assert runner.main([*argv, "--cost-samples", str(samples)]) == 0


def test_a_confirmatory_gateway_plan_needs_no_cost_samples_and_reserves_nothing(tmp_path, monkeypatch):
    """A gateway run books no USD and has no USD guard (methods.md), so its confirmatory plan starts without
    `--cost-samples`, and no block reserves anything.

    Red before the fix: tsbench.run.env.Abort: 2 with "runner: a confirmatory run needs --cost-samples (the pilot and
    calibration run sets whose scores.csv give each model x condition its p90 cost) ..." (the preregistered
    open-weight run could not start)."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    tasks = [dict(t, split="confirmatory") for t in load("pilot")[:1]]
    plan = P.build_plan(tasks, {"split": "confirmatory", "models": ["qwen3.6-35b-a3b"], "conditions": ["A"],
                                "efforts": ["medium"], "k": 1, "budget_usd": 1.0, "limit": 1, "gateway": True})
    plan.header["preregistration_doi"] = "10.1234/x"
    clear = tmp_path / "clear" / "plan.jsonl"
    P.write_plan(plan, clear, markdown=False)
    deposit = tmp_path / "deposit" / P.SEALED_NAME
    deposit.parent.mkdir()
    P.write_sealed(plan, deposit)
    out = tmp_path / "conf"
    assert runner.main(["--plan", str(clear), "--out", str(out), "--dry-run", "--i-have-preregistered", "10.1234/x",
                        "--sealed-plan", str(deposit)]) == 0
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert m["counts"]["done"] == 1 and m["budget_stop"] is None and m["total_cost_usd"] == 0.0
