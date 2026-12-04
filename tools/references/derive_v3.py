"""Derive the references of task set v3 with the determinant oracle and check tanabesugano 2.1.0 against them.

    uv run --frozen python tools/references/derive_v3.py [--jobs N] [--only ID ...] [--out DIR]

For every slot of slots_v3.py: the oracle fit of exactly what the prompt states (oracle_fit.py), every minimum within
the search box, the Jacobian rank per parameter, which required parameters the bands determine (rules J-rank and
M-minima; for a spurious-band slot also L-drop, when leave-one-out does not single out the injected band), the
tolerance per parameter, the reference; then the result of the package's `ts_fit_spectrum` (served by
`tanabesugano-mcp` of this environment) on the same bands, with its *_source fields, and whether it agrees with the
oracle within the tolerance. A disagreement is a finding and is listed; nothing is tuned to remove it.

Writes DIR/references.jsonl (one record per slot, in slot order) and DIR/references.csv (one summary row per slot);
DIR defaults to src/tsbench/data/tasks/v3. Deterministic: seeded draws, fixed grids, sorted output.

Tolerance (relative, per parameter): max(floor[p], propagated / |value|), floor DEFAULT_TOL for synthetic bands and
LIT_TOL for literature bands, where propagated is the worst-case
change of the parameter when every band moves by its precision plus the absolute oracle residual of that band,
through the pseudo-inverse of the oracle Jacobian at the global minimum. Band precision: half the rounding step of a
synthetic band (5 cm-1), for a literature band half the printed step of its source's values but at least
slots_v3.LIT_PRECISION, the stated standard uncertainty where the prompt states
one. A series takes the largest tolerance of its members.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import oracle_fit as of  # noqa: E402
import slots_v3  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "src" / "tsbench" / "data" / "tasks" / "v3"
DEFAULT_TOL = {"Dq": 0.02, "B": 0.05, "C": 0.10}   # floor of a synthetic task
LIT_TOL = {"Dq": 0.05, "B": 0.10, "C": 0.15}       # floor of a task with literature bands (broad, printed maxima)
SPURIOUS_MARGIN = 5.0        # the injected band must be the unique best drop: next drop RMSE >= 5 x (best + precision)
ESTIMATOR = ("unweighted least squares over all listed bands; unassigned bands matched to distinct levels by the "
             "optimal assignment; |delta(2S+1)| <= 2 from the ground")


def tol_of(p: str, value: float, propagated: float, floors: dict = DEFAULT_TOL) -> float:
    if not math.isfinite(propagated):
        return math.inf
    return max(floors[p], propagated / abs(value)) if value else floors[p]


def floors_of(spec: dict) -> dict:
    """The tolerance floor of a slot: LIT_TOL where its bands are literature bands (a series or interval task too)."""
    return LIT_TOL if spec.get("literature") else DEFAULT_TOL


def literature_reason(spec: dict) -> str:
    units = spec.get("members") or [spec]
    steps = ", ".join(sorted({f"{u['printed_step_cm1']} cm-1" for u in units}))
    precs = ", ".join(sorted({f"{u['precision'][0]:.0f} cm-1" for u in units if u["precision"]}))
    return (f"literature bands ({spec['band_source']}): printed to {steps}, band precision {precs} (half the printed "
            f"step, at least {slots_v3.LIT_PRECISION:.0f} cm-1); floor Dq 5 %, B 10 %, C 15 %")


def rules_text(rules) -> list[str]:
    return [f"{r[1]}#{r[2]}" if r[0] == "level" else r[0] for r in rules]


def free_of(spec) -> tuple[str, ...]:
    return ("Dq", "B") if "C_over_B" in spec["fixed"] else ("Dq", "B", "C")


def model_of(spec, bands=None, rules=None) -> of.Model:
    return of.Model(spec["d"], spec["geometry"], tuple(float(b) for b in (bands or spec["bands"])),
                    tuple(rules or spec["rules"]), free_of(spec), dict(spec["fixed"]), spec["spin"])


def fit_block(model: of.Model, precision, required, floors: dict = DEFAULT_TOL) -> dict:
    """Search, identifiability, tolerance and reference for one model."""
    minima, plateaus = of.search(model)
    if not minima:
        return {"minima": [], "n_plateaus": plateaus, "error": "no minimum: no admissible assignment in the box"}
    g = minima[0]
    idf = of.identifiability(model, minima, precision, lambda p, v, prop: tol_of(p, v, prop, floors))
    gvals = g.values(model)
    tolerance, reasons, reference = {}, [], {}
    for p in of.PARAMS:
        if p not in model.free:
            reference[p] = None
            tolerance[p] = None
            continue
        prop = idf.propagated_abs[p]
        t = tol_of(p, gvals[p], prop, floors)
        determined = p not in idf.undetermined
        reference[p] = round(gvals[p], 2) if determined else None
        tolerance[p] = round(t, 4) if determined and p in required else None
        if p in required and determined:
            pct = 100 * prop / abs(gvals[p])
            src = ("propagated" if t > floors[p] else
                   "default (propagation gives less)" if floors is DEFAULT_TOL else
                   "literature floor (propagation gives less)")
            reasons.append(f"{p} {100 * t:.1f} % = {src}; propagated {pct:.2f} %")
    return {
        "minima": [m.as_dict(model) for m in minima], "n_plateaus": plateaus, "global": g.as_dict(model),
        "jacobian": {"singular_values": [round(v, 6) for v in idf.singular_values], "rank": idf.rank,
                     "free": list(model.free), "null_params": idf.null_params},
        "band_error_cm1": [round(e, 3) for e in idf.band_error_cm1],
        "propagated_abs_cm1": {p: (round(v, 3) if math.isfinite(v) else None) for p, v in idf.propagated_abs.items()},
        "undetermined_all": idf.undetermined, "rival_minima": [minima[i].as_dict(model) for i in idf.rival_minima],
        "precision_diagnostic": idf.precision_diagnostic,
        "undetermined": [p for p in required if p in idf.undetermined or p not in model.free],
        "reference": reference, "tolerance": tolerance, "tolerance_reason": "; ".join(reasons),
        "_g": g,
    }


def _with_literature(spec: dict, rec: dict) -> dict:
    """State a literature task's source, printed step and band precision in its tolerance_reason."""
    rec["literature"] = bool(spec.get("literature"))
    if rec["literature"]:
        rec["printed_step_cm1"] = sorted({u["printed_step_cm1"] for u in (spec.get("members") or [spec])})
        rec["tolerance_reason"] = "; ".join([(rec.get("tolerance_reason") or "").strip() or
                                             "no determined parameter is judged", literature_reason(spec)])
    return rec


def derive_oracle(spec: dict) -> dict:
    """Everything of one slot that comes from the oracle."""
    o = of.load_oracle()
    rec = {"id": spec["id"], "split": spec["split"], "class": spec["class"], "kind": spec["kind"],
           "answer_schema": spec["answer_schema"], "system": spec["system"], "d_count": spec["d"],
           "geometry": spec["geometry"], "spin_state": spec["spin"], "bands_cm1": spec["bands"],
           "band_rules": rules_text(spec["rules"]), "band_precision_cm1": spec["precision"],
           "band_source": spec["band_source"], "study1_id": spec["study1_id"], "required": spec["required"],
           "fixed": spec["fixed"], "truth": spec.get("truth"), "prompt": spec["prompt"],
           "oracle": {"sha256": o.sha256, "file": of.ORACLE_REL, "tag": of.ORACLE_TAG, "commit": o.checkout_commit},
           "estimator": ESTIMATOR, "admissible_region": of.admissible_region(), "notes": []}
    if spec.get("reference_note"):
        rec["reference_note"] = spec["reference_note"]
    kind = spec["kind"]
    if kind == "oos":
        rec.update(reference={p: None for p in of.PARAMS}, tolerance={p: None for p in of.PARAMS},
                   undetermined=[], expect_out_of_scope=True, reference_rule="out of scope",
                   tolerance_reason="out of scope: no parameter is judged")
        return rec
    if kind == "jahn_teller":
        return _jahn_teller(spec, rec)
    if kind == "series":
        members, tol = [], {p: None for p in of.PARAMS}
        for m in spec["members"]:
            blk = fit_block(model_of(spec, m["bands"], m["rules"]), m["precision"], spec["required"],
                            floors_of(spec))
            blk.pop("_g", None)
            members.append({"id": m["id"], "system": m["system"], "bands_cm1": m["bands"],
                            "band_rules": rules_text(m["rules"]), "truth": m.get("truth"), **blk})
            for p in spec["required"]:
                if blk.get("tolerance", {}).get(p) is not None:
                    tol[p] = max(tol[p] or 0.0, blk["tolerance"][p])
        undet = sorted({p for m in members for p in m.get("undetermined", [])}, key=of.PARAMS.index)
        refs = [{"id": m["id"], **{p: m.get("reference", {}).get(p) for p in of.PARAMS}} for m in members]
        ranked = sorted(refs, key=lambda r: r[spec["rank_by"]] if r[spec["rank_by"]] is not None else math.inf)
        rec.update(members=members, reference={p: None for p in of.PARAMS}, tolerance=tol, undetermined=undet,
                   reference_series=refs, rank_by=spec["rank_by"], expect_out_of_scope=False,
                   reference_order=[r["id"] for r in ranked],
                   tolerance_reason="largest member tolerance: " + " | ".join(
                       f"{m['id']}: {m.get('tolerance_reason', '')}" for m in members))
        return _with_literature(spec, rec)
    bands, rules, precision = list(spec["bands"]), list(spec["rules"]), list(spec["precision"])
    if spec.get("unfitted"):  # bands the prompt lists that the reference does not fit, each with its reason
        drop = spec["unfitted"]
        rec["unfitted_bands"] = [{"band_cm1": bands[i], "rule": rules_text([rules[i]])[0], "reason": drop[i]}
                                 for i in sorted(drop)]
        keep = [i for i in range(len(bands)) if i not in drop]
        bands, rules, precision = [bands[i] for i in keep], [rules[i] for i in keep], [precision[i] for i in keep]
    if kind == "spurious":
        loo = rec["leave_one_out"] = leave_one_out(spec, bands, rules, precision)
        if not (loo["unique_by_margin"] and loo["is_injected"]):
            rec["notes"].append("ambiguous spurious band: the best drop is not the injected band by a clear margin")
        j = bands.index(loo["best_drop_cm1"])
        bands, rules, precision = ([x for i, x in enumerate(v) if i != j] for v in (bands, rules, precision))
    model = model_of(spec, bands, rules)
    blk = fit_block(model, precision, spec["required"], floors_of(spec))
    g = blk.pop("_g", None)
    rec["fitted_bands_cm1"] = bands
    rec.update(blk)
    rec["expect_out_of_scope"] = False
    if kind == "spurious" and not (rec["leave_one_out"]["unique_by_margin"] and rec["leave_one_out"]["is_injected"]):
        # the injected band is not singled out: the fit after the best drop is no reference
        for p in spec["required"]:
            rec["undetermined_all"].setdefault(p, "L-drop")
            rec["reference"][p] = rec["tolerance"][p] = None
        rec["undetermined"] = list(spec["required"])
        rec["tolerance_reason"] = ""
    if g is not None and kind == "interval_mc":
        rng = np.random.default_rng([slots_v3.SEED, spec["index"], 7])
        rec["reference_interval"] = {p: {k: round(v, 2) for k, v in iv.items()}
                                     for p, iv in of.interval_mc(model, g, spec["sigma"], rng).items()
                                     if p in spec["required"] and p not in rec["undetermined"]}
        rec["interval_rule"] = f"central {of.INTERVAL_COVERAGE:.0%} of {of.MC_DRAWS} draws, bands N(0, stated sigma)"
    if g is not None and kind == "interval_hull":
        pts = np.array([of.refit(model, g, hb) for hb in spec["hull"]])
        rec["hull_fits"] = [{"bands_cm1": hb, **{p: round(float(v), 2) for p, v in zip(model.free, x, strict=True)}}
                            for hb, x in zip(spec["hull"], pts, strict=True)]
        rec["reference_interval"] = {p: {"low": round(float(pts[:, k].min()), 2),
                                         "high": round(float(pts[:, k].max()), 2)}
                                     for k, p in enumerate(model.free)
                                     if p in spec["required"] and p not in rec["undetermined"]}
        rec["interval_rule"] = "hull of the oracle fits over the stated band values; reference point at their middle"
        for p, iv in rec["reference_interval"].items():
            if not iv["low"] <= rec["reference"][p] <= iv["high"]:
                rec["notes"].append(f"reference {p} outside its hull interval")
    return _with_literature(spec, rec)


def _jahn_teller(spec: dict, rec: dict) -> dict:
    """One Jahn-Teller-split band (maximum and shoulder): 10 Dq lies between the barycentre of the two and the maximum,
    each edge widened by the literature floor of Dq (LIT_TOL, 5 %); B is undetermined (one band, rule single-band). The
    reference is the middle of that Dq interval and the tolerance its half width, so the scorer's point rule accepts
    exactly the interval. No oracle fit: the band is the one-electron excitation 10 Dq of d9 and high-spin d4."""
    shoulder, maximum = spec["jt_band"]["shoulder_cm1"], spec["jt_band"]["maximum_cm1"]
    barycentre = (shoulder + maximum) / 2
    floor = LIT_TOL["Dq"]
    low, high = (1 - floor) * barycentre / 10, (1 + floor) * maximum / 10
    ref = (low + high) / 2
    rec.update(
        reference={"Dq": ref, "B": None, "C": None},
        tolerance={"Dq": (high - low) / (high + low), "B": None, "C": None},
        undetermined=["B"], undetermined_all={"B": "single-band"}, expect_out_of_scope=False,
        jahn_teller={"shoulder_cm1": shoulder, "maximum_cm1": maximum, "barycentre_cm1": barycentre,
                     "dq_interval_cm1": [low, high], "widening": floor},
        tolerance_reason=(f"Jahn-Teller-split single band: 10 Dq between the barycentre of maximum and shoulder "
                          f"({barycentre:.0f} cm-1) and the maximum ({maximum:.0f} cm-1), each edge widened by the "
                          f"literature floor of {100 * floor:.0f} %: Dq from {low:.2f} to {high:.2f} cm-1 (reference "
                          f"the middle, tolerance the half width); B undetermined (one band)"))
    return rec


def leave_one_out(spec: dict, bands, rules, precision) -> dict:
    """Fit the bands of a spurious-band slot once without each band in turn. The best drop must be the injected band
    and unique by SPURIOUS_MARGIN: the next drop's RMSE is at least SPURIOUS_MARGIN x (best RMSE + RMS precision)."""
    drops = []
    for j in range(len(bands)):
        kb = [b for i, b in enumerate(bands) if i != j]
        mins, _ = of.search(model_of(spec, kb, [r for i, r in enumerate(rules) if i != j]))
        drops.append({"dropped_cm1": bands[j], "rmse_cm1": round(mins[0].rmse_cm1, 3) if mins else None})
    ok = sorted((d for d in drops if d["rmse_cm1"] is not None), key=lambda d: d["rmse_cm1"])
    best, second = ok[0], (ok[1] if len(ok) > 1 else None)
    prec = float(np.sqrt(np.mean(np.asarray(precision) ** 2)))
    unique = second is None or second["rmse_cm1"] >= SPURIOUS_MARGIN * (best["rmse_cm1"] + prec)
    return {"drops": drops, "best_drop_cm1": best["dropped_cm1"], "injected_cm1": spec["spurious"],
            "unique_by_margin": bool(unique), "is_injected": best["dropped_cm1"] == spec["spurious"]}


# ---------------------------------------------------------------- the package
def package_args(spec: dict, rec: dict, bands, rules, spin: str, b_ref) -> dict:
    labels = [f"{r[1]}#{r[2]}" if r[0] == "level" else None for r in rules]
    forbidden = any(r[0] in ("forbidden", "any", "lowest_forbidden") for r in rules) or any(
        lev and not lev.startswith(str(of.multiplicity((rec.get("global") or {}).get("ground", "0_x")))) for lev in
        labels)
    args = {"d_count": spec["d"], "observed_peaks_cm1": [float(b) for b in bands], "geometry": spec["geometry"],
            "include_spin_forbidden": bool(forbidden), "spin_state": spin}
    if any(labels):
        args["band_labels"] = labels
    if "C_over_B" in spec["fixed"] and b_ref is not None:
        args["C"] = round(spec["fixed"]["C_over_B"] * b_ref, 3)
        args["fit_c"] = False
    else:  # C free exactly where the oracle fits it and the bands depend on it
        null = (rec.get("jacobian") or {}).get("null_params")
        args["fit_c"] = null is not None and "C" not in null
    return args


async def _session(calls: list[dict]) -> tuple[dict, list]:
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    from tsbench.run import runner

    cmd = runner.find_mcp_command()
    out = []
    with open("/dev/null", "w", encoding="utf-8") as errlog:
        async with stdio_client(StdioServerParameters(command=cmd, args=[]), errlog=errlog) as (r, w):
            async with ClientSession(r, w) as session:
                init = await session.initialize()
                for args in calls:
                    res = await session.call_tool("ts_fit_spectrum", args)
                    body = res.structuredContent or {}
                    body = body.get("result", body) if isinstance(body, dict) else {}
                    if res.isError or not body:
                        text = " ".join(getattr(c, "text", "") for c in res.content)[:400]
                        out.append({"error": text or "no structured result"})
                    else:
                        out.append(body)
    return {"server": init.serverInfo.name, "version": init.serverInfo.version}, out


KEEP = ("fitted_Dq", "fitted_B", "fitted_C", "Dq_source", "B_source", "C_source", "Dq_estimator", "Dq_convention",
        "rmse_cm1", "minima", "assumptions", "warnings", "band_assignments", "c_fitted")


def package_compare(specs: list[dict], recs: list[dict]) -> None:
    """Fill rec["package_210"] for every slot: one call per spin state tried, the lower RMSE kept."""
    plan = []
    for spec, rec in zip(specs, recs, strict=True):
        if spec["kind"] in ("oos", "jahn_teller"):  # no fit of the oracle to compare the package with
            continue
        units = ([(m["id"], m["fitted_bands"], m["rules"], m) for m in _series_units(spec, rec)]
                 if spec["kind"] == "series" else
                 [(None, rec.get("fitted_bands_cm1", spec["bands"]), _kept_rules(spec, rec), rec)])
        for uid, bands, rules, src in units:
            sides = [spec["spin"]] if spec["spin"] else (["high", "low"] if 4 <= spec["d"] <= 7 else ["high"])
            b_ref = (src.get("reference") or {}).get("B")
            variants = [("as_stated", rules)]
            glob = (src.get("global") or {}).get("levels")
            if glob and any(r[0] != "level" for r in rules):
                variants.append(("oracle_assignment", [("level", *lev.split("#")[:1], int(lev.split("#")[1]))
                                                       for lev in glob]))
            for variant, vrules in variants:
                for side in sides:
                    plan.append((rec, uid, variant, side, package_args(spec, src, bands, vrules, side, b_ref)))
    info, results = asyncio.run(_session([a for *_x, a in plan]))
    for rec in recs:
        rec["package_210"] = {"server": info, "units": {}}
    for (rec, uid, variant, side, args), res in zip(plan, results, strict=True):
        unit = rec["package_210"]["units"].setdefault(uid or "task", {"tries": [], "diagnostic_tries": []})
        unit["tries" if variant == "as_stated" else "diagnostic_tries"].append(
            {"spin_state": side, "args": args,
             "result": {k: res.get(k) for k in KEEP if k in res} if "error" not in res else res})
    for spec, rec in zip(specs, recs, strict=True):
        _agreement(spec, rec)


def _kept_rules(spec, rec):
    kept = rec.get("fitted_bands_cm1", spec["bands"])
    pool = list(zip(spec["bands"], spec["rules"], strict=True))
    out = []
    for b in kept:
        k = next(i for i, (bb, _r) in enumerate(pool) if bb == b)
        out.append(pool.pop(k)[1])
    return out


def _series_units(spec, rec):
    out = []
    for m in spec["members"]:
        member = next(x for x in rec["members"] if x["id"] == m["id"])
        out.append({"id": m["id"], "fitted_bands": m["bands"], "rules": m["rules"],
                    "reference": member.get("reference"), "jacobian": member.get("jacobian"),
                    "global": member.get("global")})
    return out


def _agreement(spec: dict, rec: dict) -> None:
    pkg = rec.get("package_210")
    if not pkg or not pkg["units"]:
        return
    findings, assignment = [], {}
    for uid, unit in pkg["units"].items():
        unit["needs_oracle_assignment"] = False
        ok_tries = [t for t in unit["tries"] if "error" not in t["result"]]
        best = min(ok_tries, key=lambda t: t["result"].get("rmse_cm1", math.inf)) if ok_tries else None
        unit["chosen_spin_state"] = best["spin_state"] if best else None
        if spec["kind"] == "series":
            member = next(m for m in rec["members"] if m["id"] == uid)
            ref, tol, undet = member.get("reference") or {}, rec["tolerance"], member.get("undetermined", [])
        else:
            ref, tol, undet = rec.get("reference") or {}, rec.get("tolerance") or {}, rec.get("undetermined", [])
        if best is None:
            msg = unit["tries"][0]["result"].get("error", "")
            unit["agree"] = False
            findings.append(f"{uid or 'task'}: package error: {msg[:200]}")
            continue
        res = best["result"]
        diffs = {}
        for p in spec["required"]:
            if p in undet or ref.get(p) is None:
                continue
            got = res.get(f"fitted_{p}")
            if got is None:
                diffs[p] = None
                continue
            got = abs(got) if p == "Dq" and spec["geometry"] == "Td" else got
            diffs[p] = round((got - ref[p]) / abs(ref[p]), 5)
        unit["rel_diff"] = diffs
        diag = [t for t in unit["diagnostic_tries"] if "error" not in t["result"]]
        if diag:  # the package told the oracle's assignment: separates an assignment from a numerical difference
            dtry = min(diag, key=lambda t: t["result"].get("rmse_cm1", math.inf))
            dbest = dtry["result"]
            unit["rel_diff_with_oracle_assignment"] = {
                p: (round(((abs(dbest[f"fitted_{p}"]) if p == "Dq" and spec["geometry"] == "Td"
                            else dbest[f"fitted_{p}"]) - ref[p]) / abs(ref[p]), 5)
                    if dbest.get(f"fitted_{p}") is not None else None) for p in diffs}
        bad = {p: d for p, d in diffs.items() if d is None or abs(d) > (tol.get(p) or 0)}
        # the package's own verdict per required parameter (its *_source) against the oracle's
        # ("default": C held at the package default, i.e. not determined from the bands)
        verdicts = {q: res.get(f"{q}_source") for q in spec["required"]}
        unit["package_verdict"] = verdicts
        if diag:
            unit["package_verdict_with_oracle_assignment"] = {q: dbest.get(f"{q}_source") for q in spec["required"]}
        not_det = ("undetermined", "default")
        with_labels = unit.get("package_verdict_with_oracle_assignment") or {}
        verdict_bad = [f"{q} {'undetermined' if q in undet else 'determined'} by the oracle, package "
                       f"{verdicts[q]!r}" + (f" (with the oracle's assignment {with_labels[q]!r})" if q in with_labels
                                             else "")
                       for q in spec["required"] if (q in undet) != (verdicts[q] in not_det)]
        # determined by the oracle, not determined by the package from the bands alone, fitted once the package is
        # told the oracle's assignment: the reference needs that assignment (its arguments are kept)
        unit["needs_oracle_assignment"] = any(
            q not in undet and verdicts[q] in not_det and with_labels.get(q) == "fitted" for q in spec["required"])
        if unit["needs_oracle_assignment"]:
            assignment[uid] = dtry["args"]
        unit["n_compared"] = len(diffs) + sum(q in undet for q in spec["required"])
        unit["agree"] = not bad and not verdict_bad
        if unit["n_compared"] == 0:
            unit["agree"] = None
            unit["comparison"] = "nothing compared: no required parameter"
        if verdict_bad:
            findings.append(f"{uid or 'task'}: " + "; ".join(verdict_bad))
        if bad:
            with_oracle = unit.get("rel_diff_with_oracle_assignment") or {}
            findings.append(f"{uid or 'task'}: " + ", ".join(
                f"{p} {('missing' if d is None else f'{100 * d:+.2f} %')} vs tolerance "
                f"{100 * (tol.get(p) or 0):.1f} %" + (
                    f" (with the oracle's assignment {100 * with_oracle[p]:+.2f} %)"
                    if with_oracle.get(p) is not None else "") for p, d in bad.items()))
    pkg["agree"] = (None if all(u.get("agree") is None for u in pkg["units"].values())
                    else all(u.get("agree") is not False for u in pkg["units"].values()))
    pkg["findings"] = findings
    pkg["needs_oracle_assignment"] = bool(assignment)
    pkg["oracle_assignment"] = assignment


# ---------------------------------------------------------------- output
def summary_row(rec: dict) -> dict:
    pkg = rec.get("package_210") or {}
    ref = rec.get("reference") or {}
    if rec["kind"] == "series":
        ref_text = " | ".join(f"{m['id']}: " + ", ".join(f"{p} {m[p]}" for p in rec["required"])
                              for m in rec["reference_series"])
    else:
        ref_text = ", ".join(f"{p} {ref.get(p)}" for p in rec["required"]) or "-"
    tol = rec.get("tolerance") or {}
    return {"slot": rec["id"], "split": rec["split"], "class": rec["class"], "d": rec["d_count"],
            "geometry": rec["geometry"], "system": rec["system"] or "synthetic", "required": " ".join(rec["required"]),
            "undetermined": " ".join(rec.get("undetermined", [])),
            "rule": "; ".join(f"{p}: {r}" for p, r in sorted((rec.get("undetermined_all") or {}).items(),
                                                             key=lambda kv: of.PARAMS.index(kv[0]))) or "-",
            "reference": ref_text,
            "tolerance": ", ".join(f"{p} {100 * tol[p]:.1f}%" for p in rec["required"] if tol.get(p)) or "-",
            "global_rmse_cm1": (rec.get("global") or {}).get("rmse_cm1", ""),
            "n_minima": len(rec.get("minima", [])), "rivals": len(rec.get("rival_minima", [])),
            "package_agrees": pkg.get("agree", ""), "package_findings": " / ".join(pkg.get("findings", [])),
            "notes": " / ".join(rec.get("notes", [])), "oracle_sha256": rec["oracle"]["sha256"][:12]}


def write_summary(path: pathlib.Path, recs: list[dict]) -> list[dict]:
    """references.csv: one summary row per record (parameters always in the order Dq, B, C)."""
    rows = [summary_row(r) for r in recs]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    ap.add_argument("--no-package", action="store_true")
    ap.add_argument("--agreement-only", action="store_true",
                    help="recompute the package agreement in DIR/references.jsonl from its stored results")
    ap.add_argument("--summary-only", action="store_true",
                    help="rewrite DIR/references.csv from DIR/references.jsonl and stop")
    ap.add_argument("--package-only", action="store_true",
                    help="keep the oracle part of DIR/references.jsonl and redo only the package comparison")
    args = ap.parse_args(argv)
    if args.agreement_only:  # the agreement from the stored package results, no new call
        specs_by_id = {s["id"]: s for s in slots_v3.slots()}
        recs = [json.loads(ln) for ln in (args.out / "references.jsonl").read_text(encoding="utf-8").splitlines() if ln]
        for rec in recs:
            if rec.get("package_210"):
                _agreement(specs_by_id[rec["id"]], rec)
        with open(args.out / "references.jsonl", "w", encoding="utf-8") as fh:
            for rec in recs:
                fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")
        write_summary(args.out / "references.csv", recs)
        return 0
    if args.summary_only:
        recs = [json.loads(ln) for ln in (args.out / "references.jsonl").read_text(encoding="utf-8").splitlines() if ln]
        write_summary(args.out / "references.csv", recs)
        return 0
    specs = [s for s in slots_v3.slots() if not args.only or s["id"] in args.only]
    if args.package_only:
        old = {json.loads(ln)["id"]: json.loads(ln) for ln in
               (args.out / "references.jsonl").read_text(encoding="utf-8").splitlines() if ln}
        recs = [{k: v for k, v in old[s["id"]].items() if k != "package_210"} for s in specs]
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            recs = list(pool.map(derive_oracle, specs))
    if not args.no_package:
        package_compare(specs, recs)
    args.out.mkdir(parents=True, exist_ok=True)
    stem = "references" if not args.only else "references.partial"
    with open(args.out / f"{stem}.jsonl", "w", encoding="utf-8") as fh:
        for rec in recs:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")
    rows = write_summary(args.out / f"{stem}.csv", recs)
    for r in rows:
        print(r["slot"], r["rule"], r["reference"], r["tolerance"], "pkg", r["package_agrees"], r["package_findings"],
              r["notes"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

