"""The only door to the simulation: `compute_point` and `fit_spectrum` of the installed `tanabesugano`, with a log.

Every call is noted with its inputs, so that the record of a figure says what was really computed and not what somebody
wrote down. `summary` gives, per function, the number of calls, the range of every input and one sha256 over all calls
in order. The log belongs to one analysis; `reset` empties it before the next one. `tool_descriptions` calculates
nothing and is not logged.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re

__all__ = ["compute_point", "fit_spectrum", "reset", "summary", "tool_descriptions"]

_CALLS: list[tuple[str, dict]] = []


def _plain(v):
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [_plain(x) for x in v]
    if v is None or isinstance(v, bool | str | int):
        return v
    return float(format(float(v), ".10g"))


def _note(function: str, **inputs) -> None:
    _CALLS.append((function, _plain(inputs)))


def compute_point(d_count: int, dq: float, b: float, c: float):
    from tanabesugano.mcp import _compute

    _note("compute_point", d=d_count, Dq=dq, B=b, C=c)
    return _compute.compute_point(d_count, dq, b, c)


def fit_spectrum(d_count: int, bands: list[float], **options):
    from tanabesugano.mcp import _compute

    _note("fit_spectrum", d=d_count, bands=bands, **options)
    return _compute.fit_spectrum(d_count, bands, **options)


def tool_descriptions() -> dict[str, str]:
    """Name of every tool of the installed server -> the first sentence of the description it gives to a client."""
    from tanabesugano.mcp.server import create_server

    out = {}
    for tool in asyncio.run(create_server().list_tools()):
        first = " ".join((tool.description or "").split("\n\n")[0].split())
        out[tool.name] = re.split(r"(?<=\.)\s+(?=[A-Z])", first)[0]
    return out


def reset() -> None:
    _CALLS.clear()


def _range(values: list) -> str:
    flat = [x for v in values for x in (v if isinstance(v, list) else [v])]
    if all(isinstance(x, int | float) and not isinstance(x, bool) for x in flat):
        low, high = min(flat), max(flat)
        return f"{low:.6g}" if low == high else f"{low:.6g} to {high:.6g}"
    seen = sorted({"none" if x is None else str(x) for x in flat})
    return ", ".join(seen)


def summary() -> list[dict]:
    """One entry per function: calls, input ranges, sha256 of the ordered list of calls."""
    out = []
    for function in sorted({f for f, _ in _CALLS}):
        calls = [i for f, i in _CALLS if f == function]
        names = list(dict.fromkeys(k for c in calls for k in c))
        lines = "".join(json.dumps(c, sort_keys=True) + "\n" for c in calls)
        out.append({"function": f"tanabesugano.mcp._compute.{function}", "calls": len(calls),
                    "inputs": {k: _range([c[k] for c in calls if k in c]) for k in names},
                    "calls_sha256": hashlib.sha256(lines.encode()).hexdigest()})
    return out
