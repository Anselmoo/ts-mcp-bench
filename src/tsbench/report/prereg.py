"""The preregistered tests of a confirmatory run set, as table rows of the report pages.

    hypotheses(run_sets)   one block per run set that holds a readable hypotheses.json

`tsbench stats hypotheses` writes `hypotheses.json` into a run set: the primary family (H2 per model, C − B, and H3,
the difference in differences of the last and the first model under B and C; Holm over the family) and the secondary
tests without a multiplicity correction (H1 per model, C − A, and the exact McNemar test on the task majorities of
each H1 and H2 pair). A block holds `primary` and `secondary` (paired tests: n tasks, mean difference of the per-task
shares in percentage points with its 95 % interval, p, and in `primary` the Holm p), `mcnemar` (the base condition,
the tasks solved under it only, those solved under C only, p), `k_layers` as the file states them and `other`, the
number of rows of other tests (H4) that no table shows, and `efficiency`, the descriptive ratios of the file: one row
per metric and model with the median of the per-task ratios C/A and C/B and their 95 % intervals, over all runs and
over the correct runs (`ratios`: text, `tasks`: the number of tasks, by the keys `A`, `B`, `A_correct`, `B_correct`).
They are no tests and carry no p value. Every value is copied from the file; nothing is computed again.
`hypotheses.json` is the Study 1 analysis: a run set of task set v3 (Study 2) never shows it, a stale file included.

    families(run_sets)     one block per run set (or folder of run sets) that holds a readable families.json

`tsbench stats families` writes `families.json`, the preregistered analysis of Study 2 (docs/methods.md section 1.2):
the primary family H1 -> H2 -> H3a-c of the Claude models and, if present, of the open-weight models, each test with
its tasks, dropped tasks, mean(d_t) in percentage points with its 95 % BCa interval (and what the interval is), p,
Holm p (H3) and status; the sensitivity analysis with timeouts as missing; the secondary tests; the exploratory
C_named comparison; and the descriptive tables (K5, error rates, timeouts per model and condition). A block of pilot
data carries the file's label, which every page shows above the tables. Every value is copied from the file.
`family` is "secondary" for a file of the secondary family (`stats hypotheses --family secondary`: Holm over the H2
tests of the open-weight plans, no H3), else "primary". A family of several run sets keeps its file in the folder that
holds them: that folder gives one block, after the blocks of the run sets.
"""
from __future__ import annotations

import json
import pathlib
from collections.abc import Iterable

from tsbench.report.base import as_number, as_run_sets
from tsbench.report.svg.base import fixed
from tsbench.score.run_sets import RunSet

__all__ = ["FAMILIES_FILE", "FILE", "families", "hypotheses", "p_text"]

FILE = "hypotheses.json"
FAMILIES_FILE = "families.json"
STATEMENT = {"H1": "C > A, pooled over the tested tasks", "H2": "C > B, pooled over the tested tasks",
             "H3a": "C > B within S1 (K1 + K2)", "H3b": "C > B within S2 (K3 + K4)", "H3c": "C > B within S3 (K6)",
             "B-A": "B - A, pooled over the tested tasks"}
FAMILY_TITLE = {"claude": "Claude models", "open": "Open-weight models"}
BASE = {"H1": "A", "H2": "B"}  # the condition each test compares C with
_SUP = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
MINUS = "−"
METRICS = {"total_tokens": "Total tokens", "output_tokens": "Output tokens", "thinking_tokens": "Thinking tokens",
           "cost_usd": "Cost", "duration_s": "Duration"}


def p_text(p: float | None) -> str:
    """A p value: three decimals from 0.001 up, below that two significant digits as `1.8 × 10⁻⁵` (a p value of the
    primary family can be far below a thousandth, and its size is the result)."""
    if p is None:
        return "–"
    if p >= 0.001:
        return fixed(p, 3)
    mantissa, exponent = f"{p:.1e}".split("e")
    return f"{mantissa} × 10{str(int(exponent)).translate(_SUP)}"


def _pp(x: float | None, sign: bool = True) -> str:
    """A difference of shares (a fraction) in percentage points with one decimal and a true minus sign."""
    return "–" if x is None else fixed(100 * x, 1, sign=sign).replace("-", MINUS)


def _split_name(name: str) -> tuple[str, str]:
    """`H2_claude-opus-5-5_mcnemar` -> ("H2", "claude-opus-5-5"); `H3` -> ("H3", "")."""
    test, _, model = name.removesuffix("_mcnemar").partition("_")
    return test, model


def _paired(r: dict) -> dict:
    test, model = _split_name(str(r.get("name") or ""))
    ci = r.get("ci")
    lo, hi = (as_number(ci[0]), as_number(ci[1])) if isinstance(ci, list) and len(ci) == 2 else (None, None)
    diff = as_number(r.get("mean_diff"))
    return {"test": test, "model": model, "comparison": f"C {MINUS} {BASE[test]}" if test in BASE else "",
            "n": r.get("n"), "missing": bool(r.get("missing")), "diff": _pp(diff) + (" pp" if diff is not None else ""),
            "ci": f"{_pp(lo)} to {_pp(hi)} pp" if lo is not None and hi is not None else "–",
            "p": p_text(as_number(r.get("p"))), "p_holm": p_text(as_number(r.get("p_holm")))}


def _mcnemar(r: dict) -> dict:
    test, model = _split_name(str(r.get("name") or ""))
    return {"test": test, "model": model, "base": BASE.get(test, ""), "n": r.get("n"), "only_base": r.get("b"),
            "only_c": r.get("c"), "p": p_text(as_number(r.get("p")))}


def _ratio_text(r: dict) -> str:
    ratio, ci = as_number(r.get("median_ratio")), r.get("ratio_ci")
    if ratio is None:
        return "–"
    if isinstance(ci, list) and len(ci) == 2 and None not in (lo := [as_number(x) for x in ci]):
        return f"{fixed(ratio, 2)} ({fixed(lo[0], 2)} to {fixed(lo[1], 2)})"
    return fixed(ratio, 2)


def _efficiency(rows: list) -> list[dict]:
    """One row per metric and model, in the order of the file."""
    out: dict[tuple[str, str], dict] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        metric, model = str(r.get("metric") or ""), str(r.get("model") or "")
        row = out.setdefault((metric, model), {"metric": METRICS.get(metric, metric), "model": model, "ratios": {},
                                               "tasks": {}})
        key = f"{r.get('base')}_correct" if r.get("correct_only") else str(r.get("base"))
        row["ratios"][key], row["tasks"][key] = _ratio_text(r), r.get("n")
    return list(out.values())


def _block(set_name: str, data: dict) -> dict:
    primary = [_paired(r) for r in data.get("primary") or [] if isinstance(r, dict)]
    h2 = [r["model"] for r in primary if r["test"] == "H2"]
    for r in primary:
        if r["test"] == "H3":
            r["comparison"] = (f"({h2[-1]} {MINUS} {h2[0]}) under B minus under C" if len(h2) > 1
                               else "difference in differences, B minus C")
    secondary, mcnemar, other = [], [], 0
    for r in data.get("secondary") or []:
        if not isinstance(r, dict):
            continue
        name = str(r.get("name") or "")
        if name.endswith("_mcnemar"):
            mcnemar.append(_mcnemar(r))
        elif name.startswith("H1_"):
            secondary.append(_paired(r))
        else:
            other += 1
    return {"set": set_name, "family": "secondary" if data.get("family") == "secondary" else "primary",
            "primary": primary, "secondary": secondary, "mcnemar": mcnemar,
            "k_layers": data.get("k_layers") or {}, "other": other,
            "efficiency": _efficiency(data.get("efficiency") or [])}


def _study2(path: pathlib.Path) -> bool:
    from tsbench.score.score import task_set_of_runs
    return task_set_of_runs(path) == "v3"


def hypotheses(run_sets: Iterable[RunSet | pathlib.Path | str]) -> list[dict]:
    """One block per run set whose folder holds a readable `hypotheses.json` (a JSON object), in the order given. Run
    sets of task set v3 are left out: their analysis is families.json."""
    sets = [rs for rs in as_run_sets(run_sets) if not _study2(rs.path)]
    out = [b for rs in sets if (b := _read(rs.path / FILE, rs.name))]
    paths = {rs.path.resolve() for rs in sets}
    parents = dict.fromkeys(rs.path.resolve().parent for rs in sets)
    out += [b for d in parents if d not in paths and (b := _read(d / FILE, d.name))]
    return out


def _ci_text(lo, hi, method) -> str:
    lo, hi = as_number(lo), as_number(hi)
    if lo is None or hi is None:
        return "–"
    return f"{_pp(lo)} to {_pp(hi)} pp" + ("" if method == "BCa" else f" ({method})")


def _test_row(t: dict) -> dict:
    tid = str(t.get("id") or "")
    diff = as_number(t.get("mean_diff"))
    dropped = [d.get("task_id") for d in t.get("dropped") or [] if isinstance(d, dict)]
    return {"id": tid, "statement": STATEMENT.get(tid, str(t.get("contrast") or "")),
            "scope": str(t.get("scope") or ""), "model": str(t.get("model") or ""),
            "contrast": str(t.get("contrast") or "").replace("-", f" {MINUS} "), "n": t.get("n_tasks"),
            "dropped": len(dropped), "dropped_ids": ", ".join(map(str, dropped)),
            "diff": _pp(diff) + (" pp" if diff is not None else ""),
            "ci": _ci_text(t.get("ci_low"), t.get("ci_high"), t.get("ci_method")),
            "p": p_text(as_number(t.get("p"))), "p_holm": p_text(as_number(t.get("p_holm"))),
            "status": str(t.get("status") or "")}


def _pct(x) -> str:
    x = as_number(x)
    return "–" if x is None else fixed(100 * x, 1) + " %"


def _family_block(set_name: str, data: dict) -> dict:
    fams = [{"key": k, "title": FAMILY_TITLE.get(k, k), "models": list(f.get("models") or []),
             "tests": [_test_row(t) for t in f.get("tests") or [] if isinstance(t, dict)]}
            for k, f in (data.get("families") or {}).items() if isinstance(f, dict)]
    sens = [{"key": k, "title": FAMILY_TITLE.get(k, k),
             "tests": [_test_row(t) for t in f.get("tests") or [] if isinstance(t, dict)]}
            for k, f in (data.get("sensitivity") or {}).items() if isinstance(f, dict)]
    sec = data.get("secondary") or {}
    per_model = [_test_row(t) for t in sec.get("per_model") or [] if isinstance(t, dict)]
    origin = [_test_row(t) for t in sec.get("by_origin") or [] if isinstance(t, dict)]
    ba = sec.get("b_minus_a")
    mc = sec.get("model_check") or {}
    checks = []
    for name in ("H1", "H2"):
        c = mc.get(name) or {}
        est, lo, hi = as_number(c.get("estimate")), as_number(c.get("ci_low")), as_number(c.get("ci_high"))
        checks.append({"id": name, "estimable": bool(c.get("estimable")), "reason": str(c.get("reason") or ""),
                       "estimate": "–" if est is None else fixed(est, 2),
                       "ci": "–" if lo is None or hi is None else f"{fixed(lo, 2)} to {fixed(hi, 2)}",
                       "p": p_text(as_number(c.get("p")))})
    desc = data.get("descriptive") or {}
    errors = [{**{k: e.get(k) for k in ("group", "model", "condition", "n_runs", "n_judged", "n_timeout")},
               "accuracy": _pct(e.get("accuracy")), "confident_error": _pct(e.get("confident_error_rate")),
               "false_abstention": _pct(e.get("false_abstention_rate"))}
              for e in desc.get("error_rates") or [] if isinstance(e, dict)]
    runs = [{**{k: e.get(k) for k in ("model", "condition", "n_runs", "n_evaluable", "n_not_evaluable",
                                       "n_timeout")}, "timeout_share": _pct(e.get("timeout_share"))}
            for e in desc.get("runs") or [] if isinstance(e, dict)]
    k5 = [{"model": e.get("model"), "condition": e.get("condition"), "n_tasks": e.get("n_tasks"),
           "rate": _pct(e.get("mean_task_rate")), "runs": f"{e.get('n_correct')} of {e.get('n_runs')}"}
          for e in desc.get("k5") or [] if isinstance(e, dict)]
    named = [_test_row(t) | {"mcp_c": _pct(t.get("mcp_share_C")), "mcp_named": _pct(t.get("mcp_share_C_named"))}
             for t in (data.get("exploratory") or {}).get("c_named") or [] if isinstance(t, dict)]
    info = data.get("data") or {}
    settings = data.get("settings") or {}
    return {"set": set_name, "pilot": bool(data.get("pilot")), "label": str(data.get("label") or ""),
            "split": str(data.get("split") or ""), "settings": settings, "families": fams, "sensitivity": sens,
            "per_model": per_model, "by_origin": origin, "tasks": info.get("tasks") or {},
            "b_minus_a": _test_row(ba) if isinstance(ba, dict) else None,
            "model_check": {"fitted": bool(mc.get("fitted")), "n_tasks": mc.get("n_tasks"),
                            "n_runs": mc.get("n_runs"), "separated": ", ".join(mc.get("separated") or []),
                            "sigma": "–" if as_number(mc.get("sigma_task")) is None
                            else fixed(as_number(mc.get("sigma_task")), 2),
                            "reason": str(mc.get("reason") or ""), "rows": checks},
            "c_named": named, "k5": k5, "errors": errors, "runs": runs,
            "missing": info.get("missing_runs") or {}, "model_ids": info.get("model_ids") or {},
            "duplicates": info.get("duplicates_dropped") or 0}


def families(run_sets: Iterable[RunSet | pathlib.Path | str]) -> list[dict]:
    """One block per run set whose folder holds a readable `families.json`, then one per folder holding several of
    the run sets (an analysis over several run sets is written there)."""
    sets = as_run_sets(run_sets)
    out = [b for rs in sets if (b := _read_families(rs.path / FAMILIES_FILE, rs.name))]
    paths = {rs.path.resolve() for rs in sets}
    parents = dict.fromkeys(rs.path.resolve().parent for rs in sets)
    out += [b for d in parents if d not in paths and (b := _read_families(d / FAMILIES_FILE, d.name))]
    return out


def _read_families(path: pathlib.Path, name: str) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return _family_block(name, data) if isinstance(data, dict) and isinstance(data.get("families"), dict) else None


def _read(path: pathlib.Path, name: str) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return _block(name, data) if isinstance(data, dict) else None
