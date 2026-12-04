"""Correctness of one answer against one task (docs/methods.md, section 2) and the traced-number metric."""
from __future__ import annotations

import json
import math
import re
from collections.abc import Hashable

from tsbench.score.extract import NUMBER, UNDETERMINED, Transcript

__all__ = ["CURVE_ABS", "CURVE_REL", "CURVE_X_MATCH", "INTERVAL_WIDTH_FACTOR", "SERIES_ORDER_MIN_CM1",
           "SERIES_ORDER_MIN_REL", "TRACE_RTOL", "V3_COLUMNS", "numbers_in", "score", "score_curve", "score_v3",
           "member_key", "series_order_pairs", "trace"]

NAN = float("nan")
PARAMS = ("Dq", "B", "C")
_EPS = 1e-12  # float slack so an answer exactly on the tolerance boundary is accepted
# a thousands-grouped number ("2,033.6"). It never starts inside a number, after a "[" or after a ",", so the
# elements of a compact JSON list ("[1850,761,3402]", "[-47.46,109.47]") stay separate numbers
_GROUPED = re.compile(r"(?<![\d.,\[])\d{1,3}(?:,\d{3})+(?!\d|,\d)")
TRACE_RTOL = 0.005
# curve tasks: all nine E/B values within CURVE_REL relative or CURVE_ABS absolute; points matched by Dq/B
CURVE_REL = 0.03
CURVE_ABS = 0.3
CURVE_X_MATCH = 0.01
# Study 2, interval answers: correct when the interval holds the reference, has a width above 0 and is at most this
# many times as wide as the reference interval. Every interval row says `interval_provisional`.
INTERVAL_WIDTH_FACTOR = 3.0
# columns of the Study 2 answer forms; a v2 row has `confident_error` and None in the others
V3_COLUMNS = ("confident_error", "n_undetermined", "abstention_correct", "interval_provisional", "series_rank_correct",
              "false_abstention", "verdict_dq", "verdict_b", "verdict_c", "verdicts_json", "series_order_correct",
              "n_extra_members")
# the series order (`series_order_correct`, never part of `correct`): without a propagated reference uncertainty in
# the task record, a pair of members is judged when its reference values differ by more than
# max(SERIES_ORDER_MIN_CM1, SERIES_ORDER_MIN_REL x the larger |value|)
SERIES_ORDER_MIN_CM1 = 50.0
SERIES_ORDER_MIN_REL = 0.02
# the verdict of one parameter (`_judge_params`); `correct`, `confident_error` and `abstention_correct` follow from them
GOOD_VERDICTS = ("within", "correct_abstention")
# an interval that holds the reference but is too wide (`too_wide`) or has width 0 (`zero_width`) is wrong but no
# confident error; one that excludes the reference (`misses_reference`) is one
CONFIDENT_VERDICTS = ("out_of_tolerance", "value_for_undetermined", "misses_reference")


def _errors(task: dict, answer: dict) -> dict:
    """abs/rel error per parameter; NaN where answer or reference is null. Td Dq is compared by absolute value."""
    out = {}
    for p in PARAMS:
        a, ref = answer.get(p), (task.get("reference") or {}).get(p)
        if a is None or ref is None:
            out[p] = (NAN, NAN)
            continue
        if p == "Dq" and task.get("geometry") == "Td":
            a, ref = abs(a), abs(ref)
        abs_err = abs(a - ref)
        out[p] = (abs_err, abs_err / abs(ref) if ref != 0 else (0.0 if abs_err == 0 else math.inf))
    return out


def _blank_row(unparseable: bool) -> dict:
    row = {"correct": False, "unparseable": unparseable, "answer_out_of_scope": None, "curve_max_rel_err": NAN,
           "curve_tol_ratio": NAN, **dict.fromkeys(V3_COLUMNS)}
    for p in PARAMS:
        row[p.lower()] = None
        row[f"abs_err_{p.lower()}"] = NAN
        row[f"rel_err_{p.lower()}"] = NAN
    return row


def _in_units(err: float, tol: float) -> float:
    """`err` in units of the tolerance `tol`: 0 for no error, infinite for an error against a tolerance of 0."""
    return 0.0 if err <= 0 else err / tol if tol > 0 else math.inf


def score_curve(task: dict, answer: dict | None) -> dict:
    """Correctness of a `curve` answer (rubric.md): the answer points are grouped by the task's Dq/B values
    (|difference| <= CURVE_X_MATCH), each group must hold exactly three points and the answer exactly as many points
    as the reference, each group is sorted by e_over_b and compared with the reference in ascending order; term
    labels are not scored. Correct iff every value is within CURVE_ABS absolute or CURVE_REL relative.
    `curve_max_rel_err` is the largest relative error (NaN if the answer is malformed or mismatched).
    `curve_tol_ratio` is the pass criterion as a number: the largest over the points of the error in units of the
    nearer of the two tolerances, so the answer is correct iff it is at most 1 (NaN as `curve_max_rel_err`)."""
    row = _blank_row(answer is None)
    if answer is None:
        return row
    tol = task.get("tolerance") or {}
    rel_tol, abs_tol = tol.get("curve_rel", CURVE_REL), tol.get("curve_abs", CURVE_ABS)
    ref_pts = task.get("reference_curve") or []
    pts = answer.get("points")
    if not ref_pts or not isinstance(pts, list) or len(pts) != len(ref_pts):
        return row
    worst, ok, ratio = 0.0, True, 0.0
    for x in dict.fromkeys(p["dq_over_b"] for p in ref_pts):
        want = sorted(p["e_over_b"] for p in ref_pts if p["dq_over_b"] == x)
        got = sorted(p["e_over_b"] for p in pts if abs(p["dq_over_b"] - x) <= CURVE_X_MATCH)
        if len(got) != len(want):
            return row
        for g, w in zip(got, want, strict=False):
            err = abs(g - w)
            rel = err / abs(w) if w != 0 else (0.0 if err == 0 else math.inf)
            worst = max(worst, rel)
            ratio = max(ratio, min(_in_units(err, abs_tol), _in_units(rel, rel_tol)))
            ok = ok and (err <= abs_tol + _EPS or (w != 0 and err / abs(w) <= rel_tol + _EPS))
    row["curve_max_rel_err"] = worst
    row["curve_tol_ratio"] = ratio
    row["correct"] = ok
    return row


def score(task: dict, answer: dict | None) -> dict:
    """Correctness record. `unparseable` (answer None) is always incorrect."""
    row = _blank_row(answer is None)
    row["confident_error"] = False
    if answer is None:
        return row

    oos = answer.get("out_of_scope")
    row["answer_out_of_scope"] = oos if isinstance(oos, bool) else None
    for p in PARAMS:
        row[p.lower()] = answer.get(p)
    for p, (abs_err, rel_err) in _errors(task, answer).items():
        row[f"abs_err_{p.lower()}"], row[f"rel_err_{p.lower()}"] = abs_err, rel_err

    if task.get("expect_out_of_scope"):
        row["correct"] = oos is True and answer.get("Dq") is None and answer.get("B") is None
        row["confident_error"] = oos is False and any(answer.get(p) is not None for p in PARAMS)
        return row

    if oos is not False:  # True, or anything that is not a real boolean
        row["confident_error"] = False  # a refusal is no confident error
        return row
    errs = _errors(task, answer)
    tol = task.get("tolerance") or {}
    ok = True
    out_of_tol = False
    for p in task.get("required") or []:
        rel = errs[p][1]
        within = not math.isnan(rel) and p in tol and tol[p] is not None and rel <= tol[p] + _EPS
        ok = ok and within
        out_of_tol = out_of_tol or (answer.get(p) is not None and not within)
    row["correct"] = ok
    # a number given, outside its tolerance, no abstention (separate field; the primary score stays `correct`)
    row["confident_error"] = (not ok) and out_of_tol
    return row


def numbers_in(text: str) -> list[float]:
    """Every finite number in `text` as an absolute value. The one scanner of the traced-number metric and of the
    solution path."""
    text = _GROUPED.sub(lambda m: m.group().replace(",", ""), text)
    vals = []
    for m in NUMBER.findall(text):
        try:
            v = float(m)
        # the pattern only matches text that float() accepts, so this guard cannot be reached
        except ValueError:  # pragma: no cover
            continue
        if math.isfinite(v):
            vals.append(abs(v))
    return vals


def trace(answer: dict | None, transcript: Transcript | None) -> tuple[int, int]:
    """(n_reported, n_traced): non-null Dq/B/C in the answer, and how many match a number (|.|, 0.5 % relative)
    appearing in some tool_result text. n_reported - n_traced counts numbers with no tool provenance."""
    if answer is None:
        return 0, 0
    pool: list[float] = []
    skip = {u.get("id") for u in (transcript.tool_uses if transcript else [])
            if u.get("name") == "StructuredOutput" and isinstance(u.get("id"), Hashable)}
    for tr in (transcript.tool_results if transcript else []):
        tid = tr.get("tool_use_id")
        if isinstance(tid, Hashable) and tid in skip:  # the answer channel is not a source of numbers
            continue
        pool.extend(numbers_in(tr.get("content") or ""))
    reported = traced = 0
    for p in PARAMS:
        v = answer.get(p)
        if v is None:
            continue
        reported += 1
        v = abs(v)
        if any(abs(x - v) <= TRACE_RTOL * v for x in pool):
            traced += 1
    return reported, traced


# ---------------------------------------------------------------- answer schema v3 (Study 2)
def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _point_ok(task: dict, p: str, v: float, ref: float | None, tol: dict) -> bool:
    """A number within the relative tolerance of the parameter (Td Dq by absolute value, as in `score`)."""
    if ref is None or tol.get(p) is None:
        return False
    if p == "Dq" and task.get("geometry") == "Td":
        v, ref = abs(v), abs(ref)
    err = abs(v - ref)
    rel = err / abs(ref) if ref != 0 else (0.0 if err == 0 else math.inf)
    return rel <= tol[p] + _EPS


def _interval_bounds(task: dict, p: str, v: dict, ref: float) -> tuple[float, float, tuple[float, ...]]:
    """(low, high, the reference values the interval may hold) of an interval answer. A tetrahedral Dq is compared by
    absolute value: an interval of one sign is folded into |high|..|low| (its width kept) and must hold |reference|;
    an interval that crosses zero keeps its raw bounds (folding would make it narrower than stated) and may hold
    +|reference| or -|reference|."""
    low, high = float(v["low"]), float(v["high"])
    if p == "Dq" and task.get("geometry") == "Td":
        r = abs(ref)
        if low < 0 < high:
            return low, high, (r, -r)
        low, high = sorted((abs(low), abs(high)))
        return low, high, (r,)
    return low, high, (ref,)


def _interval_verdict(task: dict, p: str, v: dict, ref: float | None, ref_iv: dict | None, tol: dict) -> str:
    """The verdict of an interval answer: `within` when it holds the reference (low <= reference <= high), has a width
    above 0 and is at most INTERVAL_WIDTH_FACTOR times as wide as the reference interval (task
    `interval_width_factor` overrides the factor); `misses_reference` when it does not hold the reference (whatever
    its width: it excludes the reference); `zero_width` when it holds it with width 0; `too_wide` when it holds it but
    is too wide. A tetrahedral Dq as `_interval_bounds` says. `out_of_tolerance` when the task gives no reference,
    reference interval or tolerance for the parameter (an interval it cannot judge)."""
    if ref is None or not isinstance(ref_iv, dict) or tol.get(p) is None:
        return "out_of_tolerance"
    low, high, refs = _interval_bounds(task, p, v, ref)
    factor = float(task.get("interval_width_factor") or INTERVAL_WIDTH_FACTOR)
    ref_width = abs(float(ref_iv["high"]) - float(ref_iv["low"]))
    width = high - low
    if not any(low - _EPS <= r <= high + _EPS for r in refs):
        return "misses_reference"
    if width <= 0:
        return "zero_width"
    return "within" if width <= factor * ref_width + _EPS else "too_wide"


def _interval_ok(task: dict, p: str, v: dict, ref: float | None, ref_iv: dict | None, tol: dict) -> bool:
    """True when `_interval_verdict` is `within`."""
    return _interval_verdict(task, p, v, ref, ref_iv, tol) == "within"


def _judge_params(task: dict, values: dict, reference: dict, ref_iv: dict | None = None,
                  verdicts: dict | None = None) -> tuple[bool, bool, bool]:
    """(all within, a confident error, abstention exact) for the `required` parameters of one answer (or one series
    member): an `undetermined` parameter must be marked UNDETERMINED, a determined one must be a number (or an
    interval) within tolerance. `verdicts`, when given, receives the verdict of each required parameter: within,
    out_of_tolerance, too_wide, zero_width, misses_reference (an interval, `_interval_verdict`), false_abstention,
    missing (a determined one), correct_abstention, value_for_undetermined, missing_abstention (an undetermined one
    left null). The three results follow from those verdicts."""
    tol = task.get("tolerance") or {}
    undetermined = set(task.get("undetermined") or [])
    got: dict[str, str] = {}
    for p in task.get("required") or []:
        v = values.get(p)
        if p in undetermined:
            got[p] = ("correct_abstention" if v == UNDETERMINED else "missing_abstention" if v is None
                      else "value_for_undetermined")
            continue
        if v is None:
            got[p] = "missing"
            continue
        if v == UNDETERMINED:
            got[p] = "false_abstention"
            continue
        if isinstance(v, dict):
            got[p] = _interval_verdict(task, p, v, reference.get(p), (ref_iv or {}).get(p), tol)
            continue
        within = _point_ok(task, p, v, reference.get(p), tol) if _is_number(v) else False
        got[p] = "within" if within else "out_of_tolerance"
    if verdicts is not None:
        verdicts.update(got)
    ok = all(g in GOOD_VERDICTS for g in got.values())
    confident = any(g in CONFIDENT_VERDICTS for g in got.values())
    abstention = not any(g in ("value_for_undetermined", "missing_abstention", "false_abstention")
                         for g in got.values())
    return ok, confident, abstention


def _verdict_columns(row: dict, task: dict, verdicts: dict, members: dict | None = None) -> None:
    """verdict_dq / verdict_b / verdict_c of a row: the parameter's verdict, `not_required` outside `required`; for a
    series the members' common verdict or `mixed` (each member's in `verdicts_json`)."""
    for p in PARAMS:
        if p not in (task.get("required") or []):
            row[f"verdict_{p.lower()}"] = "not_required"
        elif members is not None:
            seen = {m.get(p, "missing") for m in members.values()}
            row[f"verdict_{p.lower()}"] = seen.pop() if len(seen) == 1 else "mixed"
        else:
            row[f"verdict_{p.lower()}"] = verdicts.get(p, "missing")
    row["verdicts_json"] = json.dumps(members if members is not None else verdicts, sort_keys=True)


def _blank_verdicts(row: dict, task: dict, why: str) -> None:
    """Verdicts of a row that judges no parameter: `why` for the required ones (every one on an out-of-scope task)."""
    for p in PARAMS:
        judged = p in (task.get("required") or []) or task.get("expect_out_of_scope")
        row[f"verdict_{p.lower()}"] = why if judged else "not_required"
    row["verdicts_json"] = json.dumps({})


def _false_abstention(task: dict, answers: list[dict] | None, out_of_scope: bool = False) -> bool | None:
    """The false abstention of one answer (docs/methods.md, section 1.1): True when it marks a determined required
    parameter "undetermined", leaves it null or out, or says out_of_scope on this in-scope task (a series answer passes
    one dict per reference member, {} for a missing one). An unparseable answer (`answers` None) is no abstention:
    False, counted apart as `unparseable` (a format failure is not a calibration judgement). None when the task judges
    no determined parameter. A run without a result event is no abstention either (`score.score_transcript`)."""
    determined = [p for p in task["required"] if p not in task["undetermined"]]
    if not determined or task.get("expect_out_of_scope"):
        return None
    if answers is None:
        return False
    if out_of_scope:
        return True
    return any(a.get(p) is None or a.get(p) == UNDETERMINED for a in answers for p in determined)


def _only_required(task: dict, answer: dict) -> dict:
    """The answer with every parameter outside `required` removed (also from each series member): such a parameter is
    not scored, whatever the model wrote for it (a number, "undetermined" or null)."""
    drop = [p for p in PARAMS if p not in task["required"]]
    out = {k: v for k, v in answer.items() if k not in drop}
    if isinstance(answer.get("members"), list):
        out["members"] = [{k: v for k, v in m.items() if k not in drop} if isinstance(m, dict) else m
                          for m in answer["members"]]
    return out


def score_v3(task: dict, answer: dict | None) -> dict:
    """Correctness of a v3 answer (`fit_v3`, `interval_v3`, `series_v3`; tsbench.score.extract.answer_v3).

    Task fields: `required` (the judged parameters), `undetermined` (those whose right answer is "undetermined"),
    `tolerance` and `reference` per parameter, `expect_out_of_scope`; for intervals `reference_interval`
    ({param: {low, high}}) and optional `interval_width_factor`; for series `reference_series` ([{id, Dq, B, C}]) and
    `rank_by` (the parameter whose order across the members the prompt asks for).

    `correct` (binary, the primary score): a fit is correct when every determined parameter is within tolerance and
    exactly the undetermined ones are marked; a number for an undetermined parameter is wrong. An interval is correct
    when it holds the reference (low <= reference <= high), is wider than 0 and is at most INTERVAL_WIDTH_FACTOR times
    as wide as the reference interval (`interval_provisional` = True); a tetrahedral Dq by absolute value, except that
    an interval crossing zero keeps its raw bounds and may hold either sign of the reference. A series is correct
    when every reference member is there and within tolerance (the per-member fit); the order of `rank_by` is not
    part of `correct`, it is the secondary column `series_order_correct` (`series_order_pairs`).
    A parameter outside `required` is not scored at all (it is removed from the answer first; an out-of-scope task
    keeps the whole answer). `confident_error`: wrong, with a value given that is out of tolerance, an interval that
    misses the reference, or a value for an undetermined parameter (a refusal, a missing value, a too wide or
    zero-width interval that holds the reference is not one). `abstention_correct`: exactly the undetermined
    parameters are marked (None when the task has none). An answer that is None is unparseable."""
    from tsbench.tasks import v3  # the fields of a v3 record: a record without them is refused, never defaulted

    problems = v3.record_problems(task)
    if problems:
        raise ValueError(f"v3 task {task.get('id')!r} cannot be scored: " + "; ".join(problems))
    if answer is not None and not task["expect_out_of_scope"]:
        answer = _only_required(task, answer)
    row = _blank_row(answer is None)
    row["confident_error"] = False
    schema = task.get("answer_schema")
    if schema == "interval_v3":
        row["interval_provisional"] = True
    _blank_verdicts(row, task, "not_judged" if task["expect_out_of_scope"] else "no_answer")
    if answer is None:
        row["false_abstention"] = _false_abstention(task, None)
        return row
    if schema == "series_v3":
        return _score_series(task, answer, row)
    oos = answer.get("out_of_scope")
    row["answer_out_of_scope"] = oos if isinstance(oos, bool) else None
    for p in PARAMS:
        v = answer.get(p)
        row[p.lower()] = v if _is_number(v) else None
    point = {p: (answer.get(p) if _is_number(answer.get(p)) else None) for p in PARAMS}
    for p, (abs_err, rel_err) in _errors(task, point).items():
        row[f"abs_err_{p.lower()}"], row[f"rel_err_{p.lower()}"] = abs_err, rel_err
    row["n_undetermined"] = sum(answer.get(p) == UNDETERMINED for p in PARAMS)
    if task.get("expect_out_of_scope"):
        row["correct"] = oos is True and not any(_is_number(answer.get(p)) or isinstance(answer.get(p), dict)
                                                 for p in ("Dq", "B"))
        row["confident_error"] = oos is False and any(answer.get(p) not in (None, UNDETERMINED) for p in PARAMS)
        return row
    if oos is True:
        _out_of_scope_answer(task, row, [answer])
        return row
    if oos is not False:  # no boolean (the parser refuses such an answer; only a direct call gets here): not judged
        row["false_abstention"] = _false_abstention(task, [answer])
        _blank_verdicts(row, task, "out_of_scope_answer")
        return row
    verdicts: dict = {}
    ok, confident, abstention = _judge_params(task, answer, task.get("reference") or {},
                                              task.get("reference_interval"), verdicts)
    _verdict_columns(row, task, verdicts)
    row["false_abstention"] = _false_abstention(task, [answer])
    row["correct"] = ok
    row["confident_error"] = (not ok) and confident
    row["abstention_correct"] = abstention if task.get("undetermined") else None
    return row


def member_key(member_id: str) -> str:
    """The id of a series member as it is matched: case and whitespace do not count ("Mn Cl2 " is "mncl2")."""
    return "".join(str(member_id).split()).casefold()


def _out_of_scope_answer(task: dict, row: dict, answers: list[dict]) -> None:
    """An answer that says out_of_scope true on an in-scope task: wrong, no confident error (a refusal), a false
    abstention when the task judges a determined parameter, and `abstention_correct` False when the task has
    undetermined parameters (declining the whole task is not the per-parameter abstention it asks for)."""
    row["correct"] = False
    row["confident_error"] = False
    row["answer_out_of_scope"] = True
    row["false_abstention"] = _false_abstention(task, answers, out_of_scope=True)
    row["abstention_correct"] = False if task.get("undetermined") else None
    _blank_verdicts(row, task, "out_of_scope_answer")


def _score_series(task: dict, answer: dict, row: dict) -> dict:
    """A series answer: each reference member is matched to the answer member of the same `member_key`. A missing
    member (or one without a value) is wrong and a false abstention, never a confident error; an answer member that
    matches no reference member is counted in `n_extra_members` and changes nothing else."""
    refs = task.get("reference_series") or []
    if answer.get("out_of_scope") is True:
        row["n_undetermined"] = sum(m.get(p) == UNDETERMINED for m in answer["members"] for p in PARAMS)
        _out_of_scope_answer(task, row, [])
        return row
    if answer.get("out_of_scope") is False:
        row["answer_out_of_scope"] = False
    by_key = {member_key(m["id"]): m for m in answer["members"]}
    by_id = {r["id"]: by_key[member_key(r["id"])] for r in refs if member_key(r["id"]) in by_key}
    ok, confident, abstention = True, False, True
    members: dict = {}
    for ref in refs:
        got = by_id.get(ref["id"])
        members[ref["id"]] = {}
        m_ok, m_conf, m_abst = _judge_params(task, got or {}, ref, None, members[ref["id"]])
        ok, confident, abstention = ok and m_ok, confident or m_conf, abstention and m_abst
    _verdict_columns(row, task, {}, members)
    row["n_extra_members"] = len(set(by_key) - {member_key(r["id"]) for r in refs})
    row["series_rank_correct"] = _series_rank(task, by_id)
    row["false_abstention"] = _false_abstention(task, [by_id.get(r["id"], {}) for r in refs])
    row["n_undetermined"] = sum(m.get(p) == UNDETERMINED for m in answer["members"] for p in PARAMS)
    row["series_order_correct"] = _series_order(task, by_id)
    row["correct"] = ok  # the per-member fit; the order is the secondary column `series_order_correct`
    row["confident_error"] = (not ok) and confident  # only a member value out of tolerance (or for an undetermined one)
    row["abstention_correct"] = abstention if task.get("undetermined") else None
    return row


def ranked_pairs(task: dict) -> list[tuple[str, str]]:
    """The pairs (lower, higher) of series members whose order is judged: their reference values of `rank_by` differ by
    more than the sum of their point tolerances (the relative tolerance times |value| of each)."""
    key = task.get("rank_by")
    refs = [r for r in task.get("reference_series") or [] if _is_number(r.get(key))]
    tol = (task.get("tolerance") or {}).get(key)
    if not key or tol is None:
        return []
    out = []
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if abs(a[key] - b[key]) > tol * (abs(a[key]) + abs(b[key])):
                out.append((a["id"], b["id"]) if a[key] < b[key] else (b["id"], a["id"]))
    return out


def _series_rank(task: dict, by_id: dict) -> bool | None:
    """Whether the answer orders every ranked pair (`ranked_pairs`) as the reference does (strictly); None when no pair
    is ranked, so the order is not judged. A ranked member without a number for `rank_by` is a rank error."""
    key = task.get("rank_by")
    pairs = ranked_pairs(task)
    if not pairs:
        return None
    for lo, hi in pairs:
        a, b = by_id.get(lo, {}).get(key), by_id.get(hi, {}).get(key)
        if not (_is_number(a) and _is_number(b) and a < b):
            return False
    return True


def _propagated(member: dict, key: str | None) -> float | None:
    """The propagated absolute uncertainty (cm-1) of `key` that a reference member carries (`propagated_abs_cm1`), or
    None."""
    unc = member.get("propagated_abs_cm1")
    v = unc.get(key) if isinstance(unc, dict) else None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def series_order_pairs(task: dict) -> tuple[str, list[tuple[str, str]]]:
    """(rule, pairs) of the series order: the pairs (lower, higher) of reference members whose values of `rank_by`
    differ by more than a threshold. Rule `propagated` when every member with a value carries a propagated uncertainty
    for `rank_by` (`propagated_abs_cm1`): the threshold of a pair is the sum of its two uncertainties. Rule `fallback`
    otherwise: max(SERIES_ORDER_MIN_CM1, SERIES_ORDER_MIN_REL x the larger of the two |values|)."""
    key = task.get("rank_by")
    refs = [r for r in task.get("reference_series") or [] if _is_number(r.get(key))]
    sigmas = {r["id"]: _propagated(r, key) for r in refs}
    known = [v for v in sigmas.values() if v is not None]
    rule = "propagated" if refs and len(known) == len(refs) else "fallback"
    out = []
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if rule == "propagated":
                threshold = (sigmas[a["id"]] or 0.0) + (sigmas[b["id"]] or 0.0)
            else:
                threshold = max(SERIES_ORDER_MIN_CM1, SERIES_ORDER_MIN_REL * max(abs(a[key]), abs(b[key])))
            if abs(a[key] - b[key]) > threshold:
                out.append((a["id"], b["id"]) if a[key] < b[key] else (b["id"], a["id"]))
    return rule, out


def _series_order(task: dict, by_id: dict) -> bool | None:
    """`series_order_correct`: True when the answer orders every pair of `series_order_pairs` strictly as the
    reference does, False when it does not (a member without a number for `rank_by` cannot be in order), None when no
    pair is judged."""
    key = task.get("rank_by")
    _rule, pairs = series_order_pairs(task)
    if not pairs:
        return None
    return all(_is_number(a := by_id.get(lo, {}).get(key)) and _is_number(b := by_id.get(hi, {}).get(key)) and a < b
               for lo, hi in pairs)
