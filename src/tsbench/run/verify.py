"""Completeness of a run folder: every plan entry left everything the analysis needs, and no transcript is cut.

    tsbench verify-run-set --runs DIR [--plan CLEAR_PLAN.jsonl]

Read only. For every run record of the plan (`DIR/plan.jsonl`, or `--plan` for a confirmatory folder, whose
`plan.sealed.json` holds no run records; its plan_id must equal the manifest's), whatever its outcome:
  - the sidecar exists and names an outcome of `runner.OUTCOMES`;
  - the transcript exists, or the outcome says why there is none (`not_run` with `not_run_reason`, `spawn_failed`,
    `init_abort` with its set-aside attempt); every transcript, set-aside attempts included, parses line by line to
    its end and ends with a newline (a cut transcript, as after a full disk, is a finding); a `result` outcome ends in
    a result event; the transcript's sha256 equals the manifest's;
  - a `not_run` entry has no transcript at the normal path (one is left when a resumed invocation dies while it runs
    the entry again, and the scorer would read it): `transcript_next_to_not_run`;
  - an `init_abort` has a copy of its sidecar beside a set-aside attempt `<stem>.attempt<N>.meta.json`
    (`init_abort_without_attempt`), and that attempt's transcript unless claude was never started
    (`init_abort_attempt_missing`); claude never started also needs no archive and costs nothing;
  - the working-folder archive exists, its sha256 equals the sidecar's and the manifest's (`archives`); for condition
    C it holds the MCP stderr log;
  - the cost: reported (a result event) or estimated (`cost_estimated`), or the per-call cap; a run without a result
    whose cost is neither is a finding;
  - the model ids the API reported (`api_models`), and a finding when one differs from the requested model (for a
    gateway model through its alias table);
  - the prompt and system-prompt sha256 equal the plan record's; `started_utc`, `ended_utc` and `wall_time_s`.
Across the run set: every model id served per requested model, a finding when there is more than one; and every
transcript `<model>/<cond>/<effort>/<task>-k<i>.jsonl` that no plan record names (`transcript_not_in_plan`).

A sidecar or manifest written before a field existed (manifest `schema` < 3) gives the finding `older_schema: <field>`
instead of a gap, so an older run set can be told from a broken one. Exit status 1 when there is any finding.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import pathlib
import sys
import tarfile
from collections import defaultdict
from dataclasses import dataclass

MANIFEST_SCHEMA_WITH_ARCHIVES = 3
NO_TRANSCRIPT_OUTCOMES = ("not_run", "spawn_failed", "init_abort")
NOT_STARTED = "claude not started"  # the start of `workdir_error` of an init_abort whose warm-up listing differed


@dataclass(frozen=True)
class Finding:
    run_id: str
    kind: str
    detail: str = ""

    def line(self) -> str:
        return f"{self.run_id}: {self.kind}" + (f" ({self.detail})" if self.detail else "")


def sha256_file(path: pathlib.Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def transcript_problem(path: pathlib.Path) -> str | None:
    """Why a transcript is not whole (a line that is no JSON object, no newline at the end), or None."""
    try:
        data = path.read_bytes()
    except OSError as e:
        return f"unreadable: {e}"
    if not data:
        return None
    if not data.endswith(b"\n"):
        return f"cut: {len(data)} bytes, the last line has no newline"
    for n, line in enumerate(data.split(b"\n"), 1):
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            return f"cut: line {n} is no JSON"
        if not isinstance(ev, dict):
            return f"line {n} is no JSON object"
    return None


def last_event_type(path: pathlib.Path) -> str | None:
    lines = [ln for ln in path.read_text(encoding="utf-8", errors="replace").split("\n") if ln.strip()]
    try:
        ev = json.loads(lines[-1]) if lines else None
    except ValueError:
        return None
    return ev.get("type") if isinstance(ev, dict) else None


def served_ok(requested: str, served: str) -> bool:
    """A served id is the requested one, a dated snapshot of it (`<requested>-<digits>`), or its gateway alias."""
    from tsbench import conditions

    if served == requested or served.startswith(requested + "-") and served[len(requested) + 1:].isdigit():
        return True
    aliases = getattr(conditions, "GATEWAY_ALIASES", {}) or {}
    return aliases.get(requested) == served or aliases.get(served) == requested


def _plan_runs(runs: pathlib.Path, plan_path: pathlib.Path | None, manifest: dict) -> tuple[list[dict], list[Finding]]:
    from tsbench import plan as plan_mod

    path = plan_path or runs / plan_mod.PLAN_NAME
    if not path.is_file():
        return [], [Finding("<run set>", "no_plan", f"{path} not found; give --plan for a sealed run set")]
    plan = plan_mod.load_plan(path)
    found = []
    if manifest.get("plan_id") and manifest["plan_id"] != plan.plan_id:
        found.append(Finding("<run set>", "plan_id_differs", f"plan {plan.plan_id[:12]}, manifest "
                                                             f"{manifest['plan_id'][:12]}"))
    return plan.runs, found


def verify(runs, plan_path=None) -> list[Finding]:
    """Every finding of the run folder `runs`; [] when it is complete."""
    from tsbench.core import workdir as workdir_mod
    from tsbench.run import runner

    runs = pathlib.Path(runs)
    try:
        manifest = json.loads((runs / "MANIFEST.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [Finding("<run set>", "no_manifest", str(e))]
    plan_runs, found = _plan_runs(runs, pathlib.Path(plan_path) if plan_path else None, manifest)
    old = int(manifest.get("schema") or 0) < MANIFEST_SCHEMA_WITH_ARCHIVES
    archives = manifest.get("archives") or {}
    transcripts = manifest.get("transcripts") or {}
    served: dict = defaultdict(set)
    for r in plan_runs:
        rid = r["run_id"]
        tp = runner.transcript_path(runs, r["model"], r["condition"], r["effort"], r["task_id"], r["k"])

        def add(kind, detail="", rid=rid):
            found.append(Finding(rid, kind, detail))

        try:
            meta = json.loads(runner.meta_path(tp).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            add("no_sidecar")
            continue
        outcome = meta.get("outcome")
        if outcome not in runner.OUTCOMES:
            add("no_outcome", repr(outcome))
            continue
        if outcome == "not_run":
            if not meta.get("not_run_reason"):
                add("not_run_without_reason")
            if tp.exists():
                add("transcript_next_to_not_run", transcript_problem(tp) or "whole")
            continue
        not_started = outcome == "init_abort" and str(meta.get("workdir_error") or "").startswith(NOT_STARTED)
        if outcome == "init_abort":
            stem = tp.name[: -len(".jsonl")]
            copies = []
            for side in sorted(tp.parent.glob(f"{glob.escape(stem)}.attempt*.meta.json")):
                try:
                    if json.loads(side.read_text(encoding="utf-8")) == meta:
                        copies.append(side)
                except (OSError, ValueError):
                    continue
            if not copies:
                add("init_abort_without_attempt")
            elif not not_started and not any(
                    c.with_name(c.name[: -len(".meta.json")] + ".jsonl").is_file() for c in copies):
                add("init_abort_attempt_missing", copies[-1].name)
        for field in ("prompt_sha256", "system_prompt_sha256"):
            if meta.get(field) != r.get(field):
                add(f"{field}_differs")
        for field in ("started_utc", "ended_utc", "wall_time_s"):
            if meta.get(field) in (None, ""):
                add("older_schema" if old and field == "ended_utc" else "missing_field", field)
        if not tp.exists():
            if outcome not in NO_TRANSCRIPT_OUTCOMES:
                add("no_transcript", outcome)
        else:
            problem = transcript_problem(tp)
            if problem:
                add("cut_transcript", problem)
            elif outcome == "result" and last_event_type(tp) != "result":
                add("result_outcome_without_result_event")
            if transcripts.get(rid) != sha256_file(tp):
                add("transcript_sha256_differs_from_manifest")
        archive_info = meta.get("workdir_archive") or {}
        if outcome != "spawn_failed" and not not_started:
            apath = tp.parent / archive_info["path"] if archive_info.get("path") else None
            if apath is None or not apath.is_file():
                add("no_archive", meta.get("workdir_error") or "")
            else:
                sha = sha256_file(apath)
                if sha != archive_info.get("sha256"):
                    add("archive_sha256_differs_from_sidecar")
                if old:
                    add("older_schema", "manifest without archive hashes")
                elif archives.get(rid) != sha:
                    add("archive_sha256_differs_from_manifest")
                if r["condition"].startswith("C"):
                    try:
                        with tarfile.open(apath) as tar:
                            names = tar.getnames()
                    except (OSError, tarfile.TarError):
                        names = []
                    if workdir_mod.MCP_STDERR_NAME not in names:
                        add("no_mcp_stderr_log")
        # no init event (or claude not started): no API request was sent, so 0 is the exact cost
        no_request = outcome == "init_abort" and not meta.get("reported_model")
        if outcome != "result" and outcome != "spawn_failed" and not no_request:
            if not (meta.get("cost_estimated") or (meta.get("cost_usd") or 0) > 0):
                add("cost_not_estimated", f"cost_usd {meta.get('cost_usd')}")
        if "api_models" not in meta:
            add("older_schema", "no api_models in the sidecar")
        else:
            for m in meta.get("api_models") or []:
                served[r["model"]].add(m)
                if not served_ok(r["model"], m):
                    add("served_model_differs", f"requested {r['model']}, served {m}")
    for model, ids in sorted(served.items()):
        if len(ids) > 1:
            found.append(Finding("<run set>", "several_served_ids", f"{model}: {', '.join(sorted(ids))}"))
    planned = {runner.transcript_path(runs, r["model"], r["condition"], r["effort"], r["task_id"], r["k"])
               for r in plan_runs}
    if plan_runs:
        for tp in sorted(runs.glob("*/*/*/*-k*.jsonl")):
            if ".attempt" not in tp.name and tp not in planned:
                found.append(Finding(str(tp.relative_to(runs)), "transcript_not_in_plan"))
    for attempt in sorted(runs.glob("*/*/*/*.attempt*.jsonl")):
        problem = transcript_problem(attempt)
        if problem:
            found.append(Finding(str(attempt.relative_to(runs)), "cut_transcript", problem))
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tsbench verify-run-set", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--runs", required=True)
    ap.add_argument("--plan", default=None, help="the clear plan of a sealed (confirmatory) run set")
    a = ap.parse_args(argv)
    found = verify(a.runs, a.plan)
    for f in found:
        print(f.line())
    kinds: dict = defaultdict(int)
    for f in found:
        kinds[f.kind] += 1
    print(f"verify-run-set: {len(found)} finding(s)" + (": " + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items()))
                                                       if found else ""), file=sys.stderr)
    return 1 if found else 0
