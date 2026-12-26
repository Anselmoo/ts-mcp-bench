"""Compare two builds of task set v3 on the fields the scorer reads; exit 1 on any difference.

    python tools/references/compare_graded.py OLD_DIR NEW_DIR

Each DIR holds tasks.jsonl and references.jsonl (the output of rebuild_v3.py --dir DIR, or src/tsbench/data/tasks/v3).
Compared per task id, from tasks.jsonl, every task field the code under src/tsbench/score/ reads:
- reference, reference_interval, reference_series: the reference values (numeric.py and the class scorers);
- tolerance, required, undetermined: what is graded and how closely;
- answer_schema: the answer format the answer is parsed by;
- prompt: what the model was asked (also hashed into the run's prompt_sha256);
- geometry: a Td task compares Dq by absolute value (numeric.py);
- interval_width_factor: the width an interval answer may have (numeric.py);
- rank_by: the parameter whose order across series members is judged (series_order_correct, numeric.py);
- expect_out_of_scope: whether "out of scope" is the correct answer;
- class: the stratum and the scorer the task goes to (score.py);
- d_count: the d-electron count a tool call is checked against (score/tool_use.py, a counted column);
and reference_rule (the rule text the reference follows), plus, from references.jsonl, the literature flag. A test
(tests/tools/test_compare_graded.py) fails when the scorer reads a task field that is not in TASK_FIELDS. A task in
only one of the two builds is a difference. Every other field (a tolerance_reason text, a precision diagnostic, the
package comparison) may differ in the last digits across machines and is not compared: two rebuilds on one machine
give byte-identical files, two on different machines give identical compared fields.

Exit status: 0 identical, 1 a difference (listed), 2 a missing or unreadable file.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

TASK_FIELDS = ("reference", "reference_interval", "reference_series", "tolerance", "reference_rule", "required",
               "undetermined", "answer_schema", "prompt", "geometry", "interval_width_factor", "rank_by",
               "expect_out_of_scope", "class", "d_count")
REFERENCE_FIELDS = ("literature",)


def _records(path: pathlib.Path) -> dict[str, dict]:
    return {r["id"]: r for r in (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                                 if line.strip())}


def graded(build: pathlib.Path) -> dict[str, dict]:
    """{task id: {field: value}} of the graded fields of one build."""
    tasks = _records(build / "tasks.jsonl")
    refs = _records(build / "references.jsonl")
    return {tid: {**{f: t.get(f) for f in TASK_FIELDS},
                  **{f: (refs.get(tid) or {}).get(f) for f in REFERENCE_FIELDS}}
            for tid, t in tasks.items()}


def differences(old: dict[str, dict], new: dict[str, dict], old_name: str = "OLD",
                new_name: str = "NEW") -> list[str]:
    out = []
    for tid in sorted(set(old) | set(new)):
        if tid not in new:
            out.append(f"{tid}: only in {old_name}")
        elif tid not in old:
            out.append(f"{tid}: only in {new_name}")
        else:
            out += [f"{tid}: {f} {json.dumps(old[tid][f], sort_keys=True)} -> {json.dumps(new[tid][f], sort_keys=True)}"
                    for f in (*TASK_FIELDS, *REFERENCE_FIELDS) if old[tid][f] != new[tid][f]]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old", type=pathlib.Path, metavar="OLD_DIR")
    ap.add_argument("new", type=pathlib.Path, metavar="NEW_DIR")
    a = ap.parse_args(argv)
    try:
        old, new = graded(a.old), graded(a.new)
    except (OSError, ValueError, KeyError) as e:
        print(f"compare_graded: {e}", file=sys.stderr)
        return 2
    diff = differences(old, new, str(a.old), str(a.new))
    for line in diff:
        print(line)
    if diff:
        print(f"graded fields differ: {len(diff)} difference(s)")
        return 1
    print(f"graded fields identical: {len(old)} tasks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
