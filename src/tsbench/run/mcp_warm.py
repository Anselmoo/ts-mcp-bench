"""Condition C: start the MCP server once, the way claude starts it, right before each C run. No model call.

claude 2.1.332 gives a stdio MCP server 30 s to connect (`MCP_TIMEOUT`, unset; `MCP_CONNECT_TIMEOUT_MS` is only how
long a blocking start waits for pending servers). A server start from a cold page cache reads about 600 MB of Python
files and takes 30 to 35 s on the study host; a warm one takes about 2 s. The first paid C cell lost its tools to such a
cold start ("status failed", empty tool list, and an empty mcp-stderr.log, since the server writes its first stderr
line only when it answers `initialize`). One handshake (initialize, then tools/list) through the session's own
ts.json, timed, brings the server's files into the page cache before claude starts it.

The same handshake checks the server: what tools/list serves, in the shape of the golden file (server name and version
from serverInfo, per tool the input and output property names and schemas), must have the listing sha256 of the golden
file (`conditions.listing_sha256`; the golden file's own bytes have the pinned `conditions.GOLDEN_TOOLS_SHA256`). The
result records serverInfo, both listing hashes and `listing_matches`; the runner treats a mismatch like an init
mismatch and does not start claude.
"""
from __future__ import annotations

import json
import os
import pathlib
import selectors
import signal
import subprocess
import tempfile
import time

WARM_LIMIT_S = 10.0  # a handshake slower than this is repeated: claude's connect limit is 30 s
WARM_TRIES = 3
WARM_TIMEOUT_S = 180.0
SECRET_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
PROTOCOL_VERSION = "2025-06-18"


class WarmError(Exception):
    pass


def server_command(ts_json_path: pathlib.Path | str, stderr_log: str) -> tuple[str, list[str]]:
    """(command, args) of the one server in a session ts.json, its stderr wrapper writing `stderr_log` (the session
    file has os.devnull there; a run's file has its workdir log)."""
    cfg = json.loads(pathlib.Path(ts_json_path).read_text(encoding="utf-8"))
    (srv,) = cfg["mcpServers"].values()
    return srv["command"], [stderr_log if a == os.devnull else a for a in srv.get("args", [])]


def _reply(proc: subprocess.Popen, want_id: int, deadline: float, buf: bytearray, timeout_s: float) -> dict:
    """The JSON-RPC reply with id `want_id`; notifications and other lines are skipped."""
    assert proc.stdout is not None
    fd = proc.stdout.fileno()
    with selectors.DefaultSelector() as sel:
        sel.register(fd, selectors.EVENT_READ)
        while True:
            while b"\n" in buf:
                line, _, rest = bytes(buf).partition(b"\n")
                buf[:] = rest
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("id") == want_id:
                    if "error" in msg:
                        raise WarmError(f"JSON-RPC error: {str(msg['error'])[:200]}")
                    return msg.get("result") or {}
            left = deadline - time.monotonic()
            if left <= 0 or not sel.select(left):
                raise WarmError(f"no answer within {timeout_s:g} s")
            chunk = os.read(fd, 65536)
            if not chunk:
                raise WarmError(f"the server closed its output (exit code {proc.wait(5)})")
            buf += chunk


def _stop(proc: subprocess.Popen) -> None:
    for stream in (proc.stdin, proc.stdout):
        try:
            if stream:
                stream.close()
        except OSError:
            pass
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        proc.wait(5)


def listing_of(init_result: dict, tools: list[dict]) -> dict:
    """The served listing in the shape of the golden file (as `tsbench doctor` builds it): {server, version, tools:
    {name: {props, input_schema, out_props, out_schema}}}."""
    info = init_result.get("serverInfo") or {}
    out: dict = {"server": info.get("name"), "version": info.get("version"), "tools": {}}
    for t in tools:
        if not isinstance(t, dict) or not t.get("name"):
            continue
        ins, outs = t.get("inputSchema"), t.get("outputSchema")
        out["tools"][t["name"]] = {"props": sorted((ins or {}).get("properties") or {}), "input_schema": ins,
                                   "out_props": sorted((outs or {}).get("properties") or {}), "out_schema": outs}
    return out


def handshake(command: str, args: list[str], env: dict[str, str], cwd: pathlib.Path, timeout_s: float) -> dict:
    """Start the server, send initialize, notifications/initialized and tools/list; the served listing
    (`listing_of`)."""
    proc = subprocess.Popen([command, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, cwd=cwd, start_new_session=True)
    try:
        assert proc.stdin is not None
        deadline, buf = time.monotonic() + timeout_s, bytearray()

        def send(msg: dict) -> None:
            assert proc.stdin is not None
            proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
            proc.stdin.flush()

        try:
            send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                             "clientInfo": {"name": "tsbench-warm-up", "version": "1"}}})
            init = _reply(proc, 1, deadline, buf, timeout_s)
            send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            return listing_of(init, _reply(proc, 2, deadline, buf, timeout_s).get("tools") or [])
        except BrokenPipeError as e:
            raise WarmError(f"the server closed its input (exit code {proc.wait(5)})") from e
    finally:
        _stop(proc)


def warm(ts_json_path: pathlib.Path | str, env: dict[str, str], *, base: pathlib.Path | str | None = None,
         tries: int = WARM_TRIES, limit_s: float = WARM_LIMIT_S, timeout_s: float = WARM_TIMEOUT_S) -> dict:
    """Start the server of `ts_json_path` with the run's environment `env`, without the API key or gateway token and
    with its own HOME, TMPDIR and cwd (removed afterwards), until one handshake takes at most `limit_s` (at most
    `tries` starts; a failing start is not repeated). {attempts: [{s, tools} | {s, error}], ok, limit_s, server:
    {name, version} | None, listing_sha256, golden_listing_sha256, golden_file_sha256, listing_matches (None without a
    listing), listing_problems}."""
    from tsbench import conditions

    attempts: list[dict] = []
    listing: dict | None = None
    with tempfile.TemporaryDirectory(prefix="tsbench-mcp-warm-", dir=base) as tmp:
        root = pathlib.Path(tmp)
        for sub in ("home", "tmp", "cwd"):
            (root / sub).mkdir()
        log = root / "mcp-stderr.log"
        command, args = server_command(ts_json_path, str(log))
        child = {k: v for k, v in env.items() if k not in SECRET_VARS}
        child.update(HOME=str(root / "home"), TMPDIR=str(root / "tmp"))
        for _ in range(max(1, tries)):
            t0 = time.monotonic()
            try:
                listing = handshake(command, args, child, root / "cwd", timeout_s)
            except (WarmError, OSError) as e:
                try:
                    tail = log.read_text(encoding="utf-8", errors="replace")[-300:].strip().replace("\n", " | ")
                except OSError:
                    tail = ""
                attempts.append({"s": round(time.monotonic() - t0, 3),
                                 "error": f"{type(e).__name__}: {e}" + (f"; server stderr: {tail}" if tail else "")})
                break
            attempts.append({"s": round(time.monotonic() - t0, 3), "tools": len(listing["tools"])})
            if attempts[-1]["s"] <= limit_s:
                break
    last = attempts[-1]
    golden = conditions.load_golden_tools()  # refused unless its bytes have GOLDEN_TOOLS_SHA256
    served = listing if "error" not in last else None
    return {"attempts": attempts, "ok": "error" not in last and last["s"] <= limit_s, "limit_s": limit_s,
            "server": None if served is None else {"name": served["server"], "version": served["version"]},
            "listing_sha256": None if served is None else conditions.listing_sha256(served),
            "golden_listing_sha256": conditions.listing_sha256(golden),
            "golden_file_sha256": conditions.GOLDEN_TOOLS_SHA256,
            "listing_matches": None if served is None else not conditions.compare_listing(served, golden),
            "listing_problems": [] if served is None else conditions.compare_listing(served, golden)[:5]}
