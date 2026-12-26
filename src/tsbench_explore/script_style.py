"""How the models program in the shell: libraries, source of the angular coefficients, length and branches.

Data: the Python in the shell commands of the 954 runs of condition B, parsed and never run (`scripts.python_pieces`).
A run counts when at least one of its pieces parses, as in `script_circle`; this is the base of every number except the
installs and the failed calls, whose base is all 159 runs of a model and their shell calls. A script that is sent
again counts again, because the model wrote it again; `longest` is the longest single piece of a run and does not grow
with repeats. Edits of a file with sed or perl are not seen. A piece counts as sent, also when the client refused the
call.

Computation, per run: the top-level modules it imports, the lines of code (without blank and comment lines), and how
often `if` and `elif` occur (`scripts.constructs`, conditional expressions included). `if` per 100 lines uses the pieces
that parse. A module whose file the run names itself (`fit.py`) is its own and no library. Lines hold more or less code
depending on the style, so `by_model.csv` gives `if` per 100 statements as well.

`n_short` counts the runs with fewer than `SHORT` lines. The limit was set after looking at the figure, where the runs
of two models fall into a short and a long group.

`angular` puts each run into one group, SymPy first, and says where the angular coefficients of the electron repulsion
come from (`angular_source`). `n_defines_3j` counts every run that defines a 3j function of its own, also beside SymPy.
A run that imports SymPy's functions and never calls them does not count for them; four runs do so and integrate
instead. The rule was
compared by eye with the code of all 6 runs that hold a 3j function of their own
and of 40 others. Two DeepSeek runs (K1-07, repeat 2; K6-08, repeat 2) integrate the orbitals term by term without a
routine this rule knows and stay in "none recognized".

`uniform.csv` takes the tasks on which all three repeats of a model have a program and counts those with one set of
`CORE` packages in all three. `failed_calls.csv` splits the shell calls that came back as an error. `style.csv` holds
comments, functions, docstrings and type hints. `within_repeats.csv` asks whether a feature goes with a right answer
among the repeats of one task by one model, with the estimator of `weights`.

`installs.csv` lists every command that asked for a package. It stands apart from the imports: the sandbox was offline,
its `pip` refused and printed what was installed.

The models chose themselves whether and how to program, and on which tasks. The numbers describe the approach and say
nothing about success.

Falsifier: the medians of the six models agree within a factor of two in length and in `if` per 100 lines.
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys
from collections import Counter
from statistics import median

from tsbench.score.extract import Transcript
from tsbench_explore.data import Study2
from tsbench_explore.record import Result
from tsbench_explore.scripts import CALLS, CONSTRUCTS, Piece, constructs, python_pieces
from tsbench_explore.weights import stratified, wrote_more

__all__ = ["angular_source", "by_model", "code_lines", "defines_3j", "failure", "installs", "modules",
           "run", "style", "sympy_use",
           "uniform", "within_repeats"]

ANGULAR = {"sympy": "SymPy's Wigner or Gaunt", "own": "own 3j function, without SymPy", "integrals":
    "orbitals integrated",
           "none": "none recognized"}
WIGNER = CALLS["wigner"]
HARMONICS = CALLS["harmonics"]
FACTORIAL = {"factorial", "gammaln", "lgamma"}
ARGUMENTS = 6  # of a 3j function: three j and three m
CORE = ("numpy", "scipy", "sympy")  # the packages that `uniform` compares
FEATURES = ("imports sympy", "SymPy's Wigner or Gaunt", "orbitals integrated", "a shell call failed",
            "more lines than its repeats", "longer single program than its repeats",
            "more if per 100 lines than its repeats", "more comments than its repeats")
EXCEPTION = re.compile(r"^(?:Traceback \(most recent call last\)|\w*(?:Error|Exception)\b)", re.M)

LIBRARIES = ("numpy", "scipy", "sympy", "itertools", "math")  # drawn; libraries.csv holds all
SHORT = 30  # lines
OWN_FILE = re.compile(r"([A-Za-z_]\w*)\.py\b")
INSTALL = re.compile(r"\b(?:pip3?|uv|conda|apt|apt-get)\b[^\n|;&]*?\b(?:install|add)\b(?P<rest>[^\n|;&>]*)")
INSTALLED = re.compile(r"([\w.-]+)==[\w.]+")
WHY = ("Python exception", "time limit", "other")
REFUSAL = "packages cannot be installed"


def _commands(tr: Transcript) -> list[tuple[str, str]]:
    """(id, text) of every shell command of a transcript."""
    return [(u["id"], str(u["input"].get("command", ""))) for u in tr.tool_uses if u["name"].lower() == "bash"]


def code_lines(source: str) -> int:
    """Lines that are neither blank nor only a comment."""
    return sum(bool(x.strip()) and not x.strip().startswith("#") for x in source.splitlines())


def modules(pieces: list[Piece], own: set[str]) -> dict[str, str]:
    """Top-level modules that the pieces import, with their kind.

    Args:
        pieces (list[Piece]): the Python of one run; a piece that does not parse is passed over.
        own (set[str]): names of the files that the run writes or calls itself, without `.py`.

    Returns:
        dict[str, str]: module -> "own", "standard library" or "package". A relative import is the run's own.
    """
    found = set()
    for node in (x for p in pieces if p.tree for x in ast.walk(p.tree)):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.add(node.module.split(".")[0])
    return {m: "own" if m in own else "standard library" if m in sys.stdlib_module_names else "package"
            for m in sorted(found)}


def _name(node: ast.AST) -> str:
    """The last part of a name: `gaunt` for `gaunt` and for `wigner.gaunt`."""
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _aliases(trees: list[ast.Module]) -> dict[str, str]:
    """New name -> real name, from `import x as y` and from `y = x` with a function this module looks for."""
    known = WIGNER | HARMONICS | FACTORIAL
    out = {}
    for node in (x for t in trees for x in ast.walk(t)):
        if isinstance(node, ast.ImportFrom):
            out |= {a.asname: a.name for a in node.names if a.asname}
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and _name(node.value) in known:
            out[node.targets[0].id] = _name(node.value)
    return out


def _called(tree: ast.AST, aliases: dict[str, str]) -> set[str]:
    names = {_name(x.func) for x in ast.walk(tree) if isinstance(x, ast.Call)}
    return {aliases.get(n, n) for n in names}


def angular_source(trees: list[ast.Module]) -> str:
    """Where the angular coefficients of a run come from, a key of `ANGULAR`; the first that applies.

    Args:
        trees (list[ast.Module]): the parsed pieces of the run.

    Returns:
        str: "sympy" when the run imports SymPy and calls a Wigner, Gaunt or Clebsch-Gordan function that it did not
        define, also as `__import__("sympy").physics.wigner.wigner_3j`; "own" when a
        function with the six arguments of a 3j symbol calls a factorial; "integrals" when spherical harmonics,
        Legendre functions or a quadrature over the sphere are called; else "none".
    """
    aliases, imported, called, own, harmonics = _aliases(trees), False, set(), False, False
    for tree in trees:
        mine = {x.name for x in ast.walk(tree) if isinstance(x, ast.FunctionDef)}
        names = _called(tree, aliases)
        called |= (names & WIGNER) - mine
        harmonics |= bool(names & HARMONICS)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported |= (node.module or "").split(".")[0] == "sympy"
            elif isinstance(node, ast.Import):
                imported |= any(a.name.split(".")[0] == "sympy" for a in node.names)
            elif isinstance(node, ast.FunctionDef) and len(node.args.args) == ARGUMENTS:
                own |= bool(_called(node, aliases) & FACTORIAL)
    if called and imported:
        return "sympy"
    return "own" if own else "integrals" if harmonics else "none"


def defines_3j(trees: list[ast.Module]) -> bool:
    """A run defines a function that calculates a 3j symbol itself, whether or not it uses SymPy as well.

    It has the six arguments of a 3j symbol and calls a factorial. A function that only hands its arguments to SymPy
    is not one.
    """
    aliases = _aliases(trees)
    return any(isinstance(x, ast.FunctionDef) and len(x.args.args) == ARGUMENTS
               and bool(_called(x, aliases) & FACTORIAL) for t in trees for x in ast.walk(t))


def sympy_use(trees: list[ast.Module], source: str) -> str:
    """What a run uses SymPy for.

    Args:
        trees (list[ast.Module]): the parsed pieces of the run.
        source (str): its `angular_source`.

    Returns:
        str: "" without an import, "angular coefficients", "symbolic algebra" when another name of SymPy is used, or
        "import only"; reading the version is no use.
    """
    names, packages, seen = set(), set(), False
    for node in (x for t in trees for x in ast.walk(t)):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sympy":
            seen, names = True, names | {a.asname or a.name for a in node.names}
        elif isinstance(node, ast.Import) and (own := [a for a in node.names if a.name.split(".")[0] == "sympy"]):
            seen, packages = True, packages | {(a.asname or a.name).split(".")[0] for a in own}
    if not seen:
        return ""
    if source == "sympy":
        return "angular coefficients"
    nodes = [x for t in trees for x in ast.walk(t)]
    used = any(isinstance(x, ast.Name) and x.id in names and isinstance(x.ctx, ast.Load) for x in nodes)
    used |= any(isinstance(x, ast.Attribute) and _name(x.value) in packages and x.attr != "__version__" for x in nodes)
    return "symbolic algebra" if used else "import only"


def failure(content: str) -> str:
    """Why a shell call came back as an error: "Python exception", "time limit" or "other"."""
    if EXCEPTION.search(content):
        return "Python exception"
    return "time limit" if "Command timed out" in content else "other"


def style(tr: Transcript) -> dict | None:
    """What one run programs; None when no piece of Python parses.

    Args:
        tr (Transcript): the transcript of the run.

    Returns:
        dict | None: `n_pieces`, `n_unparsed`, `lines` and `longest` over all pieces, `lines_parsed` and `statements`
        over the pieces that parse, `modules` (`modules`), `constructs` (a count per key of `CONSTRUCTS`), `angular`
        (`angular_source`), `sympy_use`, and for the pieces that parse `comments` (comment lines), `docstrings` and
        `hinted` (functions with one type hint or more).
    """
    pieces = python_pieces(tr)
    parsed = [p for p in pieces if p.tree]
    if not parsed:
        return None
    lines = [code_lines(p.source) for p in pieces]
    trees = [p.tree for p in parsed]
    functions = [x for t in trees for x in ast.walk(t) if isinstance(x, ast.FunctionDef | ast.AsyncFunctionDef)]
    source = angular_source(trees)
    own = {name for _id, text in _commands(tr) for name in OWN_FILE.findall(text)}
    return {
        "n_pieces": len(pieces),
        "n_unparsed": len(pieces) - len(parsed),
        "lines": sum(lines),
        "longest": max(lines),
        "lines_parsed": sum(code_lines(p.source) for p in parsed),
        "statements": sum(isinstance(x, ast.stmt) for p in parsed for x in ast.walk(p.tree)),
        "modules": modules(parsed, own),
        "constructs": sum((constructs(t) for t in trees), Counter()),
        "angular": source,
        "defines_3j": defines_3j(trees),
        "sympy_use": sympy_use(trees, source),
        "comments": sum(x.strip().startswith("#") for p in parsed for x in p.source.splitlines()),
        "docstrings": sum(ast.get_docstring(f) is not None for f in functions),
        "hinted": sum(f.returns is not None or any(a.annotation for a in f.args.args) for f in functions),
    }


def installs(tr: Transcript) -> list[dict]:
    """Every command of a run that asks for packages, with what came back.

    Args:
        tr (Transcript): the transcript of the run.

    Returns:
        list[dict]: `packages` as asked, `preinstalled` (all of them stand in the list that the sandbox printed) and
        `reply`: "refused", "list only" when the command cut the refusal off and kept the list, or "other".
    """
    replies = {r["tool_use_id"]: r["content"] for r in tr.tool_results}
    out = []
    for uid, text in _commands(tr):
        for m in INSTALL.finditer(text):
            words = re.sub(r"\s\d$", "", m["rest"]).split()  # the 2 of 2>&1 is no package
            packages = [w for w in words if not w.startswith("-")]
            reply = replies.get(uid, "")
            there = set(INSTALLED.findall(reply))
            out.append({"packages": " ".join(packages), "preinstalled": bool(packages) and set(packages) <= there,
                        "reply": "refused" if REFUSAL in reply else "list only" if there else "other"})
    return out


def uniform(runs: list[dict], models: list[str]) -> list[dict]:
    """Tasks on which every repeat of a model has a program, and those whose repeats import the same of `CORE`.

    Args:
        runs (list[dict]): rows of `runs.csv`.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per model with `n_tasks` and `n_same`.
    """
    out = []
    for m in models:
        tasks: dict[str, list[tuple]] = {}
        for r in (r for r in runs if r["model"] == m):
            tasks.setdefault(r["task_id"], []).append(tuple(r[x] for x in CORE))
        full = [v for v in tasks.values() if len(v) == 3]
        out.append({"model": m, "n_tasks": len(full), "n_same": sum(len(set(v)) == 1 for v in full)})
    return out


def within_repeats(runs: list[dict], models: list[str]) -> list[dict]:
    """Right runs with and without each feature, raw and among the repeats of one task by one model.

    Args:
        runs (list[dict]): rows of `runs.csv` with `right` and `failed_call`.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: per feature of `FEATURES` one row for all models (`model` is "all") and one per model: the
        Mantel-Haenszel `difference` in points (`weights.stratified`), `n_informative`, the runs in strata whose
        repeats differ in the feature, and `n_strata`, these strata.
    """
    groups: dict[tuple, list[dict]] = {}
    for r in runs:
        groups.setdefault((r["model"], r["task_id"]), []).append(r)
    did: dict[str, list[dict]] = {f: [] for f in FEATURES}
    plain = {"imports sympy": lambda r: r["sympy"], ANGULAR["sympy"]: lambda r: r["angular"] == "sympy",
             ANGULAR["integrals"]: lambda r: r["angular"] == "integrals",
             "a shell call failed": lambda r: r["failed_call"]}
    ranked = dict(zip(FEATURES[len(plain):], ("lines", "longest", "if_per_100_lines", "comment_share"), strict=True))
    for rows in groups.values():
        for f, test in plain.items():
            did[f] += [r | {"did": bool(test(r))} for r in rows]
        for f, key in ranked.items():
            more = wrote_more([r[key] for r in rows])
            did[f] += [r | {"did": x} for r, x in zip(rows, more, strict=True) if x is not None]
    out = []
    for f, rows in did.items():
        for m in ("all", *models):
            own = [r for r in rows if m in ("all", r["model"])]
            strata: dict[tuple, set[bool]] = {}
            for r in own:
                strata.setdefault((r["model"], r["task_id"]), set()).add(r["did"])
            difference, n = stratified(own)
            out.append({"condition": "B", "factor": f, "model": m, "difference": difference, "n_informative": n,
                        "n_strata": sum(len(v) == 2 for v in strata.values())})
    return out


def by_model(runs: list[dict], asked: list[dict], n_runs: Counter, models: list[str]) -> list[dict]:
    """The numbers of the figure per model.

    Args:
        runs (list[dict]): rows of `runs.csv`.
        asked (list[dict]): rows of `installs.csv`.
        n_runs (Counter): runs with the shell per model, with and without a program.
        models (list[str]): model ids in the order of the figure; a model without a program gets zeros and None.

    Returns:
        list[dict]: one row per model. The medians are over runs; `if_per_100_lines` and `if_per_100_statements` pool
        all programs of the model.
    """
    out = []
    for m in models:
        s = [r for r in runs if r["model"] == m]
        total = {k: sum(r[k] for r in s) for k in ("n_pieces", "n_unparsed", "n_if", "lines_parsed", "statements")}
        out.append({
            "model": m, "n_runs": n_runs[m], "n_with_program": len(s), "n_pieces": total["n_pieces"],
            "n_unparsed": total["n_unparsed"], "n_short": sum(r["lines"] < SHORT for r in s),
            **{f"median_{k}": median(r[k] for r in s) if s else None
               for k in ("lines", "longest", "n_if", "if_per_100_lines")},
            "if_per_100_lines": 100 * total["n_if"] / total["lines_parsed"] if s else None,
            "if_per_100_statements": 100 * total["n_if"] / total["statements"] if s else None,
            **{f"n_angular_{k}": sum(r["angular"] == k for r in s) for k in ANGULAR},
            "n_defines_3j": sum(r["defines_3j"] for r in s),
            **{f"n_sympy_{k.split()[0]}": sum(r["sympy_use"] == k for r in s)
               for k in ("angular coefficients", "symbolic algebra", "import only")},
            "n_runs_install": len({(r["task_id"], r["k_index"]) for r in asked if r["model"] == m})})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    runs, used, asked, n_runs, built = [], Counter(), [], Counter(), Counter()
    calls, failed, habits = Counter(), Counter(), Counter()
    for r in study.rows:
        if r["condition"] != "B":
            continue
        n_runs[r["model"]] += 1
        who = {k: r[k] for k in ("model", "task_id", "k_index")}
        tr = study.transcript(r)
        asked += [who | x for x in installs(tr)]
        shell = {uid for uid, _text in _commands(tr)}
        wrong = [failure(str(x["content"])) for x in tr.tool_results if x["tool_use_id"] in shell and x["is_error"]]
        calls[r["model"]] += len(shell)
        failed.update((r["model"], why) for why in wrong)
        if (s := style(tr)) is None:
            continue
        n = s["constructs"]["if"] + s["constructs"]["elif"]
        runs.append(who | {k: s[k] for k in ("n_pieces", "n_unparsed", "lines", "longest", "lines_parsed",
            "statements")}
                    | {"n_if": n, "if_per_100_lines": 100 * n / s["lines_parsed"], "angular": s["angular"],
                        "defines_3j": s["defines_3j"],
                       "sympy_use": s["sympy_use"], "comment_share": s["comments"] / (s["comments"] +
                           s["lines_parsed"]),
                       "failed_call": bool(wrong), "right": r["correct"] == "True"}
                    | {x: s["modules"].get(x) in ("package", "standard library") for x in LIBRARIES})
        used.update((r["model"], name, kind) for name, kind in s["modules"].items() if kind != "own")
        habits.update({(r["model"], k): s[k] for k in ("comments", "docstrings", "hinted")})
        built.update({(r["model"], k): v for k, v in s["constructs"].items()})
    models = list(theme.MODELS)
    per_model = by_model(runs, asked, n_runs, models)
    size = {r["model"]: r["n_with_program"] for r in per_model}
    lines = {m: sum(r["lines_parsed"] for r in runs if r["model"] == m) for m in models}
    names = sorted({k[1:] for k in used}, key=lambda k: (-sum(used[m, *k] for m in models), k))
    libraries = [{"library": name, "kind": kind, "model": m, "n_runs": used[m, name, kind], "n_with_program": size[m],
                  "share": used[m, name, kind] / size[m]} for name, kind in names for m in models]
    parts = [{"construct": text, "model": m, "n": built[m, k], "per_100_lines": 100 * built[m, k] / lines[m]}
             for k, text in CONSTRUCTS.items() for m in models]
    failures = [{"model": m, "n_calls": calls[m], "n_failed": sum(failed[m, w] for w in WHY),
                 **{f"n_{w.replace(' ', '_')}": failed[m, w] for w in WHY},
                 "share_failed": sum(failed[m, w] for w in WHY) / calls[m]} for m in models]
    looks = [{"model": m, "n_lines": lines[m], "n_comment_lines": habits[m, "comments"],
              "comment_share": habits[m, "comments"] / (habits[m, "comments"] + lines[m]), "n_functions": built[m,
                  "def"],
              "functions_per_100_lines": 100 * built[m, "def"] / lines[m], "n_docstrings": habits[m, "docstrings"],
              "n_functions_with_type_hints": habits[m, "hinted"]} for m in models]
    totals = [{"n_commands": len(asked), "n_preinstalled": sum(r["preinstalled"] for r in asked),
               **{f"n_{k.replace(' ', '_')}": sum(r["reply"] == k for r in asked)
                  for k in ("refused", "list only", "other")}}]
    return Result(
        name="script_style",
        question="How do the models program?",
        tables={k: (list(v[0]), v) for k, v in {
            "runs.csv": runs, "by_model.csv": per_model, "libraries.csv": libraries, "constructs.csv": parts,
            "installs.csv": asked, "install_totals.csv": totals, "uniform.csv": uniform(runs, models),
            "failed_calls.csv": failures, "style.csv": looks, "within_repeats.csv": within_repeats(runs,
                models)}.items()},
        figure=figure,
        draws=["runs.csv", "by_model.csv", "libraries.csv"],
        notes=["The models chose themselves whether and how to program: approach, not success.",
               "A script that is sent again counts again."],
    )


def _strip(ax, runs: list[dict], per_model: dict[str, dict], key: str) -> None:
    """One mark per run and column, the median of the column as a bar with its value.

    Args:
        ax: the axes of the panel.
        runs (list[dict]): rows of `runs.csv`.
        per_model (dict[str, dict]): rows of `by_model.csv` by model.
        key (str): the column of `runs.csv` on the y axis; its median is `median_<key>`.
    """
    from tsbench_explore import theme

    for x, (m, token) in enumerate(theme.MODELS.items()):
        own = sorted((r for r in runs if r["model"] == m), key=lambda r: (r["task_id"], r["k_index"]))
        at = [x - 0.33 + 0.5 * k / max(len(own) - 1, 1) for k in range(len(own))]
        ax.plot(at, [r[key] for r in own], ls="none", clip_on=False,
                **theme.mark(token) | {"markersize": 2.4, "markeredgewidth": 0.5, "label": "_"})
        middle = per_model[m][f"median_{key}"]
        ax.plot([x - 0.37, x + 0.21], [middle] * 2, color=theme.COLOR["ink"], lw=theme.LINE["strong"], zorder=4)
        ax.text(x + 0.24, middle, f"{round(middle, 1):g}", va="center", fontsize=theme.TEXT["label"])
    ax.set(xlim=(-0.5, len(theme.MODELS) - 0.5))
    ax.tick_params(axis="x", which="both", length=0)


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.cm import ScalarMappable
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme

    label, note, panel = (theme.TEXT[k] for k in ("label", "note", "panel"))
    models, per = list(theme.MODELS), {r["model"]: r for r in tables["by_model.csv"]}
    cmap, norm = theme.share_map()
    fig, (ax, bx, cx) = theme.figure("double", 182, 3, 1, height_ratios=[1.75, 1.35, 1.35])
    share = {(r["library"], r["model"]): r["share"] for r in tables["libraries.csv"]}
    share |= {(f"angular {k}", m): per[m][f"n_angular_{k}"] / per[m]["n_with_program"] for k in ANGULAR for m in models}
    at = {name: y for y, name in enumerate(LIBRARIES)}
    at |= {f"angular {k}": y + len(LIBRARIES) + 0.9 for y, k in enumerate(ANGULAR)}
    for name, y in at.items():
        for x, m in enumerate(models):
            v = share[name, m]
            ax.add_patch(Rectangle((x - 0.5, y - 0.5), 1, 1, facecolor=cmap(norm(v)), edgecolor=theme.COLOR["paper"],
                                   linewidth=theme.LINE["data"]))
            ax.text(x, y, f"{100 * v:.0f} %", ha="center", va="center", fontsize=label,
                    color=theme.COLOR["paper" if v > 0.6 else "ink"])
    ax.set(xlim=(-0.5, len(models) - 0.5), ylim=(max(at.values()) + 0.5, -0.5))
    ax.set_yticks(list(at.values()), [*LIBRARIES, *ANGULAR.values()], fontsize=label)
    ax.text(-0.5, len(LIBRARIES) - 0.03, "2  Source of the angular coefficients", va="center", fontsize=panel)
    ax.set_xticks(range(len(models)),
        [f"{theme.MODELS[m]['label']}\n{per[m]['n_with_program']} of {per[m]['n_runs']} runs" for m in models],
                  fontsize=label)
    ax.tick_params(axis="both", which="both", length=0, labeltop=True, labelbottom=False)
    ax.spines[:].set_visible(False)
    bar = fig.colorbar(ScalarMappable(norm, cmap), ax=ax, aspect=18, pad=0.01)
    bar.set_ticks([0, 0.5, 1], labels=["0", "50 %", "100 %"])
    bar.set_label("Share of the runs with a program", fontsize=note)
    _strip(bx, tables["runs.csv"], per, "lines")
    bx.set(yscale="log", ylabel="Lines of code per run (log scale)")
    _strip(cx, tables["runs.csv"], per, "if_per_100_lines")
    cx.set(ylim=(0, None), ylabel="$if$ and $elif$ per 100 lines")
    for a in (bx, cx):
        a.set_xticks(range(len(models)), [theme.MODELS[m]["label"] for m in models], fontsize=label)
    for a, title in ((ax, "1  Libraries that the programs import"), (bx, "3  Length of the programs"),
                     (cx, "4  Branches in the programs")):
        a.set_title(title, fontsize=panel, loc="left")
    card = theme.Card(
        "How do the models program?",
        "share of runs per library above one mark per run for length and branches",
        (
            ("bars of means", "hide the spread between runs"),
            ("one plot of length against branches", "hides the libraries"),
        ),
    )
    return theme.finish(fig, folder, "script_style", card)
