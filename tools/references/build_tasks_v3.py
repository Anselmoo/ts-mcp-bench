"""Build task set v3 (src/tsbench/data/tasks/v3/tasks.jsonl and tasks.sha256) from the reference records.

    uv run --frozen python tools/references/build_tasks_v3.py [--dir DIR]

Reads DIR/references.jsonl (derive_v3.py) and writes one task record per slot with the fields the v3 scorer reads
(tsbench.tasks.v3) plus provenance. The identifiability rule decides a task's class: a task outside K5 whose bands
leave a required parameter undetermined moves to K5_undetermined (`moved_from` names the class of its slot); every
move is printed. A record that the v3 check refuses stops the build.

tasks.sha256 holds the file hash and one hash per split, both defined as for task set v2 (tsbench.tasks.verify).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from tsbench.score.numeric import INTERVAL_WIDTH_FACTOR  # noqa: E402
from tsbench.tasks import SPLITS, v3  # noqa: E402

DEFAULT_DIR = ROOT / "src" / "tsbench" / "data" / "tasks" / "v3"
PARAMS = ("Dq", "B", "C")
# the splits whose series members carry propagated_abs_cm1: the pilot records stay byte-identical to those the pilot
# and the calibration ran (their pilot plan ids and task hash); the scorer judges the same pairs there by its fallback
PROPAGATED_SPLITS = ("confirmatory",)


def task_of(ref: dict) -> tuple[dict, str | None]:
    """(task record, the move made or None)."""
    required, undet = list(ref["required"]), list(ref.get("undetermined") or [])
    determined = [p for p in required if p not in undet]
    reference = {p: (ref["reference"].get(p) if p in determined and ref["kind"] != "series" else None)
                 for p in PARAMS}
    tolerance = {p: (ref["tolerance"].get(p) if p in determined else None) for p in PARAMS}
    cls, move = ref["class"], None
    if undet and cls != "K5_undetermined":
        cls = "K5_undetermined"
        move = f"{ref['id']}: {ref['class']} -> K5_undetermined ({', '.join(undet)} undetermined)"
    t = {
        "id": ref["id"], "split": ref["split"], "class": cls, "answer_schema": ref["answer_schema"],
        "prompt": ref["prompt"], "d_count": ref["d_count"], "geometry": ref["geometry"],
        "bands_cm1": ref["bands_cm1"], "required": required, "undetermined": undet, "reference": reference,
        "tolerance": tolerance,
        "tolerance_reason": (ref.get("tolerance_reason") or "").strip() or (
            "no determined parameter is judged" if not determined else "default"),
        "expect_out_of_scope": bool(ref["expect_out_of_scope"]), "oracle_sha256": ref["oracle"]["sha256"],
        "band_source": ref["band_source"], "system": ref.get("system"), "study1_id": ref.get("study1_id"),
        "spin_state": ref.get("spin_state"), "band_labels": ref.get("band_rules") or None,
        "C_given": (ref.get("fixed") or {}).get("C_over_B"),
        "reference_rule": "; ".join([("; ".join(f"{p}: {r}" for p, r in (ref.get("undetermined_all") or {}).items())
                                      or ("out of scope" if ref["expect_out_of_scope"] else "determined")),
                                     *([ref["reference_note"]] if ref.get("reference_note") else [])]),
        "oracle": {k: ref["oracle"][k] for k in ("file", "tag", "commit")},
        "admissible_region": ref["admissible_region"],
        "package_210": {k: (ref.get("package_210") or {}).get(k, d) for k, d in
                        (("agree", None), ("findings", []), ("needs_oracle_assignment", False),
                         ("oracle_assignment", {}))},
    }
    if move:
        t["moved_from"] = ref["class"]
    if ref["answer_schema"] == "interval_v3":
        t["reference_interval"] = {p: iv for p, iv in ref["reference_interval"].items() if p in determined}
        t["interval_width_factor"] = INTERVAL_WIDTH_FACTOR
        t["sigma_cm1"] = ref["band_precision_cm1"] if ref["kind"] == "interval_mc" else None
        for p in determined:  # the interval is judged against the reference point
            t["reference"][p] = ref["reference"][p]
    if ref["answer_schema"] == "series_v3":
        t["reference_series"] = [{"id": m["id"], **{p: (m.get(p) if p in determined else None) for p in PARAMS}}
                                 for m in ref["reference_series"]]
        if ref["split"] in PROPAGATED_SPLITS:
            # each member with the propagated absolute uncertainty (cm-1) of its determined parameters, which the
            # scorer reads to decide which pairs of members the order judges (numeric.series_order_pairs)
            members = {m["id"]: m for m in ref.get("members") or []}
            for m in t["reference_series"]:
                unc = (members.get(m["id"]) or {}).get("propagated_abs_cm1") or {}
                m["propagated_abs_cm1"] = {p: (unc.get(p) if p in determined else None) for p in PARAMS}
        t["rank_by"] = ref["rank_by"]
    return t, move


def split_hash(records: list[dict], split: str) -> str:
    text = "\n".join(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in records if r["split"] == split)
    return hashlib.sha256((text + "\n").encode("utf-8")).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=pathlib.Path, default=DEFAULT_DIR)
    a = ap.parse_args(argv)
    refs = [json.loads(ln) for ln in (a.dir / "references.jsonl").read_text(encoding="utf-8").splitlines() if ln]
    tasks, moves, bad = [], [], []
    for ref in refs:
        t, move = task_of(ref)
        tasks.append(t)
        if move:
            moves.append(move)
        problems = v3.record_problems(t)
        if problems:
            bad.append(f"{t['id']}: {'; '.join(problems)}")
    if bad:
        print("records the v3 check refuses:\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    text = "".join(json.dumps(t, sort_keys=True, ensure_ascii=False) + "\n" for t in tasks)
    (a.dir / "tasks.jsonl").write_text(text, encoding="utf-8")
    lines = [f"{hashlib.sha256(text.encode('utf-8')).hexdigest()}  tasks.jsonl"]
    lines += [f"{split_hash(tasks, s)}  {s}" for s in SPLITS]
    (a.dir / "tasks.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for s in SPLITS:
        print(f"{s}: {sum(t['split'] == s for t in tasks)} tasks")
    print("moves:" if moves else "moves: none")
    for m in moves:
        print("  " + m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
