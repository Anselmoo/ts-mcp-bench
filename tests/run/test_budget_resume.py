"""`--budget-usd` against the plan's budget: a confirmatory run (first invocation or `--resume`) may not raise the
budget of its sealed plan, and every invocation whose budget differs from the one before it (the plan's, for the
first) is recorded in the manifest (`budget_plan_usd`, `budget_changes`) and in the run set's README.

Red before the fix:
- a confirmatory `--budget-usd 20` (first invocation and `--resume`) on a sealed plan of USD 1.0 ran: "Failed: DID
  NOT RAISE SystemExit" (the manifest then said budget_usd 20.0 and nothing else); the same for a clear plan whose
  header budget was raised to 20 after sealing;
- a lowered confirmatory budget left no trace but the new value: "KeyError: 'budget_plan_usd'"; a raised pilot
  budget on resume: "KeyError: 'budget_changes'".
"""
from __future__ import annotations

import csv
import json
import pathlib

import pytest

from tsbench import plan as P
from tsbench.run import runner
from tsbench.tasks import load

HAIKU = "claude-haiku-5-5"


def _samples(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True)
    with open(path / "scores.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "condition", "class", "subtype", "cost_usd", "wall_time_s"])
        w.writerow([HAIKU, "A", "closed_form", "", 0.1, 10.0])
    return path


def _confirmatory(tmp_path) -> list[str]:
    """A sealed confirmatory plan of one run with a budget of USD 1.0, and the argv that runs it."""
    tasks = [dict(t, split="confirmatory") for t in load("pilot")[:2]]
    plan = P.build_plan(tasks, {"split": "confirmatory", "models": [HAIKU], "conditions": ["A"],
                                "efforts": ["medium"], "k": 1, "budget_usd": 1.0, "limit": 2})
    plan.header["preregistration_doi"] = "10.1234/x"
    clear = tmp_path / "clear" / "plan.jsonl"
    P.write_plan(plan, clear, markdown=False)
    deposit = tmp_path / "deposit" / P.SEALED_NAME
    deposit.parent.mkdir()
    P.write_sealed(plan, deposit)
    return ["--plan", str(clear), "--out", str(tmp_path / "conf"), "--dry-run", "--i-have-preregistered",
            "10.1234/x", "--sealed-plan", str(deposit), "--cost-samples", str(_samples(tmp_path / "pilot"))]


def _manifest(out: pathlib.Path) -> dict:
    return json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("resume", [False, True])
def test_a_confirmatory_run_may_not_raise_the_budget_of_its_sealed_plan(tmp_path, capsys, resume):
    argv = _confirmatory(tmp_path)
    if resume:
        assert runner.main(argv) == 0
        before = (tmp_path / "conf" / "MANIFEST.json").read_text(encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        runner.main([*argv, "--budget-usd", "20", *(["--resume"] if resume else [])])
    assert e.value.code == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "runner: --budget-usd 20.0 exceeds the budget of the sealed plan (USD 1.0); a confirmatory run, also on "
        "--resume, may lower it but not raise it")
    if resume:  # refused before anything is written
        assert (tmp_path / "conf" / "MANIFEST.json").read_text(encoding="utf-8") == before
    else:
        assert not (tmp_path / "conf").exists()


def test_a_lowered_confirmatory_budget_on_resume_is_recorded(tmp_path):
    argv = _confirmatory(tmp_path)
    assert runner.main(argv) == 0
    m = _manifest(tmp_path / "conf")
    assert m["budget_usd"] == 1.0 and m["budget_plan_usd"] == 1.0 and m["budget_changes"] == []
    assert runner.main([*argv, "--resume", "--budget-usd", "0.5"]) == 0
    m = _manifest(tmp_path / "conf")
    assert m["budget_usd"] == 0.5 and m["budget_plan_usd"] == 1.0
    [change] = m["budget_changes"]
    assert (change["from_usd"], change["to_usd"], change["resume"]) == (1.0, 0.5, True) and change["at_utc"]
    readme = (tmp_path / "conf" / "README.md").read_text(encoding="utf-8")
    assert "- budget of the plan: USD 1.0; this invocation: USD 0.5" in readme
    assert f"- budget changed on --resume ({change['at_utc']}): USD 1.0 -> USD 0.5" in readme
    # a further --resume with the same budget adds nothing; the earlier change is kept
    assert runner.main([*argv, "--resume", "--budget-usd", "0.5"]) == 0
    assert _manifest(tmp_path / "conf")["budget_changes"] == [change]


def test_a_raised_pilot_budget_on_resume_is_allowed_and_recorded(tmp_path):
    out = tmp_path / "runs"
    base = ["--split", "pilot", "--models", HAIKU, "--conditions", "A", "--effort", "medium", "--k", "1",
            "--out", str(out), "--dry-run", "--limit", "1"]
    assert runner.main([*base, "--budget-usd", "1"]) == 0
    assert _manifest(out)["budget_changes"] == []
    assert runner.main([*base, "--budget-usd", "5", "--resume"]) == 0
    m = _manifest(out)
    # the resume keeps the plan file of the first invocation (same plan_id), and with it its budget
    assert m["budget_usd"] == 5.0 and m["budget_plan_usd"] == 1.0
    assert [(c["from_usd"], c["to_usd"], c["resume"]) for c in m["budget_changes"]] == [(1.0, 5.0, True)]
    readme = (out / "README.md").read_text(encoding="utf-8")
    assert "- budget of the plan: USD 1.0; this invocation: USD 5.0" in readme
    assert "budget changed on --resume" in readme


def test_the_clear_plan_header_may_not_raise_the_sealed_budget_either(tmp_path, capsys):
    """The plan_id covers the run records only, so a clear plan whose header budget was raised after sealing still
    matches the sealed header; without --budget-usd its budget would be used."""
    argv = _confirmatory(tmp_path)
    clear = pathlib.Path(argv[argv.index("--plan") + 1])
    lines = clear.read_text(encoding="utf-8").splitlines()
    header = json.loads(lines[0])
    header["budget_usd_total"] = 20.0
    clear.write_text("\n".join([json.dumps(header), *lines[1:]]) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        runner.main(argv)
    assert e.value.code == 2
    assert "--budget-usd 20.0 exceeds the budget of the sealed plan (USD 1.0)" in capsys.readouterr().err
