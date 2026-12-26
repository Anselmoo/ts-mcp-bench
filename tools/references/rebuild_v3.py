"""Rebuild task set v3 from its slot specs in one command: references, task records, hashes, prior baseline, check.

    TSBENCH_ORACLE_CHECKOUT=<TanabeSugano checkout at v2.1.0> \\
        uv run --frozen python tools/references/rebuild_v3.py [--jobs N] [--dir DIR]

Runs, in order: derive_v3.py (every slot: the oracle fits and the package comparison; DIR/references.jsonl and
references.csv), build_tasks_v3.py (DIR/tasks.jsonl and DIR/tasks.sha256), prior_baseline.py (the no-fit baseline;
tools/references/prior_baseline.csv for the committed set, DIR/prior_baseline.csv otherwise) and, for the committed
set, `tsbench tasks verify`. DIR defaults to src/tsbench/data/tasks/v3. A changed band value, prompt or rule in
slots_v3.py is one rebuild; nothing is edited by hand. The build is deterministic (seeded draws, fixed grids, sorted
output): two rebuilds on one machine give byte-identical files. Across machines only the graded fields (reference,
tolerance, rule, required, undetermined, literature flag, answer_schema, prompt) are claimed identical; check them with
`python tools/references/compare_graded.py OLD_DIR NEW_DIR`.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_tasks_v3  # noqa: E402
import derive_v3  # noqa: E402
import prior_baseline  # noqa: E402

from tsbench.tasks import verify  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--dir", type=pathlib.Path, default=derive_v3.DEFAULT_OUT)
    a = ap.parse_args(argv)
    committed = a.dir.resolve() == derive_v3.DEFAULT_OUT.resolve()
    for step, rc in (("derive", lambda: derive_v3.main(["--jobs", str(a.jobs), "--out", str(a.dir)])),
                     ("build", lambda: build_tasks_v3.main(["--dir", str(a.dir)])),
                     ("prior baseline", lambda: prior_baseline.main(
                         ["--dir", str(a.dir), "--out", str(prior_baseline.DEFAULT_OUT if committed
                                                             else a.dir / "prior_baseline.csv")])),
                     *((("verify", lambda: verify.main([])),) if committed else ())):
        print(f"== {step}", flush=True)
        if rc() != 0:
            print(f"rebuild stopped: {step} failed", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
