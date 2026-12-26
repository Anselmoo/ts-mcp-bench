"""The three benchmark conditions and the init-event check that guards them.

A: no tools at all.
(In every condition `StructuredOutput` is also present: see STRUCTURED_TOOL.)
B: the Bash tool only, inside Claude Code's sandbox (see `sandbox.py`).
C: no built-in tools, only the tanabesugano MCP server.

`check_init` compares the first stream-json event of a run (the `system`/`init` event)
with what the condition promises. Any mismatch stops the attempt: the runner starts the run again
(up to `runner.INIT_ATTEMPTS` attempts) and then stops the invocation, since a run that silently had
the wrong tools would measure the wrong thing.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import urllib.parse
from dataclasses import dataclass

from tsbench.core import resource

MCP_SERVER_NAME = "tanabesugano"
MCP_TOOL_PREFIX = f"mcp__{MCP_SERVER_NAME}__"

# The answer is enforced with `--json-schema`; Claude Code then adds a built-in output tool to every condition.
# It is an output channel, not a capability, so check_init requires it and the A/B/C rules ignore it.
STRUCTURED_TOOL = "StructuredOutput"

# Turn limit per condition (`--max-turns`): the single source of truth; the plan records it per run.
# Study 2: one limit for A, B and C, so that the limit is no difference between the conditions. Study 1
# had A 15, B 40, C 25; A needed at most 5 turns there, and only open models in B and C reached their limit.
MAX_TURNS: dict[str, int] = {"A": 40, "B": 40, "C": 40, "C_named": 40}
# Study 2: the wall limit of one run in seconds, the same for A, B and C; every plan record carries it. A run that hits
# it ends with outcome `timeout`: evaluable and wrong (docs/methods.md).
WALL_TIMEOUT_S: dict[str, int] = {"A": 1800, "B": 1800, "C": 1800, "C_named": 1800}
# The exploratory arm C_named: condition C in every respect but its system prompt, whose one sentence names the MCP
# server ("If tools or an MCP server are available in this session, you may use them." for "If tools are available in
# this session, you may use them."). It is in no hypothesis family, a preregistered plan refuses it, and it runs only
# after the confirmatory run.
EXPLORATORY_CONDITIONS = ("C_named",)
SYSTEM_PROMPT_STEM = {"C_named": "prompts/named.txt"}  # the stem of its `<stem>_<schema>.txt` system prompts
NAMED_PROMPT_SHA256 = {"fit_v3": "84f36d40a454a103df0d7b024672e4b320584846993ee5e25cefae7df4603ef5",
                       "interval_v3": "b1e29d0eccafe80698e1316318b00fd0622df86ffeb5958229cd6292a5d45e7e",
                       "series_v3": "d5f7ca639f584696a5ada5d17a6efab9cca8ad8f2866492fc9e5501b9ca86af6"}

# Tools whose result is an image. A model that takes text only makes the gateway answer HTTP 500 "is not a
# multimodal model" after such a result.
IMAGE_TOOLS = (f"{MCP_TOOL_PREFIX}ts_plot_png", f"{MCP_TOOL_PREFIX}ts_emit_png")
GATEWAY_URL = "https://chat-ai.academiccloud.de"  # the default gateway endpoint (Anthropic-compatible)


def gateway_base_url(value: str | None) -> str:
    """`scheme://host[:port]` of an `ANTHROPIC_BASE_URL`, or `GATEWAY_URL` when it is unset or not a URL. User,
    password, path and query are dropped, so that nothing secret is recorded."""
    try:
        parsed = urllib.parse.urlsplit(str(value or "").strip())
        host, port = parsed.hostname, parsed.port
    except ValueError:
        return GATEWAY_URL
    if parsed.scheme not in ("http", "https") or not host:
        return GATEWAY_URL
    host = f"[{host}]" if ":" in host else host
    return f"{parsed.scheme}://{host}" + (f":{port}" if port else "")


def gateway_label(url: str | None) -> str:
    """How a page names the endpoint of a gateway run: `gateway` for the default endpoint `GATEWAY_URL` (also when
    nothing was recorded), else `gateway <host[:port]>`, for example the local LiteLLM proxy of contrib/gateway."""
    base = gateway_base_url(url) if url else GATEWAY_URL
    if base == GATEWAY_URL:
        return "gateway"
    return "gateway " + base.split("://", 1)[1]


# A gateway model is text-only iff the `input` list the gateway's /v1/models gives for it lacks "image". That list is
# read at plan build from a snapshot file of /v1/models (`tsbench plan build --gateway-models FILE`) and recorded in
# the plan header (`gateway_models`), never kept as a hand list here: the served models change.
IMAGE_INPUT = "image"

# The `gwdg-*` names that `contrib/gateway/litellm.yaml` exposes (what the operator passes as --model through the
# proxy) -> the native gateway id behind each one: a snapshot is looked up by the native id, and `verify-run-set`
# accepts either as the served id.
GATEWAY_ALIASES: dict[str, str] = {
    "gwdg-deepseek-v4.1-flash": "deepseek-v4.1-flash-1017",
    "gwdg-gemma-4-31b": "gemma-4-31b-it",
    "gwdg-glm-5.3-flash": "glm-5.3-flash",
    "gwdg-llama-3.1-8b": "meta-llama-3.1-8b-instruct",
    "gwdg-qwen3-30b-a3b-instruct": "qwen3-30b-a3b-instruct-2507",
    "gwdg-qwen3-coder-next": "qwen3-coder-next",
    "gwdg-qwen3.5-397b": "qwen3.5-397b-a17b",
    "gwdg-qwen3.6-35b-a3b": "qwen3.6-35b-a3b",
    "gwdg-qwen3.8-27b": "qwen3.8-27b",
}


class GatewayModelsError(ValueError):
    """A /v1/models snapshot that cannot be read, or a model it does not list."""


def read_gateway_models(path: pathlib.Path | str) -> dict:
    """{"sha256": of the file bytes, "inputs": {model id: [input kinds] or None}} of a /v1/models snapshot, the JSON the
    gateway returns (`{"data": [{"id": ..., "input": [...], ...}, ...]}`). An entry with a string `id` but no list of
    strings as `input` is kept as None: that model is unusable (`model_inputs` refuses it), the others are not
    affected; an entry without a string `id` names no model and is skipped. Raises GatewayModelsError when the file
    is not such a JSON object with a `data` list."""
    path = pathlib.Path(path)
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8")).get("data")
    except (OSError, ValueError, AttributeError) as e:
        raise GatewayModelsError(f"{path}: not a /v1/models snapshot ({e})") from None
    if not isinstance(data, list):
        raise GatewayModelsError(f"{path}: not a /v1/models snapshot (no `data` list)")
    inputs: dict[str, list[str] | None] = {}
    for entry in data:
        if not (isinstance(entry, dict) and isinstance(entry.get("id"), str)):
            continue
        kinds = entry.get("input")
        ok = isinstance(kinds, list) and all(isinstance(x, str) for x in kinds)
        inputs[entry["id"]] = list(kinds) if ok else None
    return {"sha256": hashlib.sha256(raw).hexdigest(), "inputs": inputs}


def model_inputs(model: str, inputs: dict[str, list[str] | None]) -> list[str]:
    """The input kinds of `model` (a native id or a `gwdg-*` alias) in a snapshot's `inputs`; raises
    GatewayModelsError when the snapshot does not list it or lists it without an `input` list."""
    for key in (model, GATEWAY_ALIASES.get(model, model)):
        if key in inputs:
            if inputs[key] is None:
                raise GatewayModelsError(f"gateway model {model!r} has no `input` list in the /v1/models snapshot")
            return list(inputs[key])
    raise GatewayModelsError(f"gateway model {model!r} is not in the /v1/models snapshot")


# The golden tool list of the pinned server (tanabesugano 2.1.0), written by tools/golden_tools.py from a fresh 2.1.0
# server over stdio. It records the server name and version and, per tool, the input property names (`props`), the
# full input schema (`input_schema`: types, defaults, enums, required inputs, descriptions), the output property names
# (`out_props`) and the full output schema (`out_schema`). The file is refused when its bytes do not have this sha256.
GOLDEN_TOOLS_FILE = "conditions/ts-tools-2.1.0.json"
GOLDEN_TOOLS_SHA256 = "864b884b5bd680662acb12fa7984159979b51161f0b38afb1047bd3f2ffc941c"
LISTING_FIELDS = ("props", "input_schema", "out_props", "out_schema")


def load_golden_tools(path: pathlib.Path | None = None) -> dict:
    """The golden listing {server, version, tools: {name: {props, out_props, out_schema}}}. Raises ValueError when the
    file does not have the pinned sha256 (GOLDEN_TOOLS_SHA256)."""
    path = resource(GOLDEN_TOOLS_FILE) if path is None else pathlib.Path(path)
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != GOLDEN_TOOLS_SHA256:
        raise ValueError(f"{path.name}: sha256 {digest} is not the pinned {GOLDEN_TOOLS_SHA256}")
    return json.loads(data.decode("utf-8"))


def golden_tool_names() -> list[str]:
    """The tool names of the golden listing as the claude init event shows them (`mcp__tanabesugano__<name>`)."""
    return sorted(MCP_TOOL_PREFIX + name for name in load_golden_tools()["tools"])


def listing_sha256(listing: dict) -> str:
    """sha256 of the canonical JSON of what a listing records: server, version and every tool with its LISTING_FIELDS.
    The order of the tools does not matter."""
    tools = {name: {f: (spec or {}).get(f) for f in LISTING_FIELDS}
             for name, spec in sorted((listing.get("tools") or {}).items())}
    body = {"server": listing.get("server"), "version": listing.get("version"), "tools": tools}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def compare_listing(listing: dict, golden: dict | None = None) -> list[str]:
    """The differences between a live listing (the shape of the golden file) and the golden one; [] = the same.
    Checks the server name, the version, the tool names and, per tool, every recorded field, then the listing hash."""
    golden = load_golden_tools() if golden is None else golden
    problems: list[str] = []
    if listing.get("server") != golden["server"]:
        problems.append(f"server name {listing.get('server')!r}, golden {golden['server']!r}")
    if listing.get("version") != golden["version"]:
        problems.append(f"server version {listing.get('version')}, golden {golden['version']}")
    have, want = listing.get("tools") or {}, golden["tools"]
    missing, extra = sorted(set(want) - set(have)), sorted(set(have) - set(want))
    if missing:
        problems.append("tools missing from the server: " + ", ".join(missing))
    if extra:
        problems.append("tools the golden file does not have: " + ", ".join(extra))
    for name in sorted(set(want) & set(have)):
        fields = [f for f in LISTING_FIELDS if (have[name] or {}).get(f) != want[name].get(f)]
        if fields:
            problems.append(f"tool {name} differs in {', '.join(fields)}")
    if listing_sha256(listing) != listing_sha256(golden):
        problems.append(f"schema sha256 {listing_sha256(listing)[:12]}, golden {listing_sha256(golden)[:12]}")
    return problems


# What `check_init` demands per condition, as data: the single statement of the rule. The plan records it per run
# (`tools_expected`) and the runner checks the record still equals it. C: exactly the golden tool names (minus the
# tools a run disallows).
TOOLS_EXPECTED: dict[str, dict] = {
    "A": {"tools": [], "mcp_servers": []},
    "B": {"tools": ["Bash"], "mcp_servers": []},
    "C": {"mcp_prefix": MCP_TOOL_PREFIX, "mcp_servers": [MCP_SERVER_NAME], "mcp_tools": golden_tool_names(),
          "golden_sha256": GOLDEN_TOOLS_SHA256},
}
TOOLS_EXPECTED["C_named"] = copy.deepcopy(TOOLS_EXPECTED["C"])


def tools_expected(cond_key: str) -> dict:
    """A copy of what `check_init` demands of condition `cond_key`."""
    try:
        return copy.deepcopy(TOOLS_EXPECTED[cond_key])
    except KeyError:
        raise ValueError(f"unknown condition {cond_key!r}; choose from {sorted(TOOLS_EXPECTED)}") from None


def max_turns(cond_key: str) -> int:
    try:
        return MAX_TURNS[cond_key]
    except KeyError:
        raise ValueError(f"unknown condition {cond_key!r}; choose from {sorted(MAX_TURNS)}") from None


def wall_timeout_s(cond_key: str) -> int:
    try:
        return WALL_TIMEOUT_S[cond_key]
    except KeyError:
        raise ValueError(f"unknown condition {cond_key!r}; choose from {sorted(WALL_TIMEOUT_S)}") from None


def disallowed_tools(cond_key: str, model: str, gateway: bool,
                     inputs: dict[str, list[str]] | None = None) -> list[str]:
    """Tools to pass to `--disallowedTools`: the image tools for condition C with a gateway model whose input lacks
    "image" in the /v1/models snapshot `inputs` (model id -> input kinds, see `read_gateway_models`), else [].
    A gateway C run needs the snapshot: without one, or for a model it does not list, GatewayModelsError."""
    if cond_key not in ("C", "C_named") or not gateway:
        return []
    if inputs is None:
        raise GatewayModelsError(f"gateway model {model!r} in condition {cond_key}: no /v1/models snapshot "
                                 "(--gateway-models FILE) to tell whether it takes images")
    return [] if IMAGE_INPUT in model_inputs(model, inputs) else list(IMAGE_TOOLS)


SCHEMAS_DIR = resource("schemas")


@dataclass(frozen=True)
class AnswerSchema:
    """One answer schema as it is passed to `--json-schema` (compact text) and pinned in the plan (its sha256)."""

    name: str
    path: pathlib.Path
    schema: dict
    compact: str
    sha256: str


def _load_schema(name: str) -> AnswerSchema:
    path = SCHEMAS_DIR / f"{name}.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    compact = json.dumps(schema, separators=(",", ":"))
    return AnswerSchema(name, path, schema, compact, hashlib.sha256(compact.encode("utf-8")).hexdigest())


# `fit`: Dq / B / C / out_of_scope (the fit classes); `curve`: points on a term diagram (curve class);
# `batch`: one result per input value (batch class); `pairing`: term nodes and shared-term edges (pairing class);
# `diagram`: six levels at each of nine Dq/B points plus an optional image path and sha256 (diagram class).
# Study 2 (task set v3): `fit_v3` (each parameter a number, "undetermined" or null, optional `reasons`),
# `interval_v3` (a determined parameter as {low, high}) and `series_v3` (one entry per member of a series).
# `get_answer_schema(record["answer_schema"])` is what reaches `--json-schema` (see Condition.flags).
DEFAULT_ANSWER_SCHEMA = "fit"
ANSWER_SCHEMAS: dict[str, AnswerSchema] = {n: _load_schema(n) for n in ("fit", "curve", "batch", "pairing", "diagram",
                                                                         "fit_v3", "interval_v3", "series_v3")}


def get_answer_schema(name: str | None = None) -> AnswerSchema:
    """The schema called `name` (None = the default, `fit`)."""
    try:
        return ANSWER_SCHEMAS[name or DEFAULT_ANSWER_SCHEMA]
    except KeyError:
        raise ValueError(f"unknown answer schema {name!r}; choose from {sorted(ANSWER_SCHEMAS)}") from None


# The sha256 of the `fit` schema: the plan pin `answer_schema_sha256`.
ANSWER_SCHEMA_SHA256: str = ANSWER_SCHEMAS["fit"].sha256


@dataclass(frozen=True)
class Condition:
    key: str
    label: str
    tools: str  # value of --tools ("" = none)
    uses_settings: bool = False  # B: sandbox settings file
    uses_mcp: bool = False  # C: rendered MCP config

    def flags(self, *, settings_path: str | None = None, mcp_config_path: str | None = None,
              answer_schema: str = DEFAULT_ANSWER_SCHEMA, disallowed: list[str] | tuple[str, ...] = ()) -> list[str]:
        """The condition-specific part of argv; `--json-schema <compact schema>` is always last."""
        out = ["--tools", self.tools]
        if self.uses_settings:
            if not settings_path:
                raise ValueError(f"condition {self.key} needs a sandbox settings file")
            # --allowedTools Bash: in -p mode a command Claude Code's permission parser cannot analyse
            # (e.g. a heredoc writing a script) is otherwise denied, so B could not write code.
            # The sandbox, not the prompt, confines B; the tools stay ["Bash"].
            out += ["--settings", settings_path, "--allowedTools", "Bash"]
        if self.uses_mcp:
            if not mcp_config_path:
                raise ValueError(f"condition {self.key} needs an MCP config file")
            out += ["--mcp-config", mcp_config_path, "--allowedTools", f"{MCP_TOOL_PREFIX}*"]
        if disallowed:
            out += ["--disallowedTools", *disallowed]
        return out + ["--json-schema", get_answer_schema(answer_schema).compact]


CONDITIONS: dict[str, Condition] = {
    "A": Condition("A", "no tools", tools=""),
    "B": Condition("B", "Bash in sandbox", tools="Bash", uses_settings=True),
    "C": Condition("C", "tanabesugano MCP", tools="", uses_mcp=True),
    "C_named": Condition("C_named", "tanabesugano MCP, the system prompt names the server", tools="", uses_mcp=True),
}


def get(key: str) -> Condition:
    try:
        return CONDITIONS[key]
    except KeyError:
        raise ValueError(f"unknown condition {key!r}; choose from {sorted(CONDITIONS)}") from None


def check_init(
    cond: Condition, init_event: dict, model: str, disallowed: list[str] | tuple[str, ...] = ()
) -> list[str]:
    """Return the mismatches between an init event and the condition (empty list = fine).

    `disallowed`: tools passed to `--disallowedTools`. They must be absent from the init tool list; the rest of the
    list is judged by the same rules, so a C init without `ts_plot_png` / `ts_emit_png` is fine."""
    problems: list[str] = []
    if not isinstance(init_event, dict) or init_event.get("type") != "system" or init_event.get("subtype") != "init":
        return ["first event is not a system/init event"]

    tools = init_event.get("tools")
    servers = init_event.get("mcp_servers")
    if not isinstance(tools, list):
        problems.append(f"init has no tools list (got {tools!r})")
        tools = []
    if not isinstance(servers, list):
        problems.append(f"init has no mcp_servers list (got {servers!r})")
        servers = []

    if STRUCTURED_TOOL not in tools:
        problems.append(
            f"{STRUCTURED_TOOL} missing from init tools (the --json-schema flag did not take effect): {tools!r}"
        )
    tools = [t for t in tools if t != STRUCTURED_TOOL]
    present = [t for t in disallowed if t in tools]
    if present:
        problems.append(f"{cond.key}: tools that were disallowed are in the init tool list: {present!r}")

    if cond.key not in TOOLS_EXPECTED:  # pragma: no cover - guarded by get()
        problems.append(f"unknown condition {cond.key!r}")
    else:
        exp = tools_expected(cond.key)
        if cond.key in ("A", "B"):
            if tools != exp["tools"]:
                problems.append(f"{cond.key}: tools must be {exp['tools']!r}, got {tools!r}")
            if servers != exp["mcp_servers"]:
                problems.append(f"{cond.key}: mcp_servers must be {exp['mcp_servers']!r}, got {servers!r}")
        else:
            prefix, (server_name,) = exp["mcp_prefix"], exp["mcp_servers"]
            if not tools:
                problems.append("C: tool list is empty")
            stray = [t for t in tools if not (isinstance(t, str) and t.startswith(prefix))]
            if stray:
                problems.append(f"C: tools outside {prefix}*: {stray!r}")
            # the names of the golden file minus the disallowed tools: a server with another tool set fails here
            want = [t for t in exp["mcp_tools"] if t not in disallowed]
            got = [t for t in tools if isinstance(t, str) and t.startswith(prefix)]
            missing = sorted(set(want) - set(got))
            unknown = sorted(set(got) - set(want) - set(disallowed))
            if missing:
                problems.append(f"C: golden tools missing from init: {missing!r}")
            if unknown:
                problems.append(f"C: init tools not in the golden list: {unknown!r}")
            if len(servers) != 1:
                problems.append(f"C: expected exactly one MCP server, got {len(servers)}")
            else:
                srv = servers[0] if isinstance(servers[0], dict) else {}
                if srv.get("name") != server_name:
                    problems.append(f"C: MCP server name must be {server_name!r}, got {srv.get('name')!r}")
                if srv.get("status") != "connected":
                    problems.append(f"C: MCP server status must be 'connected', got {srv.get('status')!r}")

    if init_event.get("model") != model:
        problems.append(f"model must be {model!r}, init reports {init_event.get('model')!r}")
    return problems
