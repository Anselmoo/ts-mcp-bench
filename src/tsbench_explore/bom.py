"""The bill of materials of every figure and of every table of the Supporting Information.

    python -m tsbench_explore.bom --results DIR --out DIR [--check]
    python -m tsbench_explore.bom --results DIR --index FILE.csv [--numbers FILE.csv]

Which data, which simulation, which tables and which code went into it, used where and how, made like a software bill of
materials. `<out>/bom/<figure>.cdx.json` and `<out>/bom/tables/<key>.cdx.json` list every part with its sha256 in
CycloneDX 1.6 (ECMA-424), and the steps that join the parts. `<out>/BOM.md` and `<out>/BOM-tables.md` are the same for a
reader. Nothing is written by hand: the parts come from provenance.json, which the loader and `simulate` fill while the
analysis runs. The table columns a figure uses are noted while it is drawn again here, and the sources of a table while
it is built again from `TABLES` of `si_tables.py`. `--check` writes nothing and exits 1 when a part on disk or a
delivered bill differs.

`--index` writes one list of all figures and tables (`index`), without a result.
"""
from __future__ import annotations

import argparse
import ast
import csv
import importlib
import importlib.util
import json
import pathlib
import re
import sys
import tempfile
import uuid
from types import ModuleType

from tsbench_explore import ANALYSES
from tsbench_explore.data import N_RUNS_PER_FAMILY, sha256_file
from tsbench_explore.drawings import DRAWINGS
from tsbench_explore.record import PACKAGE_DIR, REPO_ROOT, read_table
from tsbench_explore.trace import TRACED

__all__ = ["bill", "index", "main", "modules", "render", "table_bill"]

SI_TABLES = "results/study-2/analysis/si_tables.py"
INDEX = ("kind", "key", "number", "status", "question", "sources", "runs_read", "conditions_read",
         "transcripts_read", "transcript_conditions", "transcript_tasks", "tasks_in_sources", "bill")
ANSWER_PARTS = {"A": "no tools", "B": "shell", "C": "MCP server"}


class _Noting(dict):
    """A table row that notes which of its columns are read."""

    def __init__(self, row: dict, seen: set[str]):
        super().__init__(row)
        self._seen = seen

    def __getitem__(self, key):
        self._seen.add(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self._seen.add(key)
        return super().get(key, default)


def modules(name: str) -> list[str]:
    """The files of this package that `name` imports, directly or through another one."""
    found, todo = set(), [name]
    while todo:
        m = todo.pop()
        if m in found or not (PACKAGE_DIR / f"{m}.py").is_file():
            continue
        found.add(m)
        for node in ast.walk(ast.parse((PACKAGE_DIR / f"{m}.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                base = (node.module or "").removeprefix("tsbench_explore").lstrip(".")
                if node.level or (node.module or "").startswith("tsbench_explore"):
                    todo += [base] if base else [a.name for a in node.names]
    return sorted(found)


def _columns_drawn(name: str, folder: pathlib.Path, tables: list[str]) -> dict[str, list[str]]:
    seen: dict[str, set[str]] = {t: set() for t in tables}
    rows = {t: [_Noting(r, seen[t]) for r in read_table(folder / t)] for t in tables}
    with tempfile.TemporaryDirectory() as tmp:
        importlib.import_module(ANALYSES[name].split(":")[0]).figure(pathlib.Path(tmp), rows)
    return {t: sorted(c) for t, c in seen.items()}


def _wheel_sha256(package: str, version: str) -> str:
    lock = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8")
    entry = re.search(rf'name = "{package}"\nversion = "{re.escape(version)}"\n.*?wheels = \[\n.*?sha256:(\w+)', lock,
                      re.S)
    if not entry:
        raise ValueError(f"{package} {version}: not in uv.lock")
    return entry[1]


def _props(**values) -> list[dict]:
    return [{"name": f"tsbench:{k}", "value": str(v)} for k, v in values.items() if v not in (None, "", [])]


def _part(ref: str, kind: str, name: str, sha: str, **props) -> dict:
    return {"type": kind, "bom-ref": ref, "name": name, "hashes": [{"alg": "SHA-256", "content": sha}],
            "properties": _props(**props)}


def _data_parts(data: dict) -> list[dict]:
    """One part per file and transcript that the analysis read."""
    return [_part(f"data:{rel}", "data", rel, sha,
                  columns_read=", ".join(data["columns_read"]) if rel.endswith("scores.csv") else None)
            for rel, sha in (data["files_sha256"] | data["transcripts_sha256"]).items()]


def _step(uid: str, text: str, given: list[str], made: list[str], **props) -> dict:
    return {"bom-ref": f"step:{uid}", "uid": uid, "name": text, "taskTypes": ["other"],
            "inputs": [{"resource": {"ref": r}} for r in given],
            "outputs": [{"type": "artifact", "resource": {"ref": r}} for r in made], "properties": _props(**props)}


def _simulator(version: str) -> dict:
    return (_part("simulator", "library", "tanabesugano", _wheel_sha256("tanabesugano", version))
            | {"version": version, "purl": f"pkg:pypi/tanabesugano@{version}"})


def _metadata(prov: dict) -> dict:
    git = prov["code"]["git"]
    return {"timestamp": prov["generated_utc"],
            "properties": _props(status=prov["status"], code_commit=git["commit"], uncommitted_changes=git["dirty"],
                                 data_commit=", ".join(sorted(set(prov["data"]["data_commit"].values()))))}


def _described(rows: dict[str, list[dict]]) -> dict[str, dict]:
    """Source -> the package that its column `description` comes from, with version and hash of the wheel."""
    out = {}
    for name, source in rows.items():
        for package in {s for r in source if (s := dict.get(r, "description_source"))}:
            title, version = package.split()
            out[f"source:{name}"] = _part(
                f"package:{title}", "library", title, _wheel_sha256(title, version),
                used_for=f"column description of {name}") | {"version": version,
                                                             "purl": f"pkg:pypi/{title}@{version}"}
    return out


def _document(component: dict, metadata: dict, parts: list[dict], needs: list[dict], steps: list[dict],
              name: str) -> dict:
    """The CycloneDX document of a figure or a table, with a serial number that follows from its content."""
    doc = {"$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json", "bomFormat": "CycloneDX", "specVersion": "1.6",
           "version": 1,
           "metadata": {k: v for k in ("timestamp", "component", "properties")
                        if (v := (metadata | {"component": component}).get(k)) is not None},
           "components": parts, "dependencies": needs,
           "formulation": [{"bom-ref": "formula", "workflows": [
               {"bom-ref": "workflow", "uid": name, "name": f"from data to {component['bom-ref']}",
                "taskTypes": ["other"], "tasks": steps}]}]}
    doc["serialNumber"] = uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(doc, sort_keys=True)).urn
    return doc


def bill(name: str, results: pathlib.Path) -> tuple[dict, dict]:
    """(CycloneDX document, the facts BOM.md shows) of one figure."""
    folder = results / name
    prov = json.loads((folder / "provenance.json").read_text(encoding="utf-8"))
    data, outputs, sim = prov["data"], prov["outputs_sha256"], prov["simulation"]
    drawn = prov["figure_draws_from"]["tables"]
    columns = _columns_drawn(name, folder, drawn)
    simulated = re.findall(r"[\w.]+\.csv", sim["output"]) if sim else []
    parts = _data_parts(data)
    inputs = [p["bom-ref"] for p in parts]
    tables = {}
    for t in sorted(f for f in outputs if f.endswith(".csv")):
        rows = read_table(folder / t)
        tables[t] = {"rows": len(rows), "drawn": columns.get(t, []), "simulated": t in simulated,
                     "tasks": sorted({r["task_id"] for r in rows if r.get("task_id")})}
        parts.append(_part(f"table:{t}", "data", t, outputs[t], rows=len(rows),
                           columns_in_figure=", ".join(columns.get(t, [])), from_simulation=t in simulated))
    code = [f"src/tsbench_explore/{m}.py" for m in modules(name)]
    parts += [_part(f"code:{c}", "file", c, prov["code"]["files_sha256"][c]) for c in code]
    version = prov["versions"]["tanabesugano"]
    if sim:
        parts.append(_simulator(version))
    pictures = sorted(f for f in outputs if f.endswith((".pdf", ".svg", ".png")))
    parts += [_part(f"figure:{f}", "file", f, outputs[f]) for f in pictures]

    tab = [f"table:{t}" for t in tables]
    steps = [_step("compute", "read the data and compute the tables", [*inputs, *(f"code:{c}" for c in code)], tab)]
    if sim:
        calls = {f"call_{k}": json.dumps(c, ensure_ascii=False) for k, c in enumerate(prov["simulation_calls"], 1)}
        steps.append(_step("simulate", "calculate levels or fits", ["simulator"], [f"table:{t}" for t in simulated],
                          purpose=sim["input"], **calls))
    steps.append(_step("draw", "draw the figure from these tables only", [f"table:{t}" for t in drawn],
                      [f"figure:{f}" for f in pictures]))
    made = {"figure": [f"table:{t}" for t in drawn], "table": [*inputs, *(["simulator"] if sim else [])]}
    doc = _document(
        {"type": "data", "bom-ref": "figure", "name": name, "description": prov["question"]}, _metadata(prov), parts,
        [{"ref": "figure", "dependsOn": [f"figure:{f}" for f in pictures]},
         *({"ref": f"figure:{f}", "dependsOn": made["figure"]} for f in pictures),
         *({"ref": t, "dependsOn": made["table"]} for t in tab)], steps, name)
    facts = {"name": name, "question": prov["question"], "status": prov["status"], "data": data, "tables": tables,
             "simulation": sim, "calls": prov["simulation_calls"], "version": version, "code": code,
             "pictures": pictures, "outputs": outputs}
    return doc, facts


def si_tables() -> ModuleType:
    """The script that builds the tables of the Supporting Information; it stands beside the results."""
    spec = importlib.util.spec_from_file_location("si_tables", REPO_ROOT / SI_TABLES)
    if spec is None or spec.loader is None:
        raise ValueError(f"{SI_TABLES}: missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build(key: str, results: pathlib.Path, si: ModuleType) -> tuple[str, dict[str, list[dict]], dict[str, set[str]]]:
    """Build one table without texts: (its text, the rows of every source it read, the columns read of each)."""
    rows: dict[str, list[dict]] = {}
    seen: dict[str, set[str]] = {}

    def read(name: str) -> list[dict]:
        columns = seen.setdefault(name, set())
        rows[name] = [_Noting(r, columns) for r in si.read(si.source(results, name))]
        return rows[name]

    return si.TABLES[key](read, {}), rows, seen


def _literature(rows: dict[str, list[dict]]) -> list[dict]:
    """One part per publication in the sources, with a link where it has a DOI."""
    out = []
    for r in (dict(r) for source in rows.values() for r in source if "doi" in r):
        link = [{"type": "citation", "url": f"https://doi.org/{r['doi']}"}] if r["doi"] else []
        out.append({"type": "data", "bom-ref": f"literature:{r['cite']}", "name": r["cite"], "description": r["title"],
                    **({"externalReferences": link} if link else {}),
                    "properties": _props(authors=r["authors"], journal=r["journal"], year=r["year"],
                                         tasks=r["tasks"])})
    return out


def table_bill(key: str, results: pathlib.Path, si: ModuleType) -> tuple[dict, dict]:
    """(CycloneDX document, the facts BOM-tables.md shows) of one table of the Supporting Information.

    The data parts are those of the analyses that wrote the sources; an analysis reads them for all of its tables.

    Args:
        key (str): a key of `TABLES` in si_tables.py.
        results (pathlib.Path): the folder with one subfolder per analysis.
        si (ModuleType): the module of that script.
    """
    text, rows, seen = _build(key, results, si)
    provs = {a: json.loads((results / a / "provenance.json").read_text(encoding="utf-8"))
             for a in sorted({name.split("/")[0] for name in rows if "/" in name})}
    parts: dict[str, dict] = {}
    sources, steps = {}, []
    for name in rows:
        analysis = name.split("/")[0] if "/" in name else ""
        sha = (provs[analysis]["outputs_sha256"][name.split("/")[1]] if analysis
               else sha256_file(si.source(results, name)))
        sources[name] = {"rows": len(rows[name]), "columns": sorted(seen[name]), "analysis": analysis, "sha256": sha,
                         "tasks": sorted({t for r in rows[name] if (t := dict.get(r, "task_id"))})}
        ref = f"source:{name}"
        parts[ref] = _part(ref, "data", name, sha, rows=len(rows[name]), columns_used=", ".join(sorted(seen[name])),
                           written_by=analysis or "kept by hand")
    code = [SI_TABLES]
    script = _part(f"code:{SI_TABLES}", "file", SI_TABLES, sha256_file(REPO_ROOT / SI_TABLES))
    needs = [{"ref": "table", "dependsOn": [*parts, script["bom-ref"]]}]
    parts[script["bom-ref"]] = script
    calls, simulation, version = [], None, ""
    for a, prov in provs.items():
        mine = [f"source:{n}" for n, f in sources.items() if f["analysis"] == a]
        files = [f"src/tsbench_explore/{m}.py" for m in modules(a)]
        given = [*_data_parts(prov["data"]),
                 *(_part(f"code:{c}", "file", c, prov["code"]["files_sha256"][c]) for c in files)]
        parts |= {p["bom-ref"]: p for p in given}
        code += files
        steps.append(_step(f"compute-{a}", f"analysis {a}: read the data and compute the tables",
                           [p["bom-ref"] for p in given], mine))
        needs += [{"ref": m, "dependsOn": [p["bom-ref"] for p in given if p["type"] == "data"]} for m in mine]
        sim = prov["simulation"]
        used = [m for m in mine if sim and m.split("/")[1] in sim["output"]]
        if used:
            simulation, calls, version = sim, prov["simulation_calls"], prov["versions"]["tanabesugano"]
            parts["simulator"] = _simulator(version)
            steps.append(_step("simulate", "calculate levels or fits", ["simulator"], used, purpose=sim["input"], **{
                f"call_{k}": json.dumps(c, ensure_ascii=False) for k, c in enumerate(calls, 1)}))
    described = _described(rows)
    for ref, part in described.items():
        parts[part["bom-ref"]] = part
        steps.append(_step(f"describe-{part['name']}", "take the descriptions from the installed package",
                           [part["bom-ref"]], [ref]))
    literature = _literature(rows)
    parts |= {p["bom-ref"]: p for p in literature}
    steps.append(_step("build", "choose rows and columns, round, write the table",
                       [*(f"source:{n}" for n in rows), script["bom-ref"]], ["table"]))
    n_rows = text.count("\n") - 1  # without head and rule
    first = next(iter(provs.values()), None)
    metadata = _metadata(first) if first else {"properties": _props(status=si.STATUS.get(key))}
    component = {"type": "data", "bom-ref": "table", "name": key, "properties": _props(rows=n_rows)}
    doc = _document(component, metadata, list(parts.values()), needs, steps, key)
    data = first["data"] if first else {"files_sha256": {}, "columns_read": [], "transcripts_verified": 0,
                                        "transcripts_per_condition": {}, "transcript_parts_read": []}
    facts = {"name": key, "status": si.STATUS.get(key, ""), "recorded": first["status"] if first else "", "data": data,
             "sources": sources, "simulation": simulation, "calls": calls, "version": version, "code": code,
             "rows": n_rows, "literature": len(literature),
             "described": [(ref.removeprefix("source:"), p) for ref, p in described.items()]}
    return doc, facts


def _broken(doc: dict, data: pathlib.Path | None, folder: pathlib.Path) -> list[str]:
    """Parts whose file on disk is missing or has another sha256; data files only when `data` is given."""
    out = []
    for p in doc["components"]:
        kind, _, rel = p["bom-ref"].partition(":")
        if kind == "source":
            path = si_tables().source(folder, rel)
        elif kind == "data" and rel.startswith("results/"):
            path = REPO_ROOT / rel
        elif kind == "data" and not rel.startswith(("tsbench/", "tsbench_explore/")):
            path = data / rel if data else None
        else:
            path = {"data": REPO_ROOT / "src" / rel, "table": folder / rel, "figure": folder / rel,
                    "code": REPO_ROOT / rel}.get(kind)
        if path and (not path.is_file() or sha256_file(path) != p["hashes"][0]["content"]):
            out.append(rel)
    return out


def _sources(f: dict) -> list[tuple[str, str]]:
    """(what, how it is used) per data source, in words."""
    d, out = f["data"], []
    files = d["files_sha256"]
    if any(k.endswith("scores.csv") for k in files) and d["columns_read"]:
        out.append(("Verdicts and answers of the runs (`scores.csv`)", "columns " + ", ".join(d["columns_read"])))
    if any("families" in k for k in files):
        out.append(("Preregistered tests (`families.csv`)", "read as published, not computed again"))
    if any("/tasks/" in k for k in files):
        out.append(("Task set v3 (`tasks.jsonl`, `references.jsonl`)", "bands, d count, reference values, tolerances"))
    if any("/function-tests/" in k for k in files):
        out.append(("Recorded function tests (`function-tests/verdicts.csv`)", "read as recorded, not run again"))
    if d["transcripts_verified"]:
        n = ", ".join(f"{v} {ANSWER_PARTS[c]}" for c, v in d["transcripts_per_condition"].items())
        out.append((f"{d['transcripts_verified']} transcripts ({n})", ", ".join(d["transcript_parts_read"])))
    return out


def _overview(first: str, facts: list[dict]) -> list[str]:
    """The table that says which kinds of data went into what."""
    kinds = {"scores": lambda f: bool(f["data"]["columns_read"]),
             "preregistered tests": lambda f: any("families" in k for k in f["data"]["files_sha256"]),
             "tasks": lambda f: any("/tasks/" in k for k in f["data"]["files_sha256"]),
             "transcripts": lambda f: f["data"]["transcripts_verified"],
             "levels calculated": lambda f: _calls(f, "compute_point"),
             "fits calculated": lambda f: _calls(f, "fit_spectrum")}
    lines = [f"| {first} | " + " | ".join(kinds) + " |", "|---|" + "---|" * len(kinds)]
    for f in facts:
        cells = [("" if not (v := k(f)) else "x" if v is True else str(v)) for k in kinds.values()]
        lines.append(f"| {f['name']} | " + " | ".join(cells) + " |")
    return lines


def _simulated(f: dict) -> list[str]:
    """The calls to the simulator as logged, or a line that says there were none."""
    if not f["simulation"]:
        return ["Simulation: none."]
    lines = [f"Simulation with tanabesugano {f['version']}: {f['simulation']['input']}.", "",
             "| Function | Calls | Inputs, logged while it ran | sha256 of the calls |", "|---|---|---|---|"]
    return lines + [f"| `{c['function'].rsplit('.', 1)[1]}` | {c['calls']} | "
                    + "; ".join(f"{k} {v}" for k, v in c["inputs"].items()) + f" | `{c['calls_sha256'][:12]}` |"
                    for c in f["calls"]]


def readme(facts: list[dict]) -> str:
    lines = ["# Bill of materials of the figures", "",
             "<!-- Generated by `python -m tsbench_explore.bom`. Do not edit by hand. -->", "",
             "Which data and which simulation went into which figure, and how. The same lists with every sha256 are in "
             "`bom/<figure>.cdx.json` (CycloneDX 1.6). A number in the overview is the number of transcripts or of "
             "calls to the simulator while the analysis ran; some of them end in rows the figure does not draw.", "",
             *_overview("Figure", facts)]
    for f in facts:
        lines += ["", f"## {f['name']}", "", f["question"], "", f"Status: {f['status']}.", "",
                  "| Data | Used |", "|---|---|", *(f"| {a} | {b} |" for a, b in _sources(f)), ""]
        lines += _simulated(f)
        lines += ["", "| Table | Rows | Simulated | Columns in the figure | sha256 |", "|---|---|---|---|---|"]
        lines += [f"| `{t}` | {v['rows']} | {'yes' if v['simulated'] else ''} | "
                  f"{', '.join(v['drawn']) or 'not drawn'} | `{f['outputs'][t][:12]}` |"
                  for t, v in f["tables"].items()]
        lines += ["", f"Code: {', '.join(f'`{pathlib.Path(c).name}`' for c in f['code'])}."]
    return "\n".join(lines) + "\n"


def tables_readme(facts: list[dict]) -> str:
    """BOM-tables.md: the bills of the tables for a reader."""
    lines = ["# Bill of materials of the tables", "",
             "<!-- Generated by `python -m tsbench_explore.bom`. Do not edit by hand. -->", "",
             "Which csv files, data and code went into which table of the Supporting Information. The same lists with "
             "every sha256 are in `bom/tables/<key>.cdx.json` (CycloneDX 1.6). The data are those of the analysis that "
             "wrote the csv files; it reads them for all of its tables. A number in the overview is the number of "
             "transcripts or of calls to the simulator.", "", *_overview("Table", facts)]
    for f in facts:
        status = f["status"] or f["recorded"]
        lines += ["", f"## {f['name']}", "", f"Status: {status}. Rows: {f['rows']}.", "",
                  "| Source | Written by | Rows | Columns used | sha256 |", "|---|---|---|---|---|"]
        lines += [f"| `{n}` | {'`' + v['analysis'] + '`' if v['analysis'] else 'kept by hand'} | {v['rows']} | "
                  f"{', '.join(v['columns'])} | `{v['sha256'][:12]}` |" for n, v in f["sources"].items()]
        if data := _sources(f):
            lines += ["", "| Data of the analysis | Used |", "|---|---|", *(f"| {a} | {b} |" for a, b in data)]
        for name, p in f["described"]:
            lines += ["", f"Column `description` of `{name}`: {p['name']} {p['version']}, wheel sha256 "
                          f"`{p['hashes'][0]['content'][:12]}`."]
        if f["literature"]:
            lines += ["", f"Literature: {f['literature']} publications, listed in the bill."]
        lines += ["", *_simulated(f), "", f"Code: {', '.join(f'`{pathlib.Path(c).name}`' for c in f['code'])}."]
    return "\n".join(lines) + "\n"


def _calls(f: dict, function: str) -> int:
    return sum(c["calls"] for c in f["calls"] if c["function"].endswith(function))


def render(results: pathlib.Path) -> tuple[dict[str, str], dict[str, dict], dict[str, dict]]:
    """(text of every file to write, bills of the figures, bills of the tables)."""
    si = si_tables()
    figures = {n: bill(n, results) for n in TRACED}
    tables = {k: table_bill(k, results, si) for k in si.TABLES}
    files = {f"bom/{p}{n}.cdx.json": json.dumps(d, indent=1, ensure_ascii=False) + "\n"
             for p, bills in (("", figures), ("tables/", tables)) for n, (d, _f) in bills.items()}
    files |= {"BOM.md": readme([f for _d, f in figures.values()]),
              "BOM-tables.md": tables_readme([f for _d, f in tables.values()])}
    return files, {n: d for n, (d, _f) in figures.items()}, {n: d for n, (d, _f) in tables.items()}


def _scope(data: dict) -> dict:
    """What an analysis read: rows of scores.csv with their conditions, and transcripts with theirs."""
    scored = bool(data["columns_read"]) and any(f.endswith("scores.csv") for f in data["files_sha256"])
    opened = data["transcripts_per_condition"]
    tasks = {m[1] for f in data.get("transcripts_sha256", {}) if (m := re.search(r"/([^/]+)-k\d\.jsonl$", f))}
    return {"runs_read": 2 * N_RUNS_PER_FAMILY if scored else "",
            "conditions_read": " ".join(ANSWER_PARTS) if scored else "",
            "transcripts_read": sum(opened.values()) or "", "transcript_conditions": " ".join(opened),
            "transcript_tasks": len(tasks) or ""}


def _tasks(rows: list[dict], page: str) -> set[str]:
    """Task ids in the rows; of a figure with several pages only those of its page."""
    return {r["task_id"] for r in rows if r.get("task_id") and ("page" not in r or str(r["page"]) == page)}


def _drawing(results: pathlib.Path, key: str, source: str) -> dict:
    """The row of a drawing of the study design: no run, no table and no bill stand behind it."""
    card = json.loads((results / "drawings" / f"{key}.card.json").read_text(encoding="utf-8"))
    return dict.fromkeys(INDEX, "") | {"kind": "figure", "key": key, "status": card["status"],
                                       "question": card["question"], "sources": source}


def index(results: pathlib.Path, numbers: dict[tuple[str, str], str]) -> list[dict]:
    """One row per figure and per table of the Supporting Information, in the order of the numbers.

    An analysis is handed all rows of scores.csv (`runs_read`, `conditions_read`) and may use fewer. `transcripts_read`
    counts the transcripts it opened, with their conditions and tasks beside it. `tasks_in_sources` counts the task ids
    in the tables behind the figure or table; it is empty when these hold none, and small when only an example names its
    task. `status` is empty for a table that is neither a preregistered test nor exploratory.

    Args:
        results (pathlib.Path): the folder with one subfolder per analysis.
        numbers (dict[tuple[str, str], str]): (kind, key) -> number in the paper; empty when not decided.
    """
    out = []
    for name in TRACED:
        folder = results / name
        prov = json.loads((folder / "provenance.json").read_text(encoding="utf-8"))
        drawn = {t: read_table(folder / t) for t in prov["figure_draws_from"]["tables"]}
        paged = any("page" in r for rows in drawn.values() for r in rows[:1])
        for path in sorted(folder.glob("*.card.json")):
            key, card = path.name.removesuffix(".card.json"), json.loads(path.read_text(encoding="utf-8"))
            page = key.rsplit("_", 1)[1] if paged else ""
            here = [rows for rows in drawn.values() if not paged or any("page" in r for r in rows[:1])]
            covered = set().union(*(_tasks(rows, page) for rows in here))
            out.append({"kind": "figure", "key": key, "status": card["status"], "question": card["question"],
                        "sources": "; ".join(f"{name}/{t}" for t in drawn), **_scope(prov["data"]),
                        "tasks_in_sources": len(covered) or "", "bill": f"bom/{name}.cdx.json"})
    out += [_drawing(results, key, source) for key, (_draw, source) in DRAWINGS.items()]
    si = si_tables()
    for key in si.TABLES:
        _doc, f = table_bill(key, results, si)
        covered = {t for s in f["sources"].values() for t in s["tasks"]}
        out.append({"kind": "table", "key": key, "status": f["status"], "question": "",
                    "sources": "; ".join(f["sources"]), **_scope(f["data"]), "tasks_in_sources": len(covered) or "",
                    "bill": f"bom/tables/{key}.cdx.json"})
    rows = [{k: (numbers.get((r["kind"], r["key"]), "") if k == "number" else r[k]) for k in INDEX} for r in out]
    return sorted(rows, key=lambda r: (r["kind"], not r["number"], [
        int(x) if x.isdigit() else x for x in re.split(r"(\d+)", r["number"])]))


def _write_index(path: pathlib.Path, results: pathlib.Path, numbers: pathlib.Path | None) -> int:
    known = {}
    if numbers:
        with numbers.open(newline="", encoding="utf-8-sig") as fh:
            known = {(r["kind"], r["key"]): r["number"] for r in csv.DictReader(fh)}
    rows = index(results, known)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, INDEX, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"index: {sum(r['kind'] == 'figure' for r in rows)} figures and "
          f"{sum(r['kind'] == 'table' for r in rows)} tables in {path.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tsbench_explore.bom", description=__doc__.splitlines()[0])
    ap.add_argument("--results", required=True, type=pathlib.Path)
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--out", type=pathlib.Path, help="folder of the bills")
    what.add_argument("--index", type=pathlib.Path, help="write only the list of all figures and tables, as csv")
    ap.add_argument("--numbers", type=pathlib.Path, help="csv with kind, key and number, for --index")
    ap.add_argument("--data", type=pathlib.Path, help="run folder; also compares the data files and transcripts")
    ap.add_argument("--check", action="store_true", help="compare with the delivered bills; write nothing")
    args = ap.parse_args(argv)
    if args.index:
        return _write_index(args.index, args.results, args.numbers)
    files, figures, tables = render(args.results)
    broken = [f"{n}: {p}" for n, d in figures.items() for p in _broken(d, args.data, args.results / n)]
    broken += [f"table {n}: {p}" for n, d in tables.items() for p in _broken(d, args.data, args.results)]
    if args.check:
        broken += [f for f, text in files.items() if not (args.out / f).is_file()
                   or (args.out / f).read_text(encoding="utf-8") != text]
    else:
        (args.out / "bom" / "tables").mkdir(parents=True, exist_ok=True)
        for f, text in files.items():
            (args.out / f).write_text(text, encoding="utf-8")
    n = sum(len(d["components"]) for d in (*figures.values(), *tables.values()))
    print(f"bom: {len(figures)} figures, {len(tables)} tables, {n} parts, "
          + ("all as listed" if not broken else "CHANGED: " + ", ".join(broken)))
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
