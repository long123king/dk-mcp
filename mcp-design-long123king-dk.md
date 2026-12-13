# Design for adding MCP to `long123king/dk`

> **Status:** This document is the original design sketch. The
> implemented wrapper is in `dk/mcp/` and documented in
> [`README.md`](README.md) and
> [`dk/mcp/README.md`](dk/mcp/README.md). Kept here for historical
> reference and for the design rationale that did not make it into
> the final docs.

Source: recovered from prior session notes and written to disk because the target repo is not present locally.

# Recommended architecture

```text
MCP Client
  ↕ stdio / HTTP
Python MCP wrapper
  ↕ HTTP
dk embedded server in WinDbg
  ↕
DbgEng / dk internals
```

## Why this design
Your repo already has:

- WinDbg extension core
- command system in `CmdList.cpp`
- embedded HTTP server in `dk_server.cpp`
- JSON routes for debugger data

So the clean move is:

- **leave C++ debugger logic in `dk`**
- **add MCP as a separate adapter layer**

---

# Repo layout to add

Recommended new files:

```text
dk/
├── mcp/
│   ├── server.py
│   ├── dk_http_client.py
│   ├── schemas.py
│   ├── pyproject.toml
│   └── README.md
└── docs/
    └── mcp.md
```

## What each file does

### `mcp/server.py`
- MCP server entrypoint
- registers tools
- validates parameters
- calls `dk_http_client.py`

### `mcp/dk_http_client.py`
- wraps your existing `dk` HTTP endpoints
- handles timeouts, URL building, error mapping

### `mcp/schemas.py`
- shared argument/result models
- optional if you use dataclasses/Pydantic

### `mcp/pyproject.toml`
- Python dependencies
- runnable as `python -m mcp.server` or package script

### `mcp/README.md`
- install / run / client config examples

### `docs/mcp.md`
- explain architecture and route mapping for maintainers

---

# MCP tool set: v1

Start with a **small, high-value** set.

## Core tools

### 1. `dk_server_status`
Purpose:
- verify `dk` HTTP backend is reachable

Backed by:
- `GET /api/server/status`

Suggested output:
```json
{
  "ok": true,
  "running": true,
  "host": "127.0.0.1",
  "port": 8080,
  "uptime_ms": 12345
}
```

---

### 2. `dk_environment`
Purpose:
- basic current debug context

Backed by:
- `GET /api/environment`

Use for:
- “what session am I in?”
- “kernel or user mode?”
- “what target is loaded?”

---

### 3. `dk_get_registers`
Purpose:
- read registers

Backed by:
- `GET /api/registers`

Arguments:
```json
{
  "registers": ["rip", "rsp", "rbp"],
  "thread_id": null
}
```

If your current route doesn’t support filtering, wrapper can still return full set.

---

### 4. `dk_get_callstack`
Purpose:
- fetch stack trace

Backed by:
- `GET /api/callstack`

Arguments:
```json
{
  "thread_id": null,
  "max_frames": 40,
  "include_symbols": true
}
```

---

### 5. `dk_list_threads`
Purpose:
- enumerate threads

Backed by:
- `GET /api/ttd/threads`

If this route is TTD-only, document that clearly and return a structured capability error when unavailable.

---

### 6. `dk_list_modules`
Purpose:
- enumerate modules

Backed by:
- `GET /api/ttd/modules`

Again, if TTD-specific, label it.

---

### 7. `dk_trace_info`
Purpose:
- TTD session metadata / trace info

Backed by:
- `GET /api/ttd/trace-info`

---

### 8. `dk_execute_command`
Purpose:
- fallback raw command execution

Backed by:
- `GET /api/command/execute`

Arguments:
```json
{
  "command": "!process 0 0"
}
```

This is your escape hatch tool. Keep it, but do **not** make it the primary path.

---

# Second-wave tools

After v1 works, add these.

### 9. `dk_memory_layout`
Backed by:
- `GET /api/memory/layout`

### 10. `dk_strings`
Backed by:
- `GET /api/strings`

### 11. `dk_pe`
Backed by:
- `GET /api/pe`

### 12. `dk_page`
Backed by:
- `GET /api/page`

### 13. `dk_page_svg`
Backed by:
- `GET /api/page/svg`

Possible return:
```json
{
  "ok": true,
  "content_type": "image/svg+xml",
  "svg": "<svg ...>...</svg>"
}
```

or better later:
```json
{
  "ok": true,
  "saved_to": "C:\\temp\\page.svg"
}
```

### 14. `dk_function_calls`
Backed by:
- `GET /api/function-calls`

### 15. `dk_lifetime_events`
Backed by:
- `GET /api/ttd/events/lifetime`

---

# Tool naming convention

Use a stable prefix:

- `dk_server_status`
- `dk_environment`
- `dk_get_registers`
- `dk_get_callstack`
- `dk_list_threads`
- `dk_list_modules`
- `dk_trace_info`
- `dk_execute_command`

Reason:
- avoids collisions
- obvious source
- easier for agent clients

---

# Suggested MCP resource set

Besides tools, MCP resources would help a lot.

## Recommended resources

### `dk://capabilities`
Static-ish resource describing:
- available endpoints
- current mode support
- route notes

### `dk://session/environment`
Fetches:
- environment snapshot

### `dk://session/status`
Fetches:
- server status

### `dk://docs/commands`
A compact catalog of major `!dk` commands from `CmdList.cpp`

This is especially valuable because your repo already has a big command surface.

---

# Suggested prompt(s)

Prompts are optional, but you may want one or two.

## Example prompts

### `triage-current-state`
Guides an agent to:
1. check environment
2. check registers
3. get callstack
4. inspect modules
5. summarize likely next steps

### `analyze-crash-context`
Guides an agent to:
1. get environment
2. get callstack
3. inspect exception/module context
4. suggest likely fault cause

These are nice-to-have, not required for v1.

---

# Route-to-tool mapping

> ✅ **Validated against `dk_server.cpp` handlers** (2026-06-14)

| MCP Tool | Backend Route | Notes |
|---|---|---|
| `dk_server_status` | `/api/server/status` | |
| `dk_environment` | `/api/environment` | |
| `dk_get_registers` | `/api/registers` | `thread_id`/`threadId`; no per-register filter |
| `dk_get_callstack` | `/api/callstack` | `thread_id`/`threadId`; no frame limit or symbol toggle |
| `dk_list_threads` | `/api/ttd/threads` | |
| `dk_list_modules` | `/api/ttd/modules` | |
| `dk_trace_info` | `/api/ttd/trace-info` | |
| `dk_lifetime_events` | `/api/ttd/events/lifetime` | |
| `dk_execute_command` | `/api/command/execute` | `command` or `cmd` |
| `dk_memory_layout` | `/api/memory/layout` | |
| `dk_strings` | `/api/strings` | `q` required; `limit`, `start`/`rangeStart`, `end`/`rangeEnd`; usermode only |
| `dk_pe` | `/api/pe` | `imageBase` or `address` |
| `dk_page` | `/api/page` | `thread_id`, `address`/`addr`/`va`/`page_base`/`page` |
| `dk_page_svg` | `/api/page/svg` | same params; returns raw SVG |
| `dk_function_calls` | `/api/function-calls` | `target`/`query`/`name` required; `limit`; TTD only |
| `dk_capabilities` | `/api/capabilities` | (C++ patch `0001-add-capabilities-route.patch`); runtime mode flags + per-route enablement |

---

# Important design rule: separate stable tools from raw passthrough

You should divide your MCP surface into 2 classes:

## A. Stable, structured tools
Examples:
- `dk_get_registers`
- `dk_get_callstack`
- `dk_memory_layout`

These are best for LLM use.

## B. Escape hatch
- `dk_execute_command`

Useful, but higher risk and less structured.

This split is important. Otherwise the model will overuse raw command execution.

---

# Error model

Use a consistent MCP-side error shape.

## Suggested normalized result

```json
{
  "ok": true,
  "data": { ... },
  "source": "dk",
  "endpoint": "/api/callstack"
}
```

## Suggested normalized error

```json
{
  "ok": false,
  "error_code": "DK_BACKEND_UNAVAILABLE",
  "message": "Could not connect to dk server at http://127.0.0.1:8080",
  "details": {
    "endpoint": "/api/server/status"
  }
}
```

## Suggested error codes
- `DK_BACKEND_UNAVAILABLE`
- `DK_TIMEOUT`
- `DK_BAD_ARGUMENT`
- `DK_ROUTE_ERROR`
- `DK_UNSUPPORTED_MODE`
- `DK_COMMAND_FAILED`

---

# Capability model

Your routes look partly general and partly TTD-specific.

So the MCP wrapper should expose capability hints like:

```json
{
  "supports_ttd": true,
  "supports_live_session": true,
  "supports_svg": true
}
```

If `dk_list_threads` is TTD-only in some contexts, return:

```json
{
  "ok": false,
  "error_code": "DK_UNSUPPORTED_MODE",
  "message": "Thread enumeration route is only available in the current TTD-backed session."
}
```

That is much better than returning opaque HTTP failures.

---

# Suggested startup flow

## Current operator flow
In WinDbg:

```text
!dk serve_start 127.0.0.1 8080
```

Then MCP wrapper connects to:

```text
http://127.0.0.1:8080
```

## Optional improvement later
Add a root capability route if not already robust enough:

```text
GET /
```

You already return a route list there, which is good. Keep that.

---

# Suggested future C++ improvements

These are not required for v1, but they’ll make MCP integration cleaner.

## 1. Add POST support for command execution
Current:
- `GET /api/command/execute?...`

Better:
- `POST /api/command/execute`

Body:
```json
{
  "command": "!dk regs"
}
```

Why:
- less escaping pain
- safer for complex commands
- better auditability

---

## 2. Add machine-readable schemas/versioning
You already have `schemaVersion: 1.0` in some responses. Keep pushing that.

Good pattern:
```json
{
  "schemaVersion": "1.0",
  "kind": "registers",
  "data": ...
}
```

---

## 3. Add `/api/capabilities`
Explicit route:
```json
{
  "schemaVersion": "1.0",
  "routes": [...],
  "supports": {
    "ttd": true,
    "svg": true,
    "raw_command": true
  }
}
```

That would help the MCP wrapper self-adapt.

---

## 4. Make route outputs more regular
If different routes return wildly different top-level shapes, the wrapper will need more glue.

Prefer:
- same top-level keys
- stable error field
- stable metadata field

---

# Minimal v1 implementation target

If you want the smallest credible MCP release for `dk`, ship this:

## Must-have
- `dk_server_status`
- `dk_environment`
- `dk_get_registers`
- `dk_get_callstack`
- `dk_list_modules`
- `dk_execute_command`

## Nice-to-have
- `dk_list_threads`
- `dk_trace_info`
- `dk_memory_layout`

That’s enough for real use.

---

# What success looks like

A user in Claude/Cursor/Codex can say:

- “Show me the current registers”
- “Get the current call stack”
- “List loaded modules”
- “Run `!dk regs` and summarize anomalies”
- “Show memory layout around this address”

And the model can do that through typed MCP tools instead of improvising.

---

# My recommendation for versioning

## v0.1
Python MCP wrapper only

## v0.2
Better error normalization + docs + client examples

## v0.3
Add POST execute, capability route, richer schemas

## v1.0
Stable MCP surface + docs + example clients

---

# Best next step

Since you chose design mode, the best next move is:

## implement these first 6 tools
1. `dk_server_status`
2. `dk_environment`
3. `dk_get_registers`
4. `dk_get_callstack`
5. `dk_list_modules`
6. `dk_execute_command`

If you want, next I can do **build mode** and draft the actual files for:

- `mcp/server.py`
- `mcp/dk_http_client.py`
- `mcp/README.md`

specifically for `long123king/dk`.
