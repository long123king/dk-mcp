# dk MCP integration notes

This document turns the MCP design into a starter implementation layout.

## Architecture

```text
MCP Client
  ↕ stdio / HTTP
Python MCP wrapper
  ↕ HTTP
dk embedded server in WinDbg
  ↕
DbgEng / dk internals
```

## Why wrapper-first

`dk` already appears to have the hard part:

- live debugger integration
- command dispatch
- embedded HTTP server
- structured JSON routes

The starter here only adds protocol adaptation for MCP.

## Starter file layout

```text
dk/
├── docs/
│   └── mcp.md
└── mcp/
    ├── README.md
    ├── dk_http_client.py
    ├── pyproject.toml
    ├── schemas.py
    └── server.py
```

## Route mapping in the starter

| MCP tool | dk route |
|---|---|
| `dk_server_status` | `/api/server/status` |
| `dk_environment` | `/api/environment` |
| `dk_get_registers` | `/api/registers` |
| `dk_get_callstack` | `/api/callstack` |
| `dk_list_threads` | `/api/ttd/threads` |
| `dk_list_modules` | `/api/ttd/modules` |
| `dk_trace_info` | `/api/ttd/trace-info` |
| `dk_execute_command` | `/api/command/execute` |

## Resource mapping in the starter

| MCP resource | Purpose |
|---|---|
| `dk://capabilities` | Declared route map and best-effort backend probe |
| `dk://session/status` | Current backend status payload |
| `dk://session/environment` | Current debug environment payload |

## Prompt mapping in the starter

| MCP prompt | Purpose |
|---|---|
| `triage-current-state` | Walk through health, env, registers, stack, modules |
| `analyze-crash-context` | Walk through minimal crash-context investigation |

## Error model

The starter normalizes backend failures into dictionaries like:

```json
{
  "ok": false,
  "source": "dk",
  "error_code": "DK_BACKEND_UNAVAILABLE",
  "message": "Could not connect to dk backend at http://127.0.0.1:8080",
  "endpoint": "/api/server/status"
}
```

Successful calls normalize to:

```json
{
  "ok": true,
  "source": "dk",
  "endpoint": "/api/server/status",
  "data": {"...": "..."}
}
```

## Design caveat discovered during implementation

A local source directory named `mcp/` conflicts with the installed `mcp` SDK package name.

So while the design sketch mentioned `python -m mcp.server`, the practical starter launch paths are:

```bash
python3 mcp/server.py --transport stdio
```

or:

```bash
python3 -m pip install -e mcp
dk-mcp
```

## Next code changes to make in the real dk repo

1. Validate the exact request shapes used by the C++ routes.
2. Confirm whether register and callstack endpoints actually accept the placeholder query parameters used by this starter.
3. Add second-wave tools:
   - `dk_memory_layout`
   - `dk_strings`
   - `dk_pe`
   - `dk_page`
   - `dk_page_svg`
   - `dk_function_calls`
4. Add a backend `/api/capabilities` route.
5. Change raw command execution to POST + JSON when the backend is ready.
