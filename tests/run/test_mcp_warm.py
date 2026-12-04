"""Condition C: the MCP server is started once, as claude starts it, right before each C run (no model call).

The first paid C cell failed at init ("status failed", empty tool list, empty mcp-stderr.log) because a server start
from a cold page cache takes 30 to 35 s (it reads about 600 MB of Python files) and claude 2.1.332 gives a stdio
server 30 s to connect (MCP_TIMEOUT unset). A warm start takes about 2 s.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import textwrap

from tsbench import conditions
from tsbench.run import mcp_warm

STUB = textwrap.dedent('''\
    import json, os, pathlib, sys, time
    here = pathlib.Path(__file__).parent
    mode = (here / "mode").read_text(encoding="utf-8").strip()
    (here / "env-names.txt").write_text("\\n".join(sorted(os.environ)), encoding="utf-8")
    starts = here / "starts"
    n = int(starts.read_text(encoding="utf-8")) + 1 if starts.exists() else 1
    starts.write_text(str(n), encoding="utf-8")
    if mode == "boom":
        sys.stderr.write("Traceback: boom at import\\n")
        sys.exit(1)
    if mode == "silent":
        time.sleep(60)
    if mode == "slow-once" and n == 1:
        time.sleep(4.0)
    sys.stderr.write("stub banner\\n")
    sys.stderr.flush()
    tools = [{"name": "ts_a"}, {"name": "ts_b"}]
    if mode == "golden":  # the tools of the golden listing, as the pinned server lists them
        golden = json.loads((here / "golden.json").read_text(encoding="utf-8"))
        tools = [{"name": n, "inputSchema": t["input_schema"], "outputSchema": t["out_schema"]}
                 for n, t in golden["tools"].items()]
    for line in sys.stdin:
        msg = json.loads(line)
        if msg.get("method") == "initialize":
            out = {"jsonrpc": "2.0", "id": msg["id"], "result": {"protocolVersion": "2025-06-18",
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "tanabesugano", "version": "2.1.0"}}}
        elif msg.get("method") == "tools/list":
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/message", "params": {}}) + "\\n")
            out = {"jsonrpc": "2.0", "id": msg["id"], "result": {"tools": tools}}
        else:
            continue
        sys.stdout.write(json.dumps(out) + "\\n")
        sys.stdout.flush()
''')


def stub_ts_json(tmp_path: pathlib.Path, mode: str) -> pathlib.Path:
    """A session ts.json (stderr wrapper, log argument os.devnull) whose command is a stub MCP server."""
    srv = tmp_path / "srv"
    srv.mkdir()
    script = srv / "stub-mcp"
    script.write_text(f"#!{sys.executable}\n" + STUB, encoding="utf-8")
    script.chmod(0o755)
    (srv / "mode").write_text(mode, encoding="utf-8")
    (srv / "golden.json").write_text(json.dumps(conditions.load_golden_tools()), encoding="utf-8")
    cfg = {"mcpServers": {"tanabesugano": {"type": "stdio", "command": "/bin/sh",
                                           "args": ["-c", 'exec "$0" 2>>"$1"', str(script), os.devnull]}}}
    path = tmp_path / "ts.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


ENV = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent-session-home", "TMPDIR": "/nonexistent-tmp",
       "ANTHROPIC_API_KEY": "sk-not-a-key", "ANTHROPIC_AUTH_TOKEN": "not-a-token", "LANG": "C.UTF-8"}


def test_a_warm_server_is_started_once_and_its_tools_are_counted(tmp_path):
    """The handshake runs through the session's stderr wrapper: initialize, then tools/list (a notification before
    the reply is skipped). Red before the module existed: "ImportError: cannot import name 'mcp_warm' from
    'tsbench.run'"."""
    got = mcp_warm.warm(stub_ts_json(tmp_path, "fast"), ENV, base=tmp_path)
    assert got["ok"] is True and got["limit_s"] == mcp_warm.WARM_LIMIT_S
    (attempt,) = got["attempts"]
    assert attempt["tools"] == 2 and 0 <= attempt["s"] < mcp_warm.WARM_LIMIT_S
    assert (tmp_path / "srv" / "starts").read_text(encoding="utf-8") == "1"


def test_the_warm_up_gives_the_server_no_key_and_its_own_home(tmp_path):
    """The key and the gateway token never reach the warm-up server; HOME and TMPDIR are its own, so it leaves nothing
    in the session HOME that a later run would see. Red before the module existed (the same ImportError)."""
    mcp_warm.warm(stub_ts_json(tmp_path, "fast"), ENV, base=tmp_path)
    names = set((tmp_path / "srv" / "env-names.txt").read_text(encoding="utf-8").split())
    assert "ANTHROPIC_API_KEY" not in names and "ANTHROPIC_AUTH_TOKEN" not in names
    assert {"PATH", "HOME", "TMPDIR", "LANG"} <= names
    assert not list(tmp_path.glob("tsbench-mcp-warm-*")), "the warm-up folder is removed afterwards"


def test_a_slow_start_is_repeated_until_the_handshake_is_under_the_limit(tmp_path):
    """A cold start (here 4 s against a 2.5 s limit) warms the cache; the second start is timed again. Red before the
    module existed (the same ImportError)."""
    got = mcp_warm.warm(stub_ts_json(tmp_path, "slow-once"), ENV, base=tmp_path, limit_s=2.5)
    assert [("tools" in a) for a in got["attempts"]] == [True, True]
    assert got["attempts"][0]["s"] >= 4.0 and got["attempts"][1]["s"] < 2.5
    assert got["ok"] is True


def test_a_failing_server_gives_its_stderr_and_is_not_started_again(tmp_path):
    """A server that dies gives ok False with its stderr tail, the text the empty mcp-stderr.log of a killed run never
    has. Red before the module existed (the same ImportError)."""
    got = mcp_warm.warm(stub_ts_json(tmp_path, "boom"), ENV, base=tmp_path)
    (attempt,) = got["attempts"]
    assert got["ok"] is False and "boom at import" in attempt["error"]
    assert (tmp_path / "srv" / "starts").read_text(encoding="utf-8") == "1"


def test_a_silent_server_times_out_and_is_killed(tmp_path):
    """No answer within the timeout: ok False, the error names the timeout, and the call returns. Red before the
    module existed (the same ImportError)."""
    got = mcp_warm.warm(stub_ts_json(tmp_path, "silent"), ENV, base=tmp_path, timeout_s=1.0)
    (attempt,) = got["attempts"]
    assert got["ok"] is False and "no answer within 1 s" in attempt["error"]
    assert attempt["s"] < 10


def test_the_warm_up_compares_the_listing_with_the_golden_one_and_records_the_server(tmp_path):
    """The warm-up keeps what tools/list served in the shape of the golden file and compares its listing sha256 (names,
    input and output schemas, server name and version) with that of the golden file, whose own bytes have the pinned
    sha256 (GOLDEN_TOOLS_SHA256). Red before the fix: "KeyError: 'server'" (only the tool count was kept)."""
    got = mcp_warm.warm(stub_ts_json(tmp_path, "fast"), ENV, base=tmp_path)
    golden = conditions.load_golden_tools()
    assert got["server"] == {"name": "tanabesugano", "version": "2.1.0"}
    assert got["listing_matches"] is False and got["golden_file_sha256"] == conditions.GOLDEN_TOOLS_SHA256
    assert got["golden_listing_sha256"] == conditions.listing_sha256(golden) != got["listing_sha256"]
    assert any(p.startswith("tools missing from the server") for p in got["listing_problems"])


def test_a_server_that_serves_the_golden_listing_matches(tmp_path):
    got = mcp_warm.warm(stub_ts_json(tmp_path, "golden"), ENV, base=tmp_path)
    assert got["listing_matches"] is True and got["listing_problems"] == []
    assert got["listing_sha256"] == conditions.listing_sha256(conditions.load_golden_tools())
    assert got["attempts"][-1]["tools"] == len(conditions.load_golden_tools()["tools"])


def test_a_failed_warm_up_has_no_listing_to_compare(tmp_path):
    got = mcp_warm.warm(stub_ts_json(tmp_path, "boom"), ENV, base=tmp_path)
    assert got["listing_matches"] is None and got["listing_sha256"] is None and got["server"] is None
