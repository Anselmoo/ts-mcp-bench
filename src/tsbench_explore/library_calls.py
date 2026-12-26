"""Which library functions the programs of a run name, and which steps of the calculation they show.

The rules are those of an audit of all programs of condition B. A name is resolved through the imports of its piece, the
simple assignments (`f = np.linalg.eigvalsh`) and, where a piece uses a name that it does not import, the imports of the
other pieces of the run. A name the model defines or binds itself is its own. The text after `sed -i` and after text
edits by Python counts as a piece too (`program_edits`).

Checked by eye in 30 runs, 5 per model: of 396 resolved names none was wrong and 2 were missed; both stood only in text
edits, which are read since. The form `__import__("sympy").physics.wigner.gaunt`, found outside that sample in 11 runs,
is resolved as well.

A name in a program is no proof that the line ran.
"""

from __future__ import annotations

import ast
import builtins
import importlib
import re
from collections.abc import Iterable, Iterator
from typing import NamedTuple

from tsbench.score.extract import Transcript
from tsbench_explore.program_edits import commands, parse, states
from tsbench_explore.scripts import CALLS, python_pieces

__all__ = ["STEPS", "exists", "own_grid", "own_root", "program_trees", "steps", "uses"]

LIBRARIES = {"numpy", "scipy", "sympy", "matplotlib", "mpmath", "math", "cmath", "itertools", "functools",
             "collections", "fractions", "statistics", "random", "operator", "decimal"}
STAR = {  # what `from x import *` brings in, as far as programs of this kind use it
    "sympy": "Matrix symbols Symbol Rational simplify expand factor solve nsolve sqrt eye zeros diag integrate diff "
             "lambdify N Eq Poly roots S pi Function cos sin exp I conjugate factorial binomial series limit pprint "
             "latex det cancel together collect radsimp nsimplify solveset real_roots",
    "numpy": "array zeros ones linspace arange sqrt sort dot argsort abs sum linalg eye diag exp pi allclose round "
             "conj outer kron einsum argmin",
    "math": "sqrt factorial pi cos sin exp comb floor log atan2",
    "itertools": "combinations product permutations",
    "sympy.physics.wigner": "wigner_3j wigner_6j wigner_9j gaunt clebsch_gordan real_gaunt racah",
}
FITS = {"least_squares", "curve_fit", "lstsq", "minimize", "minimize_scalar", "differential_evolution", "basinhopping",
        "dual_annealing", "shgo", "brute", "brentq", "bisect", "fsolve", "root", "root_scalar", "newton", "nsolve",
        "findroot"}
EIGENVALUES = {"eigvalsh": "eigvalsh", "eigh": "eigh", "eig": "general solver (eig, eigvals)",
               "eigvals": "general solver (eig, eigvals)"}
ROOT, GRID = "own closed root", "own grid"
# name of a step -> the group of the calculation it belongs to
STEPS = {
    "eigvalsh": "eigenvalues", "eigh": "eigenvalues", "general solver (eig, eigvals)": "eigenvalues",
    "SymPy eigenvals": "eigenvalues", ROOT: "eigenvalues",
    "least_squares": "fit", "minimize": "fit", "fsolve": "fit", "brentq": "fit", "root": "fit",
    "differential_evolution": "fit", GRID: "fit", "minimize_scalar": "fit", "nsolve": "fit", "solve": "fit",
    "lstsq": "fit", "root_scalar": "fit",
    "gaunt": "angular part", "wigner_3j": "angular part", "clebsch_gordan": "angular part",
    "spherical harmonics": "angular part",
}
ANGULAR = {"gaunt": "gaunt", "real_gaunt": "gaunt", "wigner_3j": "wigner_3j", "clebsch_gordan": "clebsch_gordan",
           "CG": "clebsch_gordan"}
PLAIN = {"max", "maximum", "float", "abs", "Rational"}  # calls that may stand inside a square root
NO_PARAMETER = {"np", "math", "sp", "x", "y", "z", "i", "j", "S", "s2", "n", "l", "m", "S2", "ss", "xx"}
PARAMETER = re.compile(r"^(dq|b|c|d|delta|x|r|cb|ratio|ec|ed)(_?\w{0,5})$")


class Use(NamedTuple):
    """A name of a library in a program: its full path, or `method.<name>` for a call on an unknown object."""

    path: str
    called: bool


def program_trees(tr: Transcript) -> list[ast.Module]:
    """The parsed programs of a run, then every file as it stood after an edit; empty without a program that parses."""
    trees = [p.tree for p in python_pieces(tr) if p.tree]
    if not trees:
        return []
    return trees + [t for s in states(commands(tr)) if s.edited and (t := parse(s.source)) is not None]


def _name(node: ast.AST) -> str:
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def _dotted(node: ast.AST) -> tuple[str | None, list[str]]:
    """First name and the attributes after it; `__import__("x")` gives the first name "import x"."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.insert(0, node.attr)
        node = node.value
    if (isinstance(node, ast.Call) and _name(node.func) == "__import__" and node.args
            and isinstance(node.args[0], ast.Constant)):
        return f"import {node.args[0].value}", parts
    return (node.id if isinstance(node, ast.Name) else None), parts


def _imports(tree: ast.Module) -> dict[str, str]:
    """Name in the program -> full path."""
    out: dict[str, str] = {}
    for x in ast.walk(tree):
        if isinstance(x, ast.Import):
            out |= {a.asname: a.name for a in x.names if a.asname}
            out |= {(top := a.name.split(".")[0]): top for a in x.names if not a.asname}
        elif isinstance(x, ast.ImportFrom) and not x.level:
            for a in x.names:
                if a.name == "*":
                    out = {w: f"{x.module}.{w}" for w in STAR.get(x.module or "", "").split()} | out
                else:
                    out[a.asname or a.name] = f"{x.module}.{a.name}"
    return out


def _path(node: ast.AST, known: dict[str, str], own: set[str], elsewhere: dict[str, str]) -> str | None:
    first, rest = _dotted(node)
    if first is None:
        return None
    if first.startswith("import "):
        return ".".join([first.removeprefix("import "), *rest]) if rest else None
    if first in known:
        return ".".join([known[first], *rest])
    if first in own:
        return None
    if first in elsewhere:
        return ".".join([elsewhere[first], *rest])
    return f"builtins.{first}" if not rest and hasattr(builtins, first) else None


def _bound(tree: ast.Module) -> set[str]:
    """Names that the piece defines or binds itself."""
    return {x.name if isinstance(x, ast.FunctionDef | ast.ClassDef) else x.arg if isinstance(x, ast.arg) else x.id
            for x in ast.walk(tree) if isinstance(x, ast.FunctionDef | ast.ClassDef | ast.arg)
            or isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}


def uses(trees: list[ast.Module]) -> list[Use]:
    """Every library name that the programs of one run load.

    Args:
        trees (list[ast.Module]): `program_trees` of the run.

    Returns:
        list[Use]: one entry per place in the text. Python's own functions are left out.
    """
    elsewhere: dict[str, str] = {}
    for t in trees:
        elsewhere = _imports(t) | elsewhere
    out = []
    for t in trees:
        known, own = _imports(t), _bound(t)
        nodes = list(ast.walk(t))
        for x in nodes:  # a function of the model with the name of an import is its own
            if isinstance(x, ast.FunctionDef):
                known.pop(x.name, None)
        for x in nodes:
            if (isinstance(x, ast.Assign) and len(x.targets) == 1 and isinstance(x.targets[0], ast.Name)
                    and isinstance(x.value, ast.Attribute | ast.Name)):
                p = _path(x.value, known, own, elsewhere)
                if p and not p.startswith("builtins."):
                    known.setdefault(x.targets[0].id, p)
        called = {id(x.func) for x in nodes if isinstance(x, ast.Call)}
        inner = {id(x.value) for x in nodes if isinstance(x, ast.Attribute)}
        for x in nodes:
            if not isinstance(x, ast.Attribute | ast.Name) or not isinstance(x.ctx, ast.Load) or id(x) in inner:
                continue
            p = _path(x, known, own, elsewhere)
            if p and p.split(".")[0] in LIBRARIES:
                out.append(Use(p, id(x) in called))
            elif p is None and isinstance(x, ast.Attribute) and id(x) in called:
                out.append(Use(f"method.{x.attr}", True))
    return out


def radicand(node: ast.AST) -> ast.AST | None:
    """What stands under a square root, written as `sqrt(x)`, `root(x)` or `x ** 0.5`; None for anything else."""
    if isinstance(node, ast.Call) and _name(node.func) in ("sqrt", "root") and len(node.args) == 1:
        return node.args[0]
    if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant)
            and node.right.value == 0.5):
        return node.left
    return None


def _is_square(node: ast.AST) -> bool:
    """`x ** 2`, `x * x` or `a * x * x`."""
    if not isinstance(node, ast.BinOp):
        return False
    if isinstance(node.op, ast.Pow):
        return isinstance(node.right, ast.Constant) and node.right.value == 2
    if not isinstance(node.op, ast.Mult):
        return False
    left = [node.left]
    if isinstance(node.left, ast.BinOp) and isinstance(node.left.op, ast.Mult):
        left.append(node.left.right)
    return any(not isinstance(x, ast.Constant) and ast.dump(x) == ast.dump(node.right) for x in left)


def _quadratic(node: ast.AST) -> bool:
    """A sum with a square over at least two parameters; the discriminant of a x^2 + b x + c does not count."""
    nodes = list(ast.walk(node))
    if any(isinstance(x, ast.Call) and _name(x.func) not in PLAIN for x in nodes):
        return False
    if not (isinstance(node, ast.Call) or isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Sub)):
        return False
    names = {x.id for x in nodes if isinstance(x, ast.Name)} - NO_PARAMETER
    return (any(map(_is_square, nodes)) and len(names) >= 2
            and not {n.lower().rstrip("12") for n in names} <= {"a", "b", "c"})


def own_root(tree: ast.Module) -> bool:
    """The program solves a 2 x 2 block by its own formula: a square root of a quadratic form in the parameters."""
    values: dict[str, list[ast.AST]] = {}
    for x in ast.walk(tree):
        if isinstance(x, ast.Assign) and len(x.targets) == 1 and isinstance(x.targets[0], ast.Name):
            values.setdefault(x.targets[0].id, []).append(x.value)
    under = (r for x in ast.walk(tree) if (r := radicand(x)) is not None)
    return any(_quadratic(r) or isinstance(r, ast.Name) and any(map(_quadratic, values.get(r.id, []))) for r in under)


def _called(node: ast.AST) -> set[str]:
    return {_name(x.func) for x in ast.walk(node) if isinstance(x, ast.Call)}


def _keeps_the_best(test: ast.Compare) -> bool:
    names = [x.id.lower() for x in ast.walk(test) if isinstance(x, ast.Name)]
    text = ast.unparse(test)
    return (isinstance(test.ops[0], ast.Lt | ast.LtE) and any("best" in n or "min" in n for n in names)
            or "best" in text and "[0]" in text)


def own_grid(tree: ast.Module) -> bool:
    """The program searches a grid of parameter values itself.

    That is a loop over `arange`, `linspace` or `range` that keeps the best value and calls no optimizer, `meshgrid`
    with `argmin`, or `min` over a comprehension on such a range.
    """
    text = ast.unparse(tree)
    if "meshgrid" in text and "argmin" in text:
        return True
    for x in ast.walk(tree):
        if isinstance(x, ast.For):
            body = ast.Module(x.body, [])
            if not {"arange", "linspace", "range"} & _called(x.iter) or _called(body) & FITS:
                continue
            targets = {n.id.lower() for n in ast.walk(x.target) if isinstance(n, ast.Name)}
            if (any(map(PARAMETER.match, targets)) and not targets & {"det", "d1", "d2", "dn"}
                    and any(isinstance(c, ast.Compare) and _keeps_the_best(c) for c in ast.walk(body))):
                return True
        elif isinstance(x, ast.Call) and _name(x.func) in ("min", "argmin", "sorted"):
            if any(isinstance(g, ast.comprehension) and {"arange", "linspace"} & _called(g.iter) for g in ast.walk(x)):
                return True
    return False


def _step(path: str) -> str | None:
    """The step that a library function shows, None for all others."""
    library, name = path.split(".")[0], path.rsplit(".", 1)[-1]
    if library in ("numpy", "scipy") and name in EIGENVALUES:
        return EIGENVALUES[name]
    if name in ("eigenvals", "eigenvects"):
        return "SymPy eigenvals"
    if path in ("numpy.roots", "sympy.roots") or path.endswith("Polynomial.roots"):
        return ROOT
    if library == "sympy" and name in ANGULAR:
        return ANGULAR[name]
    if library in ("numpy", "scipy", "sympy") and name in CALLS["harmonics"]:
        return "spherical harmonics"
    if library in ("numpy", "scipy", "mpmath", "sympy") and not path.startswith("numpy.linalg.solve"):
        return {"solve": "solve", "findroot": "nsolve"}.get(name, name if name in FITS else None)
    return None


def steps(trees: list[ast.Module], found: Iterable[Use]) -> set[str]:
    """The steps of `STEPS` that the programs of a run show.

    Args:
        trees (list[ast.Module]): `program_trees` of the run.
        found (Iterable[Use]): `uses` of these trees.
    """
    def shown() -> Iterator[str | None]:
        yield from (_step(u.path) for u in found)
        yield ROOT if any(map(own_root, trees)) else None
        yield GRID if any(map(own_grid, trees)) else None

    return {s for s in shown() if s}


def exists(path: str) -> bool:
    """The full path leads to something in the installed library."""
    parts = path.split(".")
    for n in range(len(parts), 0, -1):
        try:
            found = importlib.import_module(".".join(parts[:n]))
        except ImportError:
            continue
        for p in parts[n:]:
            if not hasattr(found, p):
                return False
            found = getattr(found, p)
        return True
    return False
