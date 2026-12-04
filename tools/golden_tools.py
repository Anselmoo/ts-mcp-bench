#!/usr/bin/env python3
"""Write the golden MCP tool list of a tanabesugano server: the listing the doctor compares against.

    uv run python tools/golden_tools.py .venv/bin/tanabesugano-mcp src/tsbench/data/conditions/ts-tools-2.1.0.json

Starts the server over stdio (`tsbench.run.doctor.inspect_server`, the doctor's own reader), and writes the server name
and version and, per tool, `props`, `input_schema`, `out_props` and `out_schema` as canonical JSON (sorted keys, one
space indent, UTF-8, a final newline), so the same server gives the same bytes. Print the sha256 of the file; it goes
into `tsbench.conditions.GOLDEN_TOOLS_SHA256`. Run from an empty working folder with TMPDIR and MPLCONFIGDIR set to a
scratch folder: the server writes nothing else.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

from tsbench.run.doctor import inspect_server


def listing_text(command: str) -> str:
    live = inspect_server(command, [], 120)
    body = {"server": live["server"], "version": live["version"], "tools": live["tools"]}
    return json.dumps(body, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    text = listing_text(argv[0])
    out = pathlib.Path(argv[1])
    out.write_text(text, encoding="utf-8")
    print(hashlib.sha256(out.read_bytes()).hexdigest(), out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
