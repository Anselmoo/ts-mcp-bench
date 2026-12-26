"""The 2 x 2 block of the T1 levels as typed in the programs.

The T1 levels of highest spin (d2, d3, d7, d8) form a block with the root sqrt(225 B^2 +- 180 B Dq + 100 Dq^2). Two
matrices give it:
    weak-field scheme     diagonal difference 15 B and 6 Dq, off-diagonal element 4 Dq
    strong-field scheme   diagonal difference 9 B and 10 Dq, off-diagonal element 6 B
Joining the diagonal of the first to the element 6 B of the second gives a third, wrong matrix.

Data: every program text of the runs with the shell on tasks with these d counts, also after edits of a file
(`program_edits`), read as text and never run. Computation: each square root of a quadratic form in Dq and B, and each
2 x 2 list of lists whose elements are linear in them, is evaluated at five pairs (B, Dq) of exact fractions, which
gives its coefficients. Simple assignments in front of it are followed. A root is right when its coefficients are those
above, up to a factor 4 or 1/4 and with Dq or 10Dq as the parameter; a matrix is right when it is one of the two. The
sign that tells d2 and d7 from d3 and d8 is not checked, and a few forms may belong to another pair of levels.

A run without such a form is no error: it may calculate with all determinants.

`with_mixed_element.csv` compares the reading with that of `mixed_element`, which looks for text patterns in the runs of
Sonnet on spectra with three spin-allowed bands.

Association only: the method was the choice of the run.

Falsifier: in every model most runs that type this block type only right forms.
"""

from __future__ import annotations

import ast
import pathlib
from collections import Counter
from collections.abc import Iterable, Iterator
from fractions import Fraction
from typing import NamedTuple

from tsbench_explore.data import Study2
from tsbench_explore.library_calls import radicand
from tsbench_explore.program_edits import commands, parse, states
from tsbench_explore.record import Result
from tsbench_explore.scripts import python_pieces

__all__ = ["Form", "GROUPS", "forms", "group", "run"]

D_COUNTS = (2, 3, 7, 8)
DQ = {"Dq", "dq", "DQ", "Dq_", "Dqv", "dq_val", "Dq_val", "dqq"}
DELTA = {"D", "Delta", "delta", "d", "Do", "Delta_o", "DO", "Dt", "tenDq"}
B = {"B", "b", "B_", "Bv", "B_val", "b_val"}
C = {"C", "Cc", "C_", "c"}
POINTS = [(1, 0), (0, 1), (1, 1), (2, 1), (1, 2)]  # (B, Dq); three fix a quadratic form, two check it
GROUPS = ("only right", "right and wrong", "only wrong")
HEADS = dict(zip(GROUPS, ("only correct", "both", "only wrong"), strict=True))  # the groups as the figure names them
MIXED = "weak-field diagonal with 6B"
Values = list[dict[str, Fraction]]  # one set of known names per point
Pair = tuple[Fraction, Fraction]    # coefficients of B and of Dq


class Unknown(Exception):
    """An expression that is no arithmetic of known names."""


class Form(NamedTuple):
    """One typed root or matrix; `scheme` is a coupling scheme, `MIXED`, "root" or "other"."""

    kind: str
    right: bool
    scheme: str
    text: str


def _value(node: ast.AST, names: dict[str, Fraction]) -> Fraction:
    """The value of an expression of numbers, known names, + - * / and squares.

    `max(0, x)` counts as x.

    Raises:
        Unknown: anything else, or a division by zero.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
        return Fraction(str(node.value))
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_value(node.operand, names)
    if (isinstance(node, ast.Call) and len(node.args) == 2
            and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("max", "maximum")):
        return _value(node.args[isinstance(node.args[0], ast.Constant)], names)
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Pow):
            if _value(node.right, names) == 2:
                return _value(node.left, names) ** 2
            raise Unknown
        a, b = _value(node.left, names), _value(node.right, names)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div) and b != 0:
            return a / b
    raise Unknown


def _root(node: ast.AST, known: Values) -> Form | None:
    """The square root under which `node` stands, as a form a B^2 + b B Dq + c Dq^2."""
    try:
        a, c, both, p, q = (_value(node, names) for names in known)
    except Unknown:
        return None
    b = both - a - c
    if p != 4 * a + 2 * b + c or q != a + 2 * b + 4 * c or a == 0 or c == 0:
        return None
    right = any(a > 0 and 225 / a in (1, 4, Fraction(1, 4)) and abs(b * ten * 225 / a) == 180
                and c * ten**2 * 225 / a == 100 for ten in (1, 10))
    return Form("root", right, "root", f"{float(a):g} {float(b):g} {float(c):g}")


def _matrix(node: ast.AST, known: Values) -> Form | None:
    """A 2 x 2 list of lists as the difference of its diagonal and its off-diagonal element."""
    if not (isinstance(node, ast.List) and len(node.elts) == 2
            and all(isinstance(r, ast.List) and len(r.elts) == 2 for r in node.elts)):
        return None
    cells: list[Pair] = []
    try:
        for x in (x for r in node.elts if isinstance(r, ast.List) for x in r.elts):
            v = [_value(x, names) for names in known]
            if v[2] != v[0] + v[1]:
                return None
            cells.append((v[0], v[1]))
    except Unknown:
        return None
    p, off, _other, q = cells
    d = p[0] - q[0], p[1] - q[1]
    if not any(off) or not any(d):
        return None
    scheme = "other"
    for ten in (1, 10):
        size = [abs(x) for x in (d[0], d[1] * ten, off[0], off[1] * ten)]
        if size == [9, 10, 6, 0]:
            scheme = "strong field"
        elif size == [15, 6, 0, 4]:
            scheme = "weak field"
    right = scheme != "other"
    if not right and abs(d[0]) == 15 and abs(off[0]) == 6 and off[1] == 0:
        scheme = MIXED
    return Form("matrix", right, scheme, f"diagonal {float(d[0]):g}B {float(d[1]):+g}D, "
                                         f"off-diagonal {float(off[0]):g}B {float(off[1]):+g}D")


def _assign(target: ast.AST, value: ast.AST, known: Values) -> None:
    """Keep the value of an assigned name; the parameters themselves keep their meaning."""
    if not isinstance(target, ast.Name):
        return
    name, used = target.id, {n.id for n in ast.walk(value) if isinstance(n, ast.Name)}
    if name in DQ | B | C and not used & (DQ | B | DELTA) or name in DQ and used & DELTA:
        return
    try:
        values = [_value(value, names) for names in known]
    except Unknown:
        if name not in DQ | B:
            for names in known:
                names.pop(name, None)
        return
    if name not in DQ | B:
        for names, v in zip(known, values, strict=True):
            names[name] = v


COMPOUND = ast.FunctionDef | ast.ClassDef | ast.For | ast.While | ast.If | ast.With | ast.Try


def _scan(body: Iterable[ast.stmt], known: Values) -> Iterator[Form]:
    """The forms in a list of statements in order; functions inside it are read on their own."""
    for s in body:
        if not isinstance(s, COMPOUND):
            for x in ast.walk(s):
                under = radicand(x)
                if under is not None and (not isinstance(x, ast.Call) or _calls_sqrt(x)) and (f := _root(under, known)):
                    yield f
                if f := _matrix(x, known):
                    yield f
        if isinstance(s, ast.Assign) and len(s.targets) == 1:
            t, v = s.targets[0], s.value
            pairs = [(t, v)]
            if isinstance(t, ast.Tuple) and isinstance(v, ast.Tuple) and len(t.elts) == len(v.elts):
                pairs = list(zip(t.elts, v.elts, strict=True))
            for a, b in pairs:
                _assign(a, b, known)
        if not isinstance(s, ast.FunctionDef | ast.ClassDef):
            for part in ("body", "orelse", "finalbody"):
                if isinstance(inner := getattr(s, part, None), list):
                    yield from _scan(inner, known)


def _calls_sqrt(call: ast.Call) -> bool:
    return getattr(call.func, "attr", getattr(call.func, "id", "")) == "sqrt"


def forms(tree: ast.Module) -> list[Form]:
    """Every typed root and 2 x 2 matrix in Dq and B of a program, in the module, its functions and its lambdas."""
    def fresh() -> Values:
        return [dict.fromkeys(DQ | DELTA, Fraction(dq)) | dict.fromkeys(B, Fraction(b)) for b, dq in POINTS]

    out = list(_scan(tree.body, fresh()))
    for x in ast.walk(tree):
        if isinstance(x, ast.FunctionDef):
            out += _scan(x.body, fresh())
        elif isinstance(x, ast.Lambda):
            out += _scan([ast.Expr(x.body)], fresh())
    return out


def group(found: Iterable[Form]) -> str:
    """The key of `GROUPS` for the forms of a run, "" without one."""
    seen = {f.right for f in found}
    return "" if not seen else GROUPS[1] if len(seen) == 2 else GROUPS[0] if True in seen else GROUPS[2]


def _with_mixed_element(study: Study2, runs: list[dict]) -> list[dict]:
    """Sonnet's runs by the reading of `mixed_element` and by the one here, on the tasks both read."""
    from tsbench_explore.mixed_element import SONNET, typed

    here = {r["run_id"]: r for r in runs if r["model"] == SONNET}
    n: Counter = Counter()
    for r in study.rows:
        if r["condition"] == "B" and r["model"] == SONNET and r["run_id"] in here:
            there = typed([p.tree for p in python_pieces(study.transcript(r)) if p.tree])
            n[there, here[r["run_id"]]["group"] or "no form"] += 1
    return [{"patterns": a, "forms": b, "n_runs": n[a, b]} for a in ("correct", "both", "mixed", "not found")
            for b in (*GROUPS, "no form")]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, runs, found = study.tasks(), [], Counter()
    for r in study.rows:
        if r["condition"] != "B" or tasks[r["task_id"]]["d_count"] not in D_COUNTS:
            continue
        tr = study.transcript(r)
        if not any(p.tree for p in python_pieces(tr)):
            continue
        seen = {f for s in states(commands(tr)) if (t := parse(s.source)) is not None for f in forms(t)}
        found.update((r["model"], f) for f in seen)
        runs.append({k: r[k] for k in ("run_id", "model", "task_id", "k_index")}
                    | {"group": group(seen), "n_forms": len(seen), "types_mixed": any(f.scheme == MIXED for f in seen),
                       "right": r["correct"] == "True"})
    models = list(theme.MODELS)
    counts = [{"model": m, "group": g, "n_runs": len(s), "n_right": sum(r["right"] for r in s),
               "n_with_form": sum(r["model"] == m and bool(r["group"]) for r in runs),
               "n_with_program": sum(r["model"] == m for r in runs)}
              for m in models for g in GROUPS for s in [[r for r in runs if (r["model"], r["group"]) == (m, g)]]]
    mixed = [{"model": m, "n_runs": len(s), "n_right": sum(r["right"] for r in s)}
             for m in models for s in [[r for r in runs if r["model"] == m and r["types_mixed"]]]]
    every = [{"model": m, **f._asdict(), "n_runs": n}
             for (m, f), n in sorted(found.items(), key=lambda x: (models.index(x[0][0]), -x[1], x[0][1]))]
    tables = {"counts.csv": counts, "runs.csv": runs, "mixed.csv": mixed, "forms.csv": every,
              "with_mixed_element.csv": _with_mixed_element(study, runs)}
    return Result(
        name="t1_block",
        question="Do the models type the matrix of the two T1 levels correctly?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure,
        draws=["counts.csv", "runs.csv"],
        notes=["Read as text, never run. The sign that tells d2 and d7 from d3 and d8 is not checked.",
               "The runs chose their method themselves: association, not cause."],
    )


def _block(ax, x: float, title: str, cells: tuple[str, str, str], wrong: bool) -> None:
    """One 2 x 2 matrix with its title.

    Args:
        ax: the axes, in units of about one character.
        x (float): the middle of the matrix.
        title (str): the line above it.
        cells (tuple[str, str, str]): upper left, off-diagonal and lower right element.
        wrong (bool): draw the title and the off-diagonal element in the color of a wrong value.
    """
    from tsbench_explore import theme

    ink, size = theme.COLOR["ink"], theme.TEXT["label"]
    color = theme.text_color(theme.OUTCOMES["wrong"]) if wrong else ink
    a, off, d = cells
    ax.text(x, 3.05, title, ha="center", va="bottom", fontsize=size, color=color)
    for dx, y, s, c in ((-1.9, 2, a, ink), (1.9, 2, off, color), (-1.9, 0.8, off, color), (1.9, 0.8, d, ink)):
        ax.text(x + dx, y, s, ha="center", va="center", fontsize=size, color=c)
    for side in (-1, 1):
        ax.plot([x + side * q for q in (3.7, 3.9, 3.9, 3.7)], [2.7, 2.7, 0.1, 0.1], color=ink, lw=theme.LINE["data"])


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    ink, paper = theme.COLOR["ink"], theme.COLOR["paper"]
    label, note, panel = (theme.TEXT[k] for k in ("label", "note", "panel"))
    fig, (top, ax) = theme.figure("double", 136, 2, 1, height_ratios=[1, 3])
    for x, title, cells, wrong in (
            (5, "weak-field scheme", ("$0$", "$4Dq$", "$15B + 6Dq$"), False),
            (15, "strong-field scheme", ("$0$", "$6B$", "$9B + 10Dq$"), False),
            (25, "mixed, often in Sonnet's programs", ("$0$", "$6B$", "$15B + 6Dq$"), True)):
        _block(top, x, title, cells, wrong)
    top.set(xlim=(0, 30), ylim=(-0.2, 4.2))
    top.axis("off")
    top.set_title("1  The two T$_{1(g)}$ levels, for d$^2$ and d$^7$", fontsize=panel, loc="left")
    n = {(r["model"], r["group"]): r for r in tables["counts.csv"]}
    wide = 30  # marks per line
    starts = dict(zip(GROUPS, (0, 34, 44), strict=True))
    for i, (m, token) in enumerate(theme.MODELS.items()):
        y = 4.0 * i
        for g, x0 in starts.items():
            own = sorted((r for r in tables["runs.csv"] if (r["model"], r["group"]) == (m, g)),
                         key=lambda r: not r["right"])
            across = wide if g != GROUPS[1] else 6
            for k, r in enumerate(own):
                fill = {"markerfacecolor": token["color"] if r["right"] else paper}
                ax.plot(x0 + k % across, y + 0.85 * (k // across), ls="none", clip_on=False,
                        **theme.mark(token) | {"label": "_", "markersize": 3.6, "markeredgewidth": 0.7} | fill)
            ax.text(x0 - 0.4, y - 0.62, f"{len(own)}", va="bottom", fontsize=note)
        ax.text(-2, y + 0.1, token["label"], ha="right", va="center", fontsize=label)
        ax.text(-2, y + 1.05, f"{n[m, GROUPS[0]]['n_with_form']} of {n[m, GROUPS[0]]['n_with_program']} runs",
                ha="right", va="center", fontsize=note)
    for g, x0 in starts.items():
        ax.text(x0 - 0.4, -1.9, HEADS[g], va="bottom", fontsize=label)
    ax.set(xlim=(-12, 75), ylim=(4.0 * 5 + 2.6, -3))
    ax.axis("off")
    ax.set_title("2  Runs whose programs contain the block or its root", fontsize=panel, loc="left")
    handles = [ax.plot([], [], "o", ms=4, mec=ink, mew=0.7, mfc=f)[0] for f in (ink, paper)]
    fig.legend(handles, ["answer correct", "answer wrong"], loc="outside lower center", ncols=2, frameon=False,
               fontsize=note)
    card = theme.Card(
        "Do the models type the matrix of the two T1 levels correctly?",
        "the right and the mixed matrices above one mark per run, grouped by what it typed",
        (
            ("bars of the share right", "hide the number of runs"),
            ("list of all typed forms", "too long to compare"),
        ),
    )
    return theme.finish(fig, folder, "t1_block", card)
