# dk MCP wrapper

Python MCP (Model Context Protocol) server that wraps the `long123king/dk` WinDbg extension HTTP backend as typed MCP tools.

## Architecture

```
MCP Client (Claude / Cursor / Codex)
  ↕ stdio / SSE / streamable-http
dk/mcp/server.py         ← FastMCP entrypoint (106 tools, 6 resources, 4 prompts)
                            Tools are data-driven from TOOL_REGISTRY;
                            wrappers are auto-generated from the registry.
  ↕
dk/mcp/dk_http_client.py ← httpx wrapper with POST→GET fallback
  ↕ HTTP
dk.dll embedded HTTP server in WinDbg
  ↕
DbgEng / dk internals
```

### Tool registry

The 106 `dk_*` tools are generated from a single `TOOL_REGISTRY` list in
`server.py`. Each entry is `(name, client_method, description, params)` where
`params` is a list of `(name, type, default)`. Use `_REQUIRED` (not `None`)
to mark a parameter as required. Adding a new tool is a single line:

```python
TOOL_REGISTRY.append(
    (
        "dk_my_new_tool",
        "my_method",
        "What this tool does.",
        [_p("address", str, _REQUIRED), _p("limit", int, 100)],
    ),
)
```

## Quick start

```bash
# 1. Install
python3.10 -m venv .venv
.venv/bin/pip install httpx>=0.27

# 2. Point at a running dk backend
export DK_BASE_URL="http://127.0.0.1:8080"

# 3. Run (stdio mode — use with `mcp dev` or Claude Desktop config)
.venv/bin/python server.py

# Or with SSE transport
.venv/bin/python server.py --transport sse
```

## Environment variables

| Variable          | Default                    | Description                               |
|-------------------|----------------------------|-------------------------------------------|
| `DK_BASE_URL`     | `http://127.0.0.1:8080`   | dk HTTP backend URL                       |
| `DK_TIMEOUT_SECS` | `10.0`                     | HTTP request timeout                      |
| `DK_PREFER_POST`  | `1`                        | Use POST + JSON for command execution (0=GET) |
| `DK_MCP_HOST`     | `127.0.0.1`                | MCP server bind host (SSE/HTTP)           |
| `DK_MCP_PORT`     | `8000`                     | MCP server bind port                      |
| `DK_MCP_TRANSPORT`| `stdio`                    | Default transport (stdio/sse/streamable-http) |

## Tool modes

Each tool carries a **mode tag** that controls when it's available:

| Tag          | Meaning                              |
|--------------|--------------------------------------|
| `ok`         | Always available                     |
| `ttd`        | Requires a TTD trace session         |
| `usermode`   | Usermode-only session                |
| `kernelmode` | Kernel-mode-only session             |

Call `dk_capabilities` at runtime to see which tools are valid right now.

## Tool tiers

Every registered tool is classified into one of three tiers. Tiers are
the recommended way for clients to decide which tool to call first.
They are surfaced in three complementary ways:

- a description prefix on each tool: `[structured]`, `[ttd-side-effect]`, or `[advanced]`
- MCP `annotations` on each tool (`tier`, `requiresTtd`, `mutatesDebugger`, `isEscapeHatch`)
- runtime resources: `dk://tools/by-tier`, `dk://tools/structured`, `dk://tools/advanced`

| Tier              | Prefix              | Meaning                                                                 |
|-------------------|---------------------|-------------------------------------------------------------------------|
| `structured`      | `[structured]`      | First-class tools backed by a dedicated structured dk backend route. Preferred. |
| `ttd_mutating`    | `[ttd-side-effect]` | TTD position-aware tools. `dk_ttd_seek` persistently moves the cursor; `dk_ttd_*_at` reads at a transient position and restores it. |
| `advanced`        | `[advanced]`        | Command-backed `!dk` wrappers and the `dk_execute_command` escape hatch. Fallback. |

### Discovering tiers at runtime

```text
resource dk://tools/by-tier
{
  "structured":   ["dk_server_status", "dk_capabilities", "dk_get_registers", ...],
  "ttd_mutating": ["dk_ttd_seek", "dk_ttd_registers_at", ...],
  "advanced":     ["dk_execute_command", "dk_help", "dk_dbgdata", ...]
}
```

### Recommended workflow

1. Start with `[structured]` tools (e.g. `dk_server_status`, `dk_capabilities`,
   `dk_get_registers`, `dk_get_callstack`).
2. If the question is about a TTD position, use `[ttd-side-effect]`
   reads (`dk_ttd_*_at`) — they restore the cursor on return.
3. Reach for `[advanced]` tools only when no structured or
   `ttd_mutating` tool exists.
4. Reserve `dk_execute_command` as a last-resort escape hatch.

### Target architecture awareness

The wrapper detects the target's pointer size at startup by probing
`/api/capabilities`. On a 32-bit target (pointer size = 4), all tools that
take address parameters (like `dk_page`, `dk_pe`, `dk_vad`,
`dk_page_table`) validate that addresses fit within 32 bits. An address
like `0xffffffff80000000` on a 32-bit target is rejected with
`DK_BAD_ARGUMENT` before ever reaching the dk backend.

The `dk_capabilities` response surfaces architecture info:

```json
{
  "arch": {
    "pointerSize": 8,
    "addressBits": 64
  },
  "supports": { ... }
}
```

- `pointerSize` is 4 (32-bit) or 8 (64-bit); `None` when unknown.
- When unknown, validation is a no-op — existing x64 builds keep working
  unchanged.
- Detection order: `data.pointerSize` → `data.arch.pointerSize` →
  `session.pointerSize` → `session.is64Bit` → `session.dumpArch`.

### Wrapping new tools with arch-aware addresses

Use `_a()` (instead of `_p()`) when defining a TOOL_REGISTRY parameter that
carries a target address:

```python
(_a("address", str, _REQUIRED),)  # marks param for arch validation
```

The auto-generated wrapper injects `validate_arch_address("address", address)`
before calling the client method. This is a no-op on x64 or unknown arch.

## Tools

~106 tools total. Key categories:

| Group        | Count | Examples                                      |
|--------------|-------|-----------------------------------------------|
| v1 core      | 8     | `dk_server_status`, `dk_get_registers`, `dk_execute_command` |
| Second wave  | 11    | `dk_strings`, `dk_pe`, `dk_page`, `dk_page_render`, `dk_model`, `dk_function_calls` |
| TTD position | 5     | `dk_ttd_registers_at`, `dk_ttd_seek`          |
| Phase A      | 10    | `dk_help`, `dk_list_processes`, `dk_vad`      |
| Phase B      | ~72   | `dk_dbgdata`, `dk_sid`, `dk_token`, `dk_mobj` |

## Running tests

```bash
.venv/bin/pip install -r dk/tests/requirements-dev.txt
.venv/bin/pytest
```
