"""The fields of a task record of task set v3, and the check that refuses a record without them.

The scorer of v3 answers (`tsbench.score.numeric.score_v3`) reads these fields; a record that lacks one, misspells one
or holds a value the rules do not allow is refused by the loader (`tsbench.tasks.load(..., "v3")`) and by the scorer,
so that no field can fall back to a default that changes a verdict.

Every record: `id`, `split`, `class`, `answer_schema` (one of V3_SCHEMAS), `prompt`, `d_count`, `geometry`,
`bands_cm1`, `required` (the judged parameters), `undetermined` (those of `required` whose right answer is
"undetermined"), `reference` and `tolerance` (one entry per parameter Dq, B, C: a number for a determined required
parameter, null otherwise), `tolerance_reason`, `expect_out_of_scope`, and the provenance `oracle_sha256` and
`band_source`. `interval_v3` adds `reference_interval` ({param: {low, high}} for every determined required parameter)
and `interval_width_factor`; `series_v3` adds `reference_series` (members {id, Dq, B, C}, distinct ids) and `rank_by`
(a determined required parameter). Other fields are allowed only from OPTIONAL_FIELDS.
"""
from __future__ import annotations

import math

__all__ = ["COMMON_FIELDS", "FORM_FIELDS", "OPTIONAL_FIELDS", "PARAMS", "V3_SCHEMAS", "record_problems"]

PARAMS = ("Dq", "B", "C")
V3_SCHEMAS = ("fit_v3", "interval_v3", "series_v3")
COMMON_FIELDS = ("id", "split", "class", "answer_schema", "prompt", "d_count", "geometry", "bands_cm1", "required",
                 "undetermined", "reference", "tolerance", "tolerance_reason", "expect_out_of_scope", "oracle_sha256",
                 "band_source")
FORM_FIELDS = {"fit_v3": (), "interval_v3": ("reference_interval", "interval_width_factor"),
               "series_v3": ("reference_series", "rank_by")}
# fields a record may carry besides these: what the derivation records about the reference and the task
OPTIONAL_FIELDS = ("subtype", "system", "params", "oracle", "reference_rule", "derivation", "package_210",
                   "study1_id", "band_labels", "spin_state", "C_given", "sigma_cm1", "moved_from",
                   "admissible_region")


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def record_problems(record: dict) -> list[str]:
    """Everything that keeps the scorer from judging this record exactly as its fields say; [] = fine."""
    if not isinstance(record, dict):
        return ["a task record must be an object"]
    problems: list[str] = []
    schema = record.get("answer_schema")
    if schema not in V3_SCHEMAS:
        return [f"answer_schema {schema!r} is not one of {', '.join(V3_SCHEMAS)}"]
    wanted = COMMON_FIELDS + FORM_FIELDS[schema]
    problems += [f"missing field {f!r}" for f in wanted if f not in record]
    problems += [f"unknown field {f!r}" for f in record if f not in wanted and f not in OPTIONAL_FIELDS]
    if problems:
        return problems
    required, undetermined = record["required"], record["undetermined"]
    for name, items in (("required", required), ("undetermined", undetermined)):
        if not isinstance(items, list):
            problems.append(f"{name} must be a list")
            continue
        problems += [f"{name} holds {p!r}, which is not one of Dq, B, C" for p in items if p not in PARAMS]
    if not (isinstance(required, list) and isinstance(undetermined, list)):
        return problems
    required = [p for p in required if p in PARAMS]
    undetermined = [p for p in undetermined if p in PARAMS]
    problems += [f"undetermined holds {p!r}, which is not required" for p in undetermined if p not in required]
    if not isinstance(record["expect_out_of_scope"], bool):
        problems.append("expect_out_of_scope must be true or false")
    determined = [p for p in required if p not in undetermined]
    for table in ("reference", "tolerance"):
        values = record[table]
        if not isinstance(values, dict) or set(values) != set(PARAMS):
            problems.append(f"{table} must have exactly the keys Dq, B, C")
            continue
        for p in PARAMS:
            v = values[p]
            if table == "tolerance" and p in determined and not (_number(v) and v > 0):
                problems.append(f"tolerance[{p!r}] must be a positive number: {p} is determined")
            elif table == "reference" and schema == "fit_v3" and p in determined and not _number(v):
                problems.append(f"reference[{p!r}] must be a number: {p} is determined")
            elif p in undetermined and v is not None:
                problems.append(f"{table}[{p!r}] must be null: {p} is undetermined")
    if record["expect_out_of_scope"] and determined:
        problems.append("an out-of-scope record judges no parameter: required must hold only undetermined ones")
    if not isinstance(record["tolerance_reason"], str) or not record["tolerance_reason"].strip():
        problems.append("tolerance_reason must be a text")
    if schema == "interval_v3":
        if not (_number(record["interval_width_factor"]) and record["interval_width_factor"] > 0):
            problems.append("interval_width_factor must be a positive number")
        ivs = record["reference_interval"]
        if not isinstance(ivs, dict):
            problems.append("reference_interval must be an object")
        else:
            for p in determined:
                iv = ivs.get(p)
                if not (isinstance(iv, dict) and set(iv) == {"low", "high"} and _number(iv["low"])
                        and _number(iv["high"]) and iv["low"] <= iv["high"]):
                    problems.append(f"reference_interval[{p!r}] must be {{low, high}} with low <= high")
                if not _number(record["reference"][p]):
                    problems.append(f"reference[{p!r}] must be a number: the interval is judged against it")
    if schema == "series_v3":
        members = record["reference_series"]
        if not isinstance(members, list) or not members:
            problems.append("reference_series must be a non-empty list")
        else:
            ids = [m.get("id") if isinstance(m, dict) else None for m in members]
            if any(not (isinstance(i, str) and i.isascii() and i.strip()) for i in ids):
                problems.append("every reference_series member needs a plain ASCII id")
            if len(set(ids)) != len(ids):
                problems.append("reference_series ids must be distinct")
            for m in members:
                if isinstance(m, dict):
                    problems += [f"member {m.get('id')!r}: {p} must be a number" for p in determined
                                 if not _number(m.get(p))]
        if record["rank_by"] not in determined:
            problems.append(f"rank_by {record['rank_by']!r} is not a required parameter")
    return problems
