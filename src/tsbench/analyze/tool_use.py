"""What the runs did with their tools: Bash command kinds, Python imports, pip attempts, tool errors, rejected
StructuredOutput attempts and images, per run, over one or more run folders.

    tsbench analyze tool-use --runs RUNS [RUNS ...] --out DIR [--split confirmatory --i-have-preregistered DOI]

Writes `DIR/tool_use.csv` (one row per run), `DIR/imports.csv` (runs per model x condition that import a module),
`DIR/images.csv` with the image files below `DIR/images/<run set>/<run id>/`, and a README. Descriptive and post hoc:
no verdict is read differently, nothing is executed, nothing is written into a run folder.
"""
from __future__ import annotations

import argparse
import ast
import base64
import binascii
import hashlib
import json
import pathlib
import re
import shlex
import tarfile
import zlib
from collections import Counter, defaultdict

from tsbench.analyze.common import iter_runs, load_tasks, write_csv, write_readme
from tsbench.core.toolnames import is_bash
from tsbench.core.workdir import archive_path_of
from tsbench.report.base import SPLITS, split_refusal
from tsbench.score.artifacts import _MIME_EXT, _result_text, result_of, scan_tool_calls, split_heredocs
from tsbench.score.extract import NUMBER, STRUCTURED_TOOL, Transcript

__all__ = ["COLUMNS", "coerce_numbers", "command_kind", "imports_of", "main", "run_images", "run_row"]

COLUMNS = ["run_set", "run_id", "model", "condition", "effort", "task_id", "k", "class", "correct", "evaluable",
           "n_bash", "n_python_heredoc", "n_python_c", "n_python_file", "n_shell",
           "imports", "imports_heredoc", "imports_c", "imports_archive", "imports_local", "n_py_sources",
           "n_py_unparsed", "n_pip", "pip_results", "pip_output", "n_tool_errors", "tool_errors",
           "n_structured_calls", "n_structured_rejected", "last_attempt_coerced_json", "n_images", "archive",
           "archive_ok", "archive_error"]
IMAGE_COLUMNS = ["run_set", "run_id", "source", "name", "file", "media_type", "bytes", "sha256", "tool"]
IMPORT_COLUMNS = ["model", "condition", "module", "n_runs", "n_runs_cell"]
ARCHIVE_IMAGES = {".png": "image/png", ".svg": "image/svg+xml"}
PIP_OUTPUT_CHARS = 160  # characters of the last output line kept per pip attempt
MAX_PY_BYTES = 2 * 1024 * 1024  # an archived .py file larger than this is not parsed

README = """
# Tool use per run

Inputs: the transcripts and the workdir archives (`<run>.workdir.tar.gz`) of the run folders given with `--runs`.
Nothing is executed. Descriptive and post hoc: no column here enters a verdict.

`tool_use.csv`, one row per run:
- `n_bash` Bash calls with a command; each has one kind, the first that applies: `n_python_heredoc` (a heredoc fed to
  Python or written to a `.py` file), `n_python_c` (`python -c`), `n_python_file` (`python <file>.py`), `n_shell`
  (everything else, `python -m ...` included).
- `imports`: top-level module names imported (Python `ast`; a source that does not parse is read line by line for
  `import x` / `from x import`, and counted in `n_py_unparsed`), from heredoc bodies that are Python
  (`imports_heredoc`), `-c` strings (`imports_c`) and the `.py` files in the run's workdir archive
  (`imports_archive`); relative imports are left out, and so are the run's own modules (the name of a `.py` file in
  the archive or of a heredoc target), which are listed in `imports_local`. `n_py_sources` is the number of sources
  read.
- `n_pip` commands that run `pip install` (also `python -m pip install`), `pip_results` their outcome in call
  order: `ok` (a result without error flag; a pipe such as `| tail -1` hides pip's exit status, so read
  `pip_output`), `failed` (an error result), `no_result`. `pip_output`: the last line of each result, ` || ` between
  attempts, at most PIP_OUTPUT_CHARS characters each.
- `n_tool_errors` / `tool_errors`: tool results flagged as errors, per tool name (StructuredOutput not counted).
- `n_structured_calls` StructuredOutput calls; `n_structured_rejected` those the CLI answered with an error (the
  answer schema refused them). Rejected attempts are never the answer. `last_attempt_coerced_json` is the input of the
  last rejected attempt with every numeric string turned into a number (the coercion the scorer applies to an
  answer), for a post hoc look at what was refused.
- `n_images` images found: PNG and SVG files in the workdir archive and base64 image blocks in tool results.
- `archive` whether the run has a workdir archive; `archive_ok` True when it was read to its end, False when it is
  corrupt or truncated (its `imports_archive`, `n_py_sources` and images then cover only what was read before the
  error, so they are a lower bound, not zero by fact), empty without an archive; `archive_error` the error.

`images.csv` lists every image file below `images/<run set>/<run id>/` with its sha256 (`archive_<path>` names are
the archive path with `/` as `_`; `result_<n>` the n-th image block of the run's tool results).
`imports.csv`: per model x condition and module, the runs that import it (`n_runs`) of all runs of the cell
(`n_runs_cell`).
"""

_PY_C = re.compile(r"\bpython[0-9.]*\b[^\n|;&]*?\s-c\s")
_PY_FILE = re.compile(r"\bpython[0-9.]*\s+(?:-[A-Za-z]+\s+)*(?!-)[^\s|;&<>]*\.py\b")
_PIP = re.compile(r"\bpip[0-9.]*\s+install\b")
_PYTHON = re.compile(r"(?:^|/)python[0-9.]*$")
_IMPORT_LINE = re.compile(r"^\s*(?:import\s+([\w.]+(?:\s*,\s*[\w.]+)*)|from\s+([\w.]+)\s+import\b)", re.MULTILINE)
_SAFE = re.compile(r"[^\w.\-]+")


def command_kind(command: str) -> str:
    """`python_heredoc`, `python_c`, `python_file` or `shell`: the first that applies to one Bash command."""
    heredocs, _skeleton = split_heredocs(command)
    if any(h["python"] or (h["name"] or "").endswith(".py") for h in heredocs):
        return "python_heredoc"
    if _PY_C.search(command):
        return "python_c"
    if _PY_FILE.search(command):
        return "python_file"
    return "shell"


def c_strings(command: str) -> list[str]:
    """The `-c` arguments of the Python calls of a command (heredoc bodies left out)."""
    skeleton = split_heredocs(command)[1]
    try:
        lex = shlex.shlex(skeleton, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return [m.group(2) for m in re.finditer(r"""\s-c\s+(["'])(.*?)(?<!\\)\1""", skeleton, re.DOTALL)]
    out, in_python = [], False
    for i, tok in enumerate(tokens):
        if _PYTHON.search(tok):
            in_python = True
        elif tok in ("|", "||", "&&", ";", "&"):
            in_python = False
        elif in_python and tok == "-c" and i + 1 < len(tokens):
            out.append(tokens[i + 1])
            in_python = False
    return out


def imports_of(source: str) -> tuple[set[str], bool]:
    """(top-level modules imported by `source`, whether it parsed as Python)."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        mods = set()
        for m in _IMPORT_LINE.finditer(source):
            names = m.group(1).split(",") if m.group(1) else [m.group(2)]
            mods |= {n.strip().split(".")[0] for n in names if n.strip() and not n.strip().startswith(".")}
        return mods, False
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            mods.add(node.module.split(".")[0])
    return mods, True


def coerce_numbers(value):
    """`value` with every string that is a number (the scorer's NUMBER pattern) turned into a float, recursively."""
    if isinstance(value, dict):
        return {k: coerce_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [coerce_numbers(v) for v in value]
    if isinstance(value, str) and NUMBER.fullmatch(value.strip()):
        return float(value.strip())
    return value


def read_archive(transcript: pathlib.Path) -> tuple[list[tuple[str, bytes]], bool | None, str]:
    """(members, ok, error) of the run's workdir archive: members are (name, bytes) of its regular .py, .png and .svg
    files; ok is None without an archive, False when the archive could not be read to its end (the members read
    before the error are kept), else True; error names the failure ("" when there is none)."""
    path = archive_path_of(transcript)
    if not path.is_file():
        return [], None, ""
    members: list[tuple[str, bytes]] = []
    try:
        with tarfile.open(path, "r:gz") as tar:
            for m in tar:
                suffix = pathlib.PurePosixPath(m.name).suffix.lower()
                if not m.isfile() or suffix not in (".py", *ARCHIVE_IMAGES):
                    continue
                if suffix == ".py" and m.size > MAX_PY_BYTES:
                    continue
                fh = tar.extractfile(m)
                if fh is not None:
                    members.append((m.name, fh.read()))
    except (OSError, tarfile.TarError, EOFError, zlib.error) as e:
        return members, False, f"{type(e).__name__}: {e}"[:200]
    return members, True, ""


def _archive_members(transcript: pathlib.Path):
    """(name, bytes) of the regular files of the run's workdir archive that are .py, .png or .svg (`read_archive`)."""
    yield from read_archive(transcript)[0]


def _safe(name: str) -> str:
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    return _SAFE.sub("_", "_".join(parts)).strip("_") or "file"


def run_images(path: pathlib.Path, tr: Transcript) -> list[dict]:
    """The images of one run: {source, name, data, media_type, bytes, sha256, tool}."""
    out: list[dict] = []
    used: set[str] = set()

    def add(source: str, name: str, data: bytes, mime: str, tool: str) -> None:
        stem, dot, ext = name.rpartition(".")
        final, n = name, 2
        while final in used:
            final = f"{stem}-{n}{dot}{ext}"
            n += 1
        used.add(final)
        out.append({"source": source, "name": final, "data": data, "media_type": mime, "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(), "tool": tool})

    for name, data in _archive_members(pathlib.Path(path)):
        suffix = pathlib.PurePosixPath(name).suffix.lower()
        if suffix in ARCHIVE_IMAGES:
            add("archive", _safe(name), data, ARCHIVE_IMAGES[suffix], "")
    uses, results = scan_tool_calls(tr)
    n = 0
    for u in uses:
        res = result_of(results, u) or {}
        for b in res.get("content") if isinstance(res.get("content"), list) else []:
            if not (isinstance(b, dict) and b.get("type") == "image" and isinstance(b.get("source"), dict)):
                continue
            src = b["source"]
            try:
                data = base64.b64decode(src.get("data") or "", validate=False)
            except (binascii.Error, ValueError):
                continue
            if not data:
                continue
            n += 1
            mime = src.get("media_type") or "image/png"
            add("tool_result", f"result_{n}.{_MIME_EXT.get(mime, 'bin')}", data, mime, str(u.get("name") or ""))
    return out


def _joined(mods) -> str:
    return "|".join(sorted(mods))


def run_row(path: pathlib.Path, tr: Transcript) -> dict:
    """The tool_use.csv columns of one run that come from its transcript and archive."""
    path = pathlib.Path(path)
    uses, results = scan_tool_calls(tr)
    kinds: Counter = Counter()
    heredoc_mods, c_mods, archive_mods = set(), set(), set()
    n_sources = n_unparsed = 0
    pip: list[str] = []
    pip_out: list[str] = []
    own: set[str] = set()  # the run's own module names: heredoc targets and archived .py files
    errors: Counter = Counter()
    structured, rejected = 0, []
    for u in uses:
        name = str(u.get("name") or "")
        inp = u.get("input") if isinstance(u.get("input"), dict) else {}
        res = result_of(results, u)
        if name == STRUCTURED_TOOL:
            structured += 1
            if res is not None and res.get("is_error"):
                rejected.append(inp)
            continue
        if res is not None and res.get("is_error"):
            errors[name] += 1
        if not is_bash(name):
            continue
        cmd = str(inp.get("command") or "")
        if not cmd:
            continue
        kinds[command_kind(cmd)] += 1
        for h in split_heredocs(cmd)[0]:
            if (h["name"] or "").endswith(".py"):
                own.add(pathlib.PurePosixPath(h["name"].replace("\\", "/")).stem)
            if h["python"] or (h["name"] or "").endswith(".py"):
                mods, ok = imports_of(h["body"])
                heredoc_mods |= mods
                n_sources += 1
                n_unparsed += not ok
        for code in c_strings(cmd):
            mods, ok = imports_of(code)
            c_mods |= mods
            n_sources += 1
            n_unparsed += not ok
        if _PIP.search(cmd):
            pip.append("no_result" if res is None else ("failed" if res.get("is_error") else "ok"))
            lines = _result_text((res or {}).get("content")).strip().splitlines()
            pip_out.append((lines[-1] if lines else "")[:PIP_OUTPUT_CHARS])
    members, archive_ok, archive_error = read_archive(path)
    has_archive = archive_ok is not None
    for name, data in members:
        if name.lower().endswith(".py"):
            own.add(pathlib.PurePosixPath(name).stem)
            mods, ok = imports_of(data.decode("utf-8", errors="replace"))
            archive_mods |= mods
            n_sources += 1
            n_unparsed += not ok
    images = run_images(path, tr)
    local = (heredoc_mods | c_mods | archive_mods) & own
    heredoc_mods, c_mods, archive_mods = heredoc_mods - own, c_mods - own, archive_mods - own
    return {
        "n_bash": sum(kinds.values()), "n_python_heredoc": kinds["python_heredoc"], "n_python_c": kinds["python_c"],
        "n_python_file": kinds["python_file"], "n_shell": kinds["shell"],
        "imports": _joined(heredoc_mods | c_mods | archive_mods), "imports_heredoc": _joined(heredoc_mods),
        "imports_c": _joined(c_mods), "imports_archive": _joined(archive_mods), "imports_local": _joined(local),
        "n_py_sources": n_sources, "n_py_unparsed": n_unparsed,
        "n_pip": len(pip), "pip_results": "|".join(pip), "pip_output": " || ".join(pip_out),
        "n_tool_errors": sum(errors.values()), "tool_errors": "|".join(f"{k}:{v}" for k, v in sorted(errors.items())),
        "n_structured_calls": structured, "n_structured_rejected": len(rejected),
        "last_attempt_coerced_json": (json.dumps(coerce_numbers(rejected[-1]), sort_keys=True) if rejected else ""),
        "n_images": len(images), "archive": has_archive, "archive_ok": archive_ok, "archive_error": archive_error,
    }


def _names(dirs: list[pathlib.Path]) -> list[str]:
    out: list[str] = []
    for d in dirs:
        name, n = d.name, 2
        while name in out:
            name = f"{d.name}-{n}"
            n += 1
        out.append(name)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tsbench analyze tool-use", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--runs", nargs="+", required=True, help="scored run folders (read only)")
    ap.add_argument("--out", required=True, help="output folder; must not be inside any --runs")
    ap.add_argument("--split", default="pilot", choices=SPLITS, help="task split of the runs (default pilot)")
    ap.add_argument("--i-have-preregistered", metavar="DOI", default=None)
    a = ap.parse_args(argv)
    dirs = [pathlib.Path(d).resolve() for d in a.runs]
    out = pathlib.Path(a.out).resolve()
    for d in dirs:
        if not d.is_dir():
            ap.error(f"no run folder: {d}")
        if out == d or d in out.parents:
            ap.error("--out must not be inside --runs (run folders stay append-only)")
    why = split_refusal(dirs, a.split, a.i_have_preregistered)
    if why:
        ap.error(why)
    rows, image_rows = [], []
    cell_runs: Counter = Counter()
    cell_mods: Counter = Counter()
    for name, runs in zip(_names(dirs), dirs, strict=True):
        for run in iter_runs(runs, load_tasks(a.split, runs)):
            row = {"run_set": name, "run_id": run.run_id, "model": run.model, "condition": run.condition,
                   "effort": run.effort, "task_id": run.task_id, "k": run.k, "class": run.cls,
                   "correct": run.correct, "evaluable": run.evaluable, **run_row(run.path, run.tr)}
            rows.append(row)
            cell_runs[(run.model, run.condition)] += 1
            for mod in filter(None, row["imports"].split("|")):
                cell_mods[(run.model, run.condition, mod)] += 1
            for img in run_images(run.path, run.tr):
                rel = pathlib.PurePosixPath("images", name, run.run_id, img["name"])
                dest = out / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(img["data"])
                image_rows.append({"run_set": name, "run_id": run.run_id, "file": str(rel),
                                   **{k: img[k] for k in IMAGE_COLUMNS if k in img}})
    write_csv(out / "tool_use.csv", COLUMNS, rows)
    write_csv(out / "images.csv", IMAGE_COLUMNS, image_rows)
    write_csv(out / "imports.csv", IMPORT_COLUMNS,
              [{"model": m, "condition": c, "module": mod, "n_runs": n, "n_runs_cell": cell_runs[(m, c)]}
               for (m, c, mod), n in sorted(cell_mods.items())])
    write_readme(out, README)
    b_runs = [r for r in rows if r["condition"] == "B"]
    imported: dict = defaultdict(int)
    for r in b_runs:
        for mod in ("numpy", "scipy", "sympy"):
            imported[mod] += mod in r["imports"].split("|")
    print(f"runs: {len(rows)}, Bash commands: {sum(r['n_bash'] for r in rows)}, "
          f"rejected StructuredOutput attempts: {sum(r['n_structured_rejected'] for r in rows)} in "
          f"{sum(r['n_structured_rejected'] > 0 for r in rows)} runs, images: {len(image_rows)}, out: {out}")
    print(f"B runs: {len(b_runs)}; B runs importing numpy {imported['numpy']}, scipy {imported['scipy']}, "
          f"sympy {imported['sympy']}")
    bad = [r for r in rows if r["archive_ok"] is False]
    if bad:
        print(f"workdir archives not readable to their end: {len(bad)} (archive_ok False; their archive imports are "
              "a lower bound)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
