"""The files a run writes in the shell, followed through its edits: heredocs, `cat >>`, `cp`, `sed -i`, Python edits.

`scripts.python_pieces` sees what a run writes as Python. A run also changes a file afterwards, with `sed -i` or with a
Python program that replaces text. Here the shell commands are replayed on text, so that every state of a file is known.
Nothing of a model is executed: `sed` is a small reader of the commands the runs use (s, d, i, a, c), and of a Python
edit only constants, `read`, `replace`, `split`, slices and `+` are evaluated.

An edit that this reader does not understand leaves the file as it was.
"""

from __future__ import annotations

import ast
import re
import shlex
import warnings
from collections.abc import Callable
from dataclasses import dataclass

from tsbench.score.extract import Transcript
from tsbench_explore.scripts import HEREDOC, INLINE

__all__ = ["State", "commands", "parse", "sed", "states"]

SED = re.compile(r"\bsed\s+(?=-i|-E -i|-r -i|'|\"|-e|s)")
COPY = re.compile(r"\b(cp|mv)\s+(\S+\.py)\s+(\S+\.py)")
WRITE = re.compile(r"(>>?)\s*([\w./~$-]+\.py)\b")
TEE = re.compile(r"(tee(?: -a)?)\s+([\w./-]+\.py)")
REDIRECT = re.compile(r"^[^\n]*?\.py'?\s*>\s*(\S+\.py)")
GROUPS = "(){}|+?"
Files = dict[str, str]
Edit = tuple[list[tuple[str, str | int]], str, str, str, str]  # addresses, command, pattern or text, replacement, flags


class Unknown(Exception):
    """An expression or option outside the few forms that are followed."""


@dataclass(frozen=True)
class State:
    """One program text at the time it was written, edited or run inline; `edited` marks the text after an edit."""

    source: str
    edited: bool


def commands(tr: Transcript) -> list[str]:
    """The shell commands of a run in order."""
    return [str(u["input"].get("command", "")) for u in tr.tool_uses if u["name"].lower() == "bash"]


def parse(source: str) -> ast.Module | None:
    """The syntax tree, None when the text is no Python."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(source)
    except (SyntaxError, ValueError):
        return None


def _base(name: str) -> str:
    return name.strip("'\"").rsplit("/", 1)[-1]


def _bracket_end(p: str, i: int) -> int:
    """Index after the bracket expression that starts at `i`."""
    j = i + 1
    if p[j:j + 1] == "^":
        j += 1
    if p[j:j + 1] == "]":
        j += 1
    while j < len(p) and p[j] != "]":
        j += 1
    return j + 1


def _regex(p: str, extended: bool) -> str:
    """The Python pattern of a sed pattern; in the basic form `(` is a character and `\\(` a group."""
    out, i = "", 0
    while i < len(p):
        c = p[i]
        if c == "\\" and i + 1 < len(p):
            n = p[i + 1]
            out += n if not extended and n in GROUPS else "\n" if n == "n" else "\\" + n
            i += 2
        elif c == "[":
            j = _bracket_end(p, i)
            out += p[i:j].replace("\\", "\\\\")
            i = j
        else:
            literal = not extended and (c in GROUPS or (c == "*" and out in ("", "^"))
                                        or (c == "^" and i > 0 and p[i - 2:i] != "\\(")
                                        or (c == "$" and i < len(p) - 1))
            out += "\\" + c if literal else c
            i += 1
    return out


def _replacement(r: str, m: re.Match) -> str:
    out, i = "", 0
    while i < len(r):
        if r[i] == "\\" and i + 1 < len(r):
            n = r[i + 1]
            out += "\n" if n == "n" else (m.group(int(n)) or "") if n.isdigit() else n
            i += 2
        else:
            out += m.group(0) if r[i] == "&" else r[i]
            i += 1
    return out


def _field(s: str, i: int, end: str) -> tuple[str, int]:
    """Text from `i` to the next unescaped `end`, and the index after it."""
    out = ""
    while i < len(s) and s[i] != end:
        if s[i] == "\\" and i + 1 < len(s):
            out += s[i + 1] if s[i + 1] == end and end != "|" else s[i:i + 2]
            i += 2
        else:
            out += s[i]
            i += 1
    return out, i + 1


def _addresses(script: str, i: int) -> tuple[list[tuple[str, str | int]], int]:
    found: list[tuple[str, str | int]] = []
    while True:
        if script[i] == "/":
            p, i = _field(script, i + 1, "/")
            found.append(("regex", p))
        elif m := re.compile(r"\d+").match(script, i):
            found.append(("line", int(m.group())))
            i = m.end()
        elif script[i] == "$":
            found.append(("last", 0))
            i += 1
        if script[i:i + 1] != ",":
            return found, i
        i += 1


def _edits(script: str) -> list[Edit]:
    """The commands of a sed script.

    Raises:
        Unknown: a command other than s, d, i, a and c.
    """
    out: list[Edit] = []
    i = 0
    while True:
        while i < len(script) and script[i] in " ;\n\t}":
            i += 1
        if i >= len(script):
            return out
        at, i = _addresses(script, i)
        while script[i] == " ":
            i += 1
        c, i = script[i], i + 1
        if c == "s":
            end = script[i]
            old, i = _field(script, i + 1, end)
            new, i = _field(script, i, end)
            flags = re.compile(r"[gI0-9p]*").match(script, i)
            out.append((at, c, old, new, flags.group() if flags else ""))
            i += len(out[-1][4])
        elif c == "d":
            out.append((at, c, "", "", ""))
        elif c in "iac":
            out.append((at, c, re.sub(r"^\\?\s*\n?", "", script[i:]).replace("\\n", "\n"), "", ""))
            return out
        else:
            raise Unknown(c)


def sed(script: str, text: str, extended: bool = False) -> str:
    """The text after `sed script`.

    Args:
        script (str): the sed script.
        text (str): the text to edit.
        extended (bool): the pattern form of `-E`.

    Raises:
        Unknown: a command of the script is not followed.
    """
    lines, tail = text.split("\n"), text.endswith("\n")
    if text == "" or tail:
        lines = lines[:-1]
    edits, out, inside = _edits(script), [], {}

    def hit(address: tuple[str, str | int], n: int, line: str) -> bool:
        kind, value = address
        if kind == "regex":
            return re.search(_regex(str(value), extended), line) is not None
        return n == (len(lines) if kind == "last" else value)

    def past(address: tuple[str, str | int], n: int) -> bool:
        return address[0] == "line" and n >= int(address[1])

    for n, line in enumerate(lines, 1):
        before, after, kept = [], [], True
        for k, (at, c, old, new, flags) in enumerate(edits):
            if len(at) == 2 and inside.get(k):
                on, inside[k] = True, not (hit(at[1], n, line) or past(at[1], n))
            else:
                on = hit(at[0], n, line) if at else True
                if len(at) == 2:
                    inside[k] = on and not past(at[1], n)
            if not on:
                continue
            if c == "s":
                pattern = re.compile(_regex(old, extended), re.I if "I" in flags else 0)
                line = pattern.sub(lambda m, r=new: _replacement(r, m), line, count=0 if "g" in flags else 1)
            elif c == "d":
                kept = False
                break
            elif c == "c":
                line = old
            else:
                (before if c == "i" else after).append(old)
        out += [*before, *([line] if kept else []), *after]
    return "\n".join(out) + ("\n" if tail or text == "" else "")


def _text(node: ast.AST, names: dict[str, str], files: Files) -> str:
    """The value of a string expression over constants, known names and files.

    Raises:
        Unknown: another kind of expression; KeyError, ValueError or IndexError when a file or a piece is not there.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _text(node.left, names, files) + _text(node.right, names, files)
    if isinstance(node, ast.Subscript):
        return _part(node, names, files)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        f = node.func
        if isinstance(source := f.value, ast.Call) and (
                f.attr == "read_text" or f.attr == "read" and getattr(source.func, "id", "") == "open"):
            return files[_base(_text(source.args[0], names, files))]
        if f.attr == "replace":
            old, new = (_text(x, names, files) for x in node.args[:2])
            count = int(getattr(node.args[2], "value", -1)) if len(node.args) > 2 else -1
            return _text(f.value, names, files).replace(old, new, count)
    raise Unknown


def _part(node: ast.Subscript, names: dict[str, str], files: Files) -> str:
    """`text.split(x)[n]`, or a slice whose ends are given by `index` or `find`."""
    call, where = node.value, node.slice
    if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "split"
            and isinstance(where, ast.Constant) and isinstance(where.value, int)):
        by = _text(call.args[0], names, files) if call.args else None
        return _text(call.func.value, names, files).split(by)[where.value]
    if not isinstance(where, ast.Slice):
        raise Unknown
    ends = []
    for q in (where.lower, where.upper):
        if q is None:
            ends.append(None)
        elif isinstance(q, ast.Call) and isinstance(q.func, ast.Attribute) and q.func.attr in ("index", "find"):
            ends.append(getattr(_text(q.func.value, names, files), q.func.attr)(_text(q.args[0], names, files)))
        else:
            raise Unknown
    return _text(call, names, files)[ends[0]:ends[1]]


def _tried(f: Callable[[], str]) -> str | None:
    try:
        return f()
    except (Unknown, KeyError, ValueError, IndexError, AttributeError, TypeError):
        return None


def _python_edit(source: str, files: Files) -> tuple[str, list[str]]:
    """Follow the text edits of a Python program.

    Args:
        source (str): the program; `exec(open(f).read())` is replaced by the text of the file.
        files (Files): the files by name; what the program writes is stored here.

    Returns:
        tuple[str, list[str]]: the program and the names of the files it wrote.
    """
    if (tree := parse(source)) is None:
        return source, []
    names: dict[str, str] = {}
    body, changed = [], []
    for s in tree.body:
        if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
            value = _tried(lambda s=s: _text(s.value, names, files))
            names.pop(s.targets[0].id, None)
            if value is not None:
                names[s.targets[0].id] = value
        call = s.value if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) else None
        if call is not None and call.args:
            f, first = call.func, call.args[0]
            if getattr(f, "id", "") == "exec":
                text = _tried(lambda first=first: _text(first, names, files))
                if text is not None and (inner := parse(text)) is not None:
                    body += inner.body
                    continue
            if isinstance(f, ast.Attribute) and f.attr in ("write", "write_text") and isinstance(f.value, ast.Call):
                target = f.value.args
                text = _tried(lambda first=first: _text(first, names, files))
                name = _tried(lambda target=target: _base(_text(target[0], names, files)))
                mode = getattr(target[1], "value", "w") if len(target) > 1 else "w"
                if text is not None and name is not None:
                    files[name] = files.get(name, "") + text if "a" in str(mode) else text
                    changed.append(name)
        body.append(s)
    return ast.unparse(ast.Module(body, [])), changed


def _tokens(text: str) -> shlex.shlex:
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split, lexer.commenters = True, ""
    return lexer


def _sed_call(rest: str, files: Files) -> list[str]:
    """Carry out one `sed` command on the known files; the names of the files that hold the result.

    Args:
        rest (str): the command line after `sed`.
        files (Files): the files by name, changed in place.

    Raises:
        Unknown: the command prints only (`-n`) or is not followed; ValueError when a quotation does not end.
    """
    lexer, tokens = _tokens(rest), []
    while len(tokens) <= 12 and (x := lexer.get_token()) is not None and not re.fullmatch(r"[;&|<>()]+", x):
        tokens.append(x)
    in_place, extended = any(x.startswith("-i") for x in tokens), bool({"-E", "-r"} & set(tokens))
    redirect, words, scripts, it = REDIRECT.search(rest), [], [], iter(tokens)
    for x in it:
        if x == "-e":
            scripts.append(next(it, ""))
        elif x == "-n":
            raise Unknown(x)
        elif not x.startswith("-"):
            words.append(x)
    if not scripts and words:
        scripts = [words.pop(0)]
    known = []
    for x in words:
        if _base(x) not in files:
            break
        known.append(_base(x))
    if not in_place and not redirect:
        return []
    made = []
    for f in known:
        text = files[f]
        for s in scripts:
            text = sed(s, text, extended)
        made.append(f if in_place or not redirect else _base(redirect[1]))
        files[made[-1]] = text
    return made


def _heredoc(m: re.Match, files: Files) -> list[State]:
    head, body = m["head"] + " " + m["rest"], m["body"]
    if g := WRITE.search(head) or TEE.search(head):
        name = _base(g[2])
        files[name] = files.get(name, "") + body if g[1] in (">>", "tee -a") else body
        return [State(files[name], False)]
    if "python" in head:
        source, changed = _python_edit(body, files)
        return [State(source, False), *(State(files[f], True) for f in changed)]
    return []


def _inline(rest: str, files: Files) -> list[State]:
    try:
        source = _tokens(rest).get_token() or ""
    except ValueError:  # the command was cut off before the quotation ended
        source = rest
    source, changed = _python_edit(source, files)
    return [State(source, False), *(State(files[f], True) for f in changed)]


def states(shell: list[str]) -> list[State]:
    """Every program text of a run in order: as written, after each edit, and as run inline.

    Args:
        shell (list[str]): the shell commands of the run (`commands`).
    """
    files: Files = {}
    out: list[State] = []
    for command in shell:
        docs = list(HEREDOC.finditer(command))
        mask = list(command)  # the bodies of the heredocs hold no shell commands
        for d in docs:
            mask[d.start("body"):d.end()] = [c if c == "\n" else " " for c in mask[d.start("body"):d.end()]]
        flat = "".join(mask)
        found = [(d.start(), "heredoc", d) for d in docs]
        for kind, pattern in (("inline", INLINE), ("sed", SED), ("copy", COPY)):
            found += [(m.start(), kind, m) for m in pattern.finditer(flat)]
        for _at, kind, m in sorted(found, key=lambda x: x[0]):
            if kind == "heredoc":
                out += _heredoc(m, files)
            elif kind == "inline":
                out += _inline(command[m.end():], files)
            elif kind == "copy":
                if _base(m[2]) in files:
                    files[_base(m[3])] = files[_base(m[2])]
            else:
                try:
                    out += [State(files[f], True) for f in _sed_call(command[m.end():], files)]
                except (Unknown, ValueError, IndexError, re.error):
                    continue
    return out
