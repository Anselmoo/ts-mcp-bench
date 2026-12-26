"""The Python code the models wrote in the shell, taken out of the commands and parsed.

A shell command holds Python in two ways: as a heredoc (`python3 - <<'EOF'`, `cat > fit.py <<'EOF'`) or as the argument
of `python3 -c`. Each is one piece and is parsed with `ast`, never run. A piece that does not parse (cut off, or a
syntax error of the model) keeps `tree = None` and is counted. Not seen: edits of an existing file with sed or perl, and
what a file holds that the model wrote in another way.
"""
from __future__ import annotations

import ast
import re
import shlex
import warnings
from collections import Counter
from dataclasses import dataclass

from tsbench.score.extract import Transcript

__all__ = ["CONSTRUCTS", "INGREDIENTS", "Piece", "constructs", "ingredients", "python_pieces"]

HEREDOC = re.compile(r"^(?P<head>[^\n]*?)<<-?\s*(['\"]?)(?P<tag>\w+)\2(?P<rest>[^\n]*)\n"
                     r"(?P<body>.*?)^\s*(?P=tag)[ \t]*$", re.S | re.M)
PYTHON = re.compile(r"python|\.py\b")
INLINE = re.compile(r"python3?\b[^\n|;&]*?\s-c\s+(?=['\"])")

CONSTRUCTS = {"if": "if", "elif": "elif", "else": "else", "for": "for loop", "while": "while loop",
              "comprehension": "comprehension", "def": "own function", "lambda": "lambda", "class": "class",
              "try": "try / except"}

# ingredient -> names of the functions that show it
CALLS = {
    "eigenvalues": {"eigvalsh", "eigh", "eig", "eigvals", "eigenvals", "eigsh", "eigh_tridiagonal"},
    "least_squares": {"least_squares", "curve_fit", "lstsq", "leastsq"},
    "minimizer": {"minimize", "differential_evolution", "basinhopping", "dual_annealing", "shgo", "minimize_scalar",
                  "fmin"},
    "root": {"brentq", "fsolve", "root", "root_scalar", "bisect", "newton", "nsolve"},
    "wigner": {"wigner_3j", "wigner_6j", "gaunt", "clebsch_gordan", "real_gaunt", "CG"},
    "harmonics": {"sph_harm", "sph_harm_y", "Ynm", "lpmv", "leggauss"},
    "determinants": {"combinations"},
    "grid": {"linspace", "arange", "logspace", "meshgrid", "product"},
    "symbolic": {"symbols", "Symbol", "simplify", "expand", "factor", "charpoly", "Matrix"},
}
INGREDIENTS = {"determinants": "determinants", "wigner": "Wigner or Gaunt\ncoefficients",
               "harmonics": "spherical\nharmonics", "matrix": "matrix typed\nby hand", "eigenvalues": "eigenvalues",
               "least_squares": "least squares", "minimizer": "minimizer", "root": "root finding",
               "grid": "grid of values", "symbolic": "symbolic algebra"}


@dataclass(frozen=True)
class Piece:
    source: str
    tree: ast.Module | None


def _piece(source: str) -> Piece:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")   # invalid escapes in the models' strings
            return Piece(source, ast.parse(source))
    except (SyntaxError, ValueError):
        return Piece(source, None)


def _inline(command: str) -> list[str]:
    found = []
    for m in INLINE.finditer(command):
        lexer = shlex.shlex(command[m.end():], posix=True, punctuation_chars=True)
        lexer.whitespace_split, lexer.commenters = True, ""
        try:
            found.append(lexer.get_token() or "")
        except ValueError:          # no closing quotation: the command was cut off
            found.append(command[m.end():])
    return found


def python_pieces(tr: Transcript) -> list[Piece]:
    """Every piece of Python in the shell commands of a transcript, in order."""
    pieces = []
    for use in tr.tool_uses:
        if use["name"].lower() != "bash":
            continue
        command = str(use["input"].get("command", ""))
        docs = list(HEREDOC.finditer(command))
        pieces += [_piece(d["body"]) for d in docs if PYTHON.search(d["head"] + d["rest"])]
        pieces += [_piece(s) for s in _inline(HEREDOC.sub("", command))]
    return pieces


def constructs(tree: ast.Module) -> Counter:
    """How often each of CONSTRUCTS occurs; an elif counts as elif, not as if and not as else."""
    n: Counter = Counter()
    elifs = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            follow = node.orelse
            chained = len(follow) == 1 and isinstance(follow[0], ast.If) and follow[0].col_offset == node.col_offset
            if chained:
                elifs.add(follow[0])
            elif follow:
                n["else"] += 1
            n["elif" if node in elifs else "if"] += 1   # walk meets a parent before its children
        elif isinstance(node, ast.IfExp):
            n["if"] += 1
            n["else"] += 1
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            n["for"] += 1
        elif isinstance(node, ast.While):
            n["while"] += 1
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            n["comprehension"] += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            n["def"] += 1
        elif isinstance(node, ast.Lambda):
            n["lambda"] += 1
        elif isinstance(node, ast.ClassDef):
            n["class"] += 1
        elif isinstance(node, ast.Try):
            n["try"] += 1
    return n


def _typed_matrix(node: ast.AST) -> bool:
    """A square list of lists, 2 x 2 or larger, with at least one entry that is computed from a name."""
    if not isinstance(node, ast.List) or len(node.elts) < 2:
        return False
    rows = [r for r in node.elts if isinstance(r, ast.List)]
    return (len(rows) == len(node.elts) and all(len(r.elts) == len(rows) for r in rows)
            and any(isinstance(x, ast.Name) for x in ast.walk(node)))


def leaves_a_band_out(call: ast.Call, n_bands: int | None) -> bool:
    """`combinations` over the bands of the task, as in `combinations(bands, 3)`: a search for a foreign band.

    Every such pool in the runs of Study 2 has "band" in its name, is called `b` or `others`, or is a range of 3 or 4
    or as long as the list of bands. The other pools are orbitals, spin orbitals or determinants, and in a few runs
    lists of levels; none of these runs counts as a derivation for that reason alone."""
    pool = ast.unparse(call.args[0]) if call.args else ""
    return "band" in pool.lower() or pool in {"b", "others", "range(3)", "range(4)", f"range({n_bands})"}


def ingredients(tree: ast.Module, n_bands: int | None = None) -> set[str]:
    """Which of INGREDIENTS the code uses, from the names it calls and the matrices it spells out.

    `n_bands` is the number of bands in the task; it tells a choice of bands from a choice of orbitals."""
    called = set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if name != "combinations" or not leaves_a_band_out(node, n_bands):
                called.add(name)
        elif _typed_matrix(node):
            found.add("matrix")
    return found | {k for k, names in CALLS.items() if names & called}
