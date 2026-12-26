"""Edges of the runner's cost booking for runs without a result event, and of the consecutive-stop rule, that the other
runner tests leave open.

Covered: `estimated_cost` (the estimate of a transcript at the model of its folder), `timed_out_cost`,
`transcript_status`, `unfinished_cost` and `paid_attempts_cost` (what an earlier invocation's runs cost, from the
sidecar or else from the estimate, never estimated through a gateway), and the part of `_run` that books those costs
into the run-set total and the budget guard on --resume.

Every expected cost comes from the pinned price table's Haiku and Opus input prices (0.1 and 4 USD per million
tokens), not from the code under test. Each test names the mutants it was seen to fail against (mutmut 3.8.1 names,
module prefix tsbench.run.runner omitted) with the observed failure.

Surviving mutants without a test, each equivalent:
x_timed_out_cost__mutmut_8, _10 and x_unfinished_cost__mutmut_34, _37 (the sidecar read with encoding None or
"UTF-8"): the same codec under the UTF-8 locale the runner requires; ruff's PLW1514 keeps the explicit encoding.
x_unfinished_cost__mutmut_30, _31 (`booked` initialised to None or 1.0): every path through the try block assigns
`booked` before it is read.
x__run__mutmut_391, _392 (`done_before[idx]` set to None or False): `_run` only tests `idx in done_before`, never the
value.
x__run__mutmut_1372, _1373, _1374 and _1379, _1380, _1381 (`failed_runs` / `answered_runs` set to 1, decremented or
raised by 2): both counters are only read for truth (`failed_runs and not answered_runs`), and each mutant keeps them
zero until the first such run and non-zero after it.
x__run__mutmut_1656, _1659, _1663 (`flush` of the api-error stop message None, False or left out) and
x__run__mutmut_1660, _1661 (the message's wording changed): output, not a decision; sys.stderr is line-buffered, and
the existing stop test checks the message's run count and the `--resume` hint, which both mutants keep.
"""
from __future__ import annotations

import json
import os
import pathlib

import pytest

from tsbench.run import runner

HAIKU, OPUS = "claude-haiku-5-5", "claude-opus-5-5"


def assistant(inp: int, *, model: str | None = None, mid: str = "m1") -> dict:
    msg = {"id": mid, "usage": {"input_tokens": inp, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
                                "output_tokens": 0}, "content": []}
    if model is not None:
        msg["model"] = model
    return {"type": "assistant", "message": msg}


def transcript(root: pathlib.Path, events: list, *, model: str = OPUS, name: str = "T-1-k1.jsonl") -> pathlib.Path:
    """A transcript at <root>/<model>/A/medium/<name>, one JSON event per line."""
    p = root / model / "A" / "medium" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    return p


def sidecar(tp: pathlib.Path, rec) -> pathlib.Path:
    p = runner.meta_path(tp)
    p.write_text(json.dumps(rec), encoding="utf-8")
    st = tp.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))  # newer than the transcript: it belongs to it
    return p


# 1000 Opus input tokens: 4 x 1000 / 1e6
OPUS_1000 = 0.004


# ------------------------------------------------------------------ estimated_cost
def test_a_transcript_is_estimated_at_the_model_of_its_folder(tmp_path):
    """The messages name no model: the folder's model Opus prices them.

    Observed red against mutant x_estimated_cost__mutmut_3 (model None): assert 0.0 == 0.004 ± 1.0e-12.
    """
    tp = transcript(tmp_path, [assistant(1000)])
    assert runner.estimated_cost(tp) == pytest.approx(OPUS_1000, abs=1e-12)


def test_a_transcript_of_a_model_outside_the_table_costs_zero(tmp_path):
    """A gateway model has no price: the estimate is 0, not an error.

    Observed red against mutant x_estimated_cost__mutmut_8 (`(est) or True`): TypeError: 'NoneType' object is not
    subscriptable.
    Observed red against mutant x_estimated_cost__mutmut_12 (1.0 without an estimate): assert 1.0 == 0.0.
    """
    tp = transcript(tmp_path, [assistant(1000)], model="gateway-model")
    assert runner.estimated_cost(tp) == 0.0


# ------------------------------------------------------------------ timed_out_cost / transcript_status
def test_a_timeout_whose_sidecar_booked_nothing_costs_its_estimate_by_default(tmp_path):
    """A timeout of an older run set: the sidecar says timed_out and booked 0, without `cost_estimated`. Without an
    `estimate` argument its cost is the estimate of the transcript, and the run is done.

    Observed red against mutant x_timed_out_cost__mutmut_1 (`estimate=False` by default): assert 0.0 == 0.004 ±
    1.0e-12.
    """
    tp = transcript(tmp_path, [assistant(1000)])
    sidecar(tp, {"timed_out": True, "cost_usd": 0.0})
    assert runner.timed_out_cost(tp) == pytest.approx(OPUS_1000, abs=1e-12)
    done, cost = runner.transcript_status(tp)
    assert done is True and cost == pytest.approx(OPUS_1000, abs=1e-12)
    assert runner.timed_out_cost(tp, estimate=False) == 0.0


def test_a_sidecar_written_in_the_same_instant_as_its_transcript_belongs_to_it(tmp_path):
    """Equal modification times: the sidecar is not older than the transcript, so it counts.

    Observed red against mutant x_timed_out_cost__mutmut_4 (`<=`): assert None == 0.5.
    """
    tp = transcript(tmp_path, [assistant(1000)])
    p = sidecar(tp, {"timed_out": True, "cost_usd": 0.5})
    st = tp.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert runner.timed_out_cost(tp) == 0.5


def test_a_timeout_with_a_cost_that_is_no_number_is_estimated(tmp_path):
    """A sidecar `cost_usd` that is no number counts as nothing booked: the estimate is the cost.

    Observed red against mutant x_timed_out_cost__mutmut_25 (booked None): TypeError: '>' not supported between
    instances of 'NoneType' and 'int'.
    Observed red against mutant x_timed_out_cost__mutmut_26 (booked 1.0): assert 1.0 == 0.004 ± 1.0e-12.
    """
    tp = transcript(tmp_path, [assistant(1000)])
    sidecar(tp, {"timed_out": True, "cost_usd": "n/a"})
    assert runner.timed_out_cost(tp) == pytest.approx(OPUS_1000, abs=1e-12)


def test_a_timeout_keeps_what_its_sidecar_booked(tmp_path):
    """Booked 0.5 USD (a per-call cap): that is the cost, not the estimate. Booked 0 as an estimate
    (`cost_estimated`): that is the cost too, 0.

    Observed red against mutant x_timed_out_cost__mutmut_30 (`booked > 1`): assert 0.004 == 0.5.
    Observed red against mutants x_timed_out_cost__mutmut_31, x_timed_out_cost__mutmut_32,
    x_timed_out_cost__mutmut_33 (another key for cost_estimated): assert 0.004 == 0.0.
    """
    tp = transcript(tmp_path, [assistant(1000)])
    sidecar(tp, {"timed_out": True, "cost_usd": 0.5})
    assert runner.timed_out_cost(tp) == 0.5
    sidecar(tp, {"timed_out": True, "cost_usd": 0.0, "cost_estimated": True})
    assert runner.timed_out_cost(tp) == 0.0


def test_a_rate_limited_context_overflow_is_rerun(tmp_path):
    """A context-overflow text that is also a rate limit is an API error (`is_api_error`), not a wrong answer: the
    run is not done.

    Observed red against mutant x_transcript_status__mutmut_35 (`is_api_error(None)`): assert (True, 0.3) == (False,
    0.0).
    """
    res = {"type": "result", "subtype": "success", "is_error": True, "total_cost_usd": 0.3,
           "result": "Prompt is too long; rate limit reached"}
    tp = transcript(tmp_path, [res])
    assert runner.transcript_status(tp) == (False, 0.0)


# ------------------------------------------------------------------ unfinished_cost
@pytest.mark.parametrize("res", [
    {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 429, "total_cost_usd": 0.3,
     "result": "API Error: Request rejected (429) · API rate limit exceeded"},
    {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.2, "result": "{}"},
], ids=["http-429", "answered"])
def test_an_attempt_that_is_a_429_or_an_answer_is_no_unfinished_cost(tmp_path, res):
    """An HTTP 429 (its price is an estimate) and a result that is no API error cost nothing here.

    Observed red against mutant x_unfinished_cost__mutmut_13 (`and not is_api_error`): assert 0.3 == 0.0
    (http-429) and assert 0.2 == 0.0 (answered).
    Observed red against mutants x_unfinished_cost__mutmut_15, x_unfinished_cost__mutmut_16,
    x_unfinished_cost__mutmut_17 (another key for is_error): assert 0.3 == 0.0, http-429.
    """
    assert runner.unfinished_cost(transcript(tmp_path, [res])) == 0.0


def test_a_paid_api_error_without_a_reported_cost_costs_zero(tmp_path):
    """Observed red against mutant x_unfinished_cost__mutmut_27 (`or 1.0`): assert 1.0 == 0.0."""
    res = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": 401,
           "result": "API Error: 401 Unauthorized", "terminal_reason": "api_error"}
    assert runner.unfinished_cost(transcript(tmp_path, [res])) == 0.0


@pytest.mark.parametrize("rec", [[1], {"cost_usd": 0.0}, {"cost_usd": None}],
                         ids=["no-object", "booked-zero", "booked-null"])
def test_an_attempt_whose_sidecar_booked_nothing_costs_its_estimate(tmp_path, rec):
    """No result event, and a sidecar that is no object or booked nothing (not as an estimate): the estimate of the
    transcript.

    Observed red against mutant x_unfinished_cost__mutmut_40 (`(isinstance(rec, dict)) or True`): AttributeError:
    'list' object has no attribute 'get', no-object.
    Observed red against mutant x_unfinished_cost__mutmut_46 (`or 1.0`): assert 1.0 == 0.004 ± 1.0e-12, booked-zero
    and booked-null.
    Observed red against mutant x_unfinished_cost__mutmut_47 (1.0 for a sidecar that is no object): assert 1.0 ==
    0.004 ± 1.0e-12, no-object.
    Observed red against mutant x_unfinished_cost__mutmut_48 (`isinstance(rec, dict) or ...`): AttributeError:
    'list' object has no attribute 'get' (no-object); assert 0.0 == 0.004 ± 1.0e-12 (booked-zero, booked-null).
    """
    tp = transcript(tmp_path, [assistant(1000)])
    sidecar(tp, rec)
    assert runner.unfinished_cost(tp) == pytest.approx(OPUS_1000, abs=1e-12)


def test_an_attempt_keeps_what_its_sidecar_booked(tmp_path):
    """Booked 0 as an estimate, or 0.5 USD: that is the cost.

    Observed red against mutants x_unfinished_cost__mutmut_49, x_unfinished_cost__mutmut_50,
    x_unfinished_cost__mutmut_51 (another key for cost_estimated): assert 0.004 == 0.0.
    Observed red against mutant x_unfinished_cost__mutmut_46 (`or 1.0`): AssertionError: assert 1.0 == 0.0.
    Observed red against mutant x_unfinished_cost__mutmut_56 (`booked > 1`): assert 0.004 == 0.5.
    """
    tp = transcript(tmp_path, [assistant(1000)])
    sidecar(tp, {"cost_usd": 0.0, "cost_estimated": True})
    assert runner.unfinished_cost(tp) == 0.0
    sidecar(tp, {"cost_usd": 0.5})
    assert runner.unfinished_cost(tp) == 0.5


# ------------------------------------------------------------------ paid_attempts_cost
def test_a_set_aside_attempt_without_a_sidecar_is_estimated_unless_through_a_gateway(tmp_path):
    """An attempt cut by a restart has no sidecar: by default its estimate counts; with `estimate=False` (a gateway
    run) nothing does.

    Observed red against mutants x_paid_attempts_cost__mutmut_1 (`estimate=False` by default) and
    x_paid_attempts_cost__mutmut_21 (None passed on): assert 0.0 == 0.004 ± 1.0e-12.
    Observed red against mutant x_paid_attempts_cost__mutmut_23 (the default passed on): assert 0.004 == 0.0.
    """
    tp = transcript(tmp_path, [assistant(1000)])
    transcript(tmp_path, [assistant(1000)], name="T-1-k1.attempt1.jsonl")
    assert runner.paid_attempts_cost(tp) == pytest.approx(OPUS_1000, abs=1e-12)
    assert runner.paid_attempts_cost(tp, estimate=False) == 0.0


# ------------------------------------------------------------------ _run: what --resume books before the guard
@pytest.fixture
def quiet(monkeypatch, tmp_path_factory):
    """Nothing sleeps or retries, and condition B never touches the real venv (as in test_runner_quota.py)."""
    monkeypatch.setattr(runner, "sleep", lambda s: None)
    monkeypatch.setenv("TSBENCH_429_MAX_RETRIES", "0")
    d = tmp_path_factory.getbasetemp() / "fake-venv-B-budget"
    (d / "bin").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("TSBENCH_B_VENV", str(d))


def run_a(out: pathlib.Path, *extra: str) -> int:
    return runner.main(["--split", "pilot", "--models", HAIKU, "--conditions", "A", "--effort", "medium", "--k", "1",
                        "--budget-usd", "10", "--out", str(out), "--dry-run", "--limit", "3", *extra])


def usage_events(inp: int) -> str:
    return json.dumps({"type": "system", "subtype": "init", "model": HAIKU}) + "\n" + json.dumps(
        assistant(inp, model=HAIKU)) + "\n"


def timed_out_first(monkeypatch, inp: int) -> None:
    """The first call to `execute` hits the wall limit after one API response with `inp` input tokens; every later
    call runs the fake claude."""
    real = runner.execute
    n = iter(range(100))

    def execute(argv, prompt, env, transcript, *a, **kw):
        if next(n) == 0:
            tp = pathlib.Path(transcript)
            tp.parent.mkdir(parents=True, exist_ok=True)
            tp.write_text(usage_events(inp), encoding="utf-8")
            return runner.Outcome(events=[], init=None, mismatches=[], result=None, exit_code=None, wall_s=1800.0,
                                  stderr_tail="", timed_out=True, init_aborted=False)
        return real(argv, prompt, env, transcript, *a, **kw)

    monkeypatch.setattr(runner, "execute", execute)


@pytest.mark.parametrize("gateway", [False, True], ids=["api", "gateway"])
def test_resume_books_the_estimates_of_earlier_runs_without_a_result_unless_through_a_gateway(tmp_path, monkeypatch,
                                                                                            quiet, gateway):
    """Three runs of an earlier invocation, each without a booked cost, on disk before --resume: run 1 timed out and
    its sidecar booked 0 without `cost_estimated` (a run set from before estimates); run 2 is done but left a
    set-aside attempt without a sidecar; run 3 was cut by a restart (no result, no sidecar). --resume books their
    estimates, 1000, 2000 and 4000 Haiku input tokens = 0.1 x 7000 / 1e6 = 0.0007 USD, into the total the budget
    guard reads. Through a gateway nothing is estimated (the folder's model is in the price table here, so an estimate
    would show in `estimated_cost_usd`).

    Observed red against mutant x__run__mutmut_381 (None passed to transcript_status): assert 0.0006 == 0.0007 ±
    1.0e-12, api.
    Observed red against mutant x__run__mutmut_387 (None passed to paid_attempts_cost): assert 0.0005 == 0.0007 ±
    1.0e-12, api.
    Observed red against mutant x__run__mutmut_402 (None passed to unfinished_cost): assert 0.0003 == 0.0007 ±
    1.0e-12, api.
    Observed red against mutants x__run__mutmut_383, x__run__mutmut_389, x__run__mutmut_404 (the default `estimate`
    passed on): assert (0.0 == 0.0 and 0.0001 == 0.0), 0.0002 and 0.0004 in their place, gateway.
    Observed red against mutants x__run__mutmut_384, x__run__mutmut_390, x__run__mutmut_405 (`args.gateway` passed
    for `not args.gateway`): both cases, with the failures of 381 / 383, 387 / 389 and 402 / 404 respectively.
    """
    out = tmp_path / "runs"
    gw = ("--gateway",) if gateway else ()
    timed_out_first(monkeypatch, 1000)
    assert run_a(out, *gw) == 0
    tps = sorted(out.glob(f"{HAIKU}/A/medium/*-k1.jsonl"))
    assert len(tps) == 3
    t1, t2, t3 = sorted(tps, key=lambda p: json.loads(runner.meta_path(p).read_text(encoding="utf-8"))["timed_out"],
                        reverse=True)
    rec = json.loads(runner.meta_path(t1).read_text(encoding="utf-8"))
    assert rec["timed_out"] is True
    rec.update(cost_usd=0.0, cost_estimated=False, cost_estimate=None)
    sidecar(t1, rec)
    t2.with_name(t2.name[: -len(".jsonl")] + ".attempt1.jsonl").write_text(usage_events(2000), encoding="utf-8")
    t3.write_text(usage_events(4000), encoding="utf-8")
    runner.meta_path(t3).unlink()
    assert run_a(out, "--resume", *gw) == 0  # later calls of `execute` run the fake claude
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    if gateway:
        assert m["total_cost_usd"] == 0.0 and m["estimated_cost_usd"] == 0.0
    else:
        assert m["total_cost_usd"] == pytest.approx(0.0007, abs=1e-12)


@pytest.mark.parametrize("gateway", [False, True], ids=["api", "gateway"])
def test_a_timeout_without_a_cap_books_its_estimate_and_only_it_is_marked_estimated(tmp_path, monkeypatch, quiet,
                                                                                  gateway):
    """No --per-call-usd: the timed-out run books the estimate of its transcript, 1000 Haiku input tokens = 0.0001
    USD, and its sidecar says `cost_estimated` with the estimate record; the runs with a result event book their
    reported cost and are not marked. Through a gateway nothing is estimated: the timeout books 0, unmarked.

    Observed red against mutant x__run__mutmut_1277 (`estimate = ""` before the branches): assert (2 == 2 and
    False), the
    runs with a result marked `cost_estimated`, both cases.
    Observed red against mutant x__run__mutmut_1288 (estimated also through a gateway): assert (0.0001 == 0.0),
    gateway.
    Observed red against mutant x__run__mutmut_1298 (`(estimate is not None) or True`): TypeError: 'NoneType' object
    is not subscriptable, gateway (also in the gateway case of the resume test).
    Observed red against mutant x__run__mutmut_1302 (1.0 without an estimate): assert (1.0 == 0.0), gateway.
    """
    out = tmp_path / "runs"
    timed_out_first(monkeypatch, 1000)
    assert run_a(out, *(("--gateway",) if gateway else ())) == 0
    recs = [json.loads(runner.meta_path(p).read_text(encoding="utf-8"))
            for p in sorted(out.glob(f"{HAIKU}/A/medium/*-k1.jsonl"))]
    (hung,) = [r for r in recs if r["timed_out"]]
    answered = [r for r in recs if not r["timed_out"]]
    assert len(answered) == 2 and all(r["cost_estimated"] is False and r["cost_estimate"] is None for r in answered)
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    if gateway:
        assert hung["cost_usd"] == 0.0 and hung["cost_estimated"] is False and hung["cost_estimate"] is None
        assert m["estimated_cost_usd"] == 0.0
    else:
        assert hung["cost_usd"] == pytest.approx(0.0001, abs=1e-12) and hung["cost_estimated"] is True
        assert hung["cost_estimate"]["usd"] == hung["cost_usd"]
        assert m["total_cost_usd"] == pytest.approx(0.0001, abs=1e-12)
