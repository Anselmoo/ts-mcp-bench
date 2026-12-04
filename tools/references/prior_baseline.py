"""Which v3 tasks a no-fit heuristic would pass: a baseline for the tolerances of task set v3.

    uv run --frozen python tools/references/prior_baseline.py [--dir DIR] [--out CSV]

Two heuristics, each judged with the scorer's own point rule (`tsbench.score.numeric._point_ok`, the task's relative
tolerance) against the task's reference; tolerances are not changed:

(a) C prior: C = 4.3 x B with B at its reference value. Judged for every task (or series member) whose C is required
    and determined.
(b) No fit: Dq = nu1 / 10 and B = 0.8 x B0, with nu1 the lowest band the prompt calls spin-allowed (an "allowed" band,
    or one assigned to a level of the ground multiplicity; the lowest listed band where the prompt says nothing about
    spin) and B0 the free-ion B of the metal ion (FREE_ION_B: Figgis & Hitchman, Ligand Field Theory and Its
    Applications, Wiley-VCH 2000, ISBN 0-471-31776-4, Table 5.3, p. 105). Judged where a determined parameter is
    required and the record names a system whose ion is in that table; synthetic tasks name no ion and are not judged
    by (b). A required determined C is set to 4.3 x B there.

Writes one row per task (one per member of a series task) to CSV (default tools/references/prior_baseline.csv) and
prints the pass counts per split and class. Reads DIR/tasks.jsonl and DIR/references.jsonl (DIR defaults to
src/tsbench/data/tasks/v3).
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import re
import sys
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tsbench.score.numeric import _point_ok  # noqa: E402

DEFAULT_DIR = ROOT / "src" / "tsbench" / "data" / "tasks" / "v3"
DEFAULT_OUT = pathlib.Path(__file__).resolve().parent / "prior_baseline.csv"
C_OVER_B = 4.3
B_FRACTION = 0.8
# free-ion B (cm-1) by element and charge, as printed in Figgis & Hitchman, Ligand Field Theory and Its Applications
# (Wiley-VCH, New York 2000, ISBN 0-471-31776-4), Table 5.3, p. 105: the first transition series (from Brorson and
# Schaffer), charge columns 1+ to 4+; a dash in the table is no entry here
FIGGIS_TABLE_5_3 = {"Ti": (583.0, 714.0, None, None), "V": (585.0, 760.0, 886.0, None),
                    "Cr": (655.0, 796.0, 933.0, 1038.0), "Mn": (680.0, 859.0, 950.0, 1088.0),
                    "Fe": (764.0, 897.0, 1029.0, 1122.0), "Co": (798.0, 989.0, 1080.0, 1185.0),
                    "Ni": (1040.0, 1042.0, 1149.0, 1238.0), "Cu": (1220.0, 1240.0, None, None)}


def ion_label(ion: str) -> str:
    """'Cu1+' -> 'Cu+' (the spelling of `ion_of`); other labels unchanged."""
    return ion.replace("1+", "+") if ion.endswith("1+") and not ion[-3:-2].isdigit() else ion


FREE_ION_B = {ion_label(f"{el}{q}+"): b for el, row in FIGGIS_TABLE_5_3.items()
              for q, b in enumerate(row, start=1) if b is not None}
FREE_ION_SOURCE = ("Figgis & Hitchman, Ligand Field Theory and Its Applications (Wiley-VCH 2000, ISBN 0-471-31776-4), "
                   "Table 5.3, p. 105")
GROUP = {"Ti": 4, "V": 5, "Cr": 6, "Mn": 7, "Fe": 8, "Co": 9, "Ni": 10, "Cu": 11}
METAL = re.compile(r"(Ti|V|Cr|Mn|Fe|Co|Ni|Cu)(?![a-z])")
PARAMS = ("Dq", "B", "C")


def ion_of(system: str | None, d: int) -> str | None:
    """'[Co(H2O)6]2+' with d7 -> 'Co2+' (charge = group - d count); None without a metal symbol."""
    m = METAL.search(system or "")
    if not m:
        return None
    charge = GROUP[m[1]] - d
    return f"{m[1]}{'' if charge == 1 else charge}+" if charge > 0 else None


def nu1(bands, rules, ground: str | None) -> float:
    """The lowest band the prompt calls spin-allowed, else the lowest band."""
    gm = ground.split("_", 1)[0] if ground else None
    allowed = [b for b, r in zip(bands, rules, strict=True)
               if r in ("allowed", "lowest_allowed") or (gm and "#" in r and r.split("_", 1)[0] == gm)]
    return min(allowed or bands)


def units(task: dict, ref: dict) -> list[dict]:
    """(id, system, bands, rules, ground, reference, tolerance, determined) per judged unit: the task, or each series
    member."""
    required, undet = task["required"], set(task["undetermined"])
    determined = [p for p in required if p not in undet]
    if task["answer_schema"] == "series_v3":
        out = []
        for m, rm in zip(ref["members"], task["reference_series"], strict=True):
            out.append({"id": f"{task['id']}/{m['id']}", "system": m.get("system"), "bands": m["bands_cm1"],
                        "rules": m["band_rules"], "ground": (m.get("global") or {}).get("ground"),
                        "reference": {p: rm.get(p) for p in PARAMS}, "determined": determined})
        return out
    bands = ref["bands_cm1"]  # every band the prompt lists (the heuristic cannot tell an injected band)
    rules = ref.get("band_rules") or ["?"] * len(bands)
    return [{"id": task["id"], "system": task.get("system"), "bands": bands, "rules": rules,
             "ground": (ref.get("global") or {}).get("ground"), "reference": task["reference"],
             "determined": determined}]


def rel(v: float, r: float) -> float:
    return abs(v - r) / abs(r)


def rows(tasks: list[dict], refs: dict[str, dict]) -> list[dict]:
    out = []
    for t in tasks:
        if t["expect_out_of_scope"] or not [p for p in t["required"] if p not in t["undetermined"]]:
            continue
        for u in units(t, refs[t["id"]]):
            ref, det, tol = u["reference"], u["determined"], t["tolerance"]
            row = {"id": u["id"], "split": t["split"], "class": t["class"], "geometry": t["geometry"],
                   "d": t["d_count"], "determined": " ".join(det), "system": u["system"] or "synthetic"}
            if "C" in det and ref.get("B") is not None:
                c = C_OVER_B * ref["B"]
                row.update(a_C=round(c, 1), a_C_rel_err=round(rel(c, ref["C"]), 4),
                           a_C_pass=_point_ok(t, "C", c, ref["C"], tol))
            ion = ion_of(u["system"], t["d_count"]) if u["system"] else None
            row["ion"] = ion or ""
            if ion in FREE_ION_B and ({"Dq", "B"} & set(det)):
                guess = {"Dq": nu1(u["bands"], u["rules"], u["ground"]) / 10, "B": B_FRACTION * FREE_ION_B[ion]}
                guess["C"] = C_OVER_B * guess["B"]
                row.update(B0=FREE_ION_B[ion], nu1=round(10 * guess["Dq"], 1))
                ok = []
                for p in det:
                    row[f"b_{p}"] = round(guess[p], 1)
                    row[f"b_{p}_rel_err"] = round(rel(guess[p], ref[p]), 4)
                    row[f"b_{p}_pass"] = _point_ok(t, p, guess[p], ref[p], tol)
                    ok.append(row[f"b_{p}_pass"])
                row["b_task_pass"] = all(ok)
            out.append(row)
    return out


FIELDS = ["id", "split", "class", "geometry", "d", "system", "ion", "determined", "a_C", "a_C_rel_err", "a_C_pass",
          "B0", "nu1", "b_Dq", "b_Dq_rel_err", "b_Dq_pass", "b_B", "b_B_rel_err", "b_B_pass", "b_C", "b_C_rel_err",
          "b_C_pass", "b_task_pass"]


def summary(table: list[dict]) -> list[str]:
    agg = defaultdict(lambda: [0, 0, 0, 0])  # a judged, a passed, b judged, b passed
    for r in table:
        k = (r["split"], r["class"])
        if "a_C_pass" in r:
            agg[k][0] += 1
            agg[k][1] += bool(r["a_C_pass"])
        if "b_task_pass" in r:
            agg[k][2] += 1
            agg[k][3] += bool(r["b_task_pass"])
    lines = ["split | class | (a) C = 4.3 B passes | (b) no fit passes"]
    for (split, cls), (an, ap, bn, bp) in sorted(agg.items()):
        lines.append(f"{split} | {cls} | {ap}/{an} | {bp}/{bn}")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=pathlib.Path, default=DEFAULT_DIR)
    ap.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    read = lambda name: [json.loads(ln) for ln in (a.dir / name).read_text(encoding="utf-8").splitlines() if ln]  # noqa: E731
    table = rows(read("tasks.jsonl"), {r["id"]: r for r in read("references.jsonl")})
    with open(a.out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    print("\n".join(summary(table)))
    print(f"free-ion B: {FREE_ION_SOURCE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
