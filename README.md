# dk-mcp

[![Tests](https://github.com/long123king/dk-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/long123king/dk-mcp/actions/workflows/tests.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server that
wraps the [`long123king/dk`](https://github.com/long123king/dk) WinDbg
extension's embedded HTTP backend as a typed tool surface for AI agents.

For a browser-based view of the same backend data, see
[TimeLens](https://github.com/long123king/TimeLens), the PixiJS frontend for
dk's TTD, memory, and PE data.

The wrapper exposes 106 tools, 6 resources, and 4 prompts over stdio / SSE /
streamable-HTTP, and classifies every tool into one of three tiers so clients
can prefer structured routes over raw command passthrough.

## Features

- **Structured first.** Dedicated backend routes for registers, callstack,
  page, page/svg, page/render (full, code-only, data-only), model, threads,
  modules, trace-info, lifetime events, memory layout, strings, PE,
  function-calls, ttd mem-access, and capabilities are exposed as
  first-class tools.
- **TTD-aware reads.** TTD position-aware tools (`dk_ttd_*_at`) read at a
  transient trace position that is restored on return; `dk_ttd_seek`
  persists the move.
- **Tier classification.** Every tool is tagged `structured`,
  `ttd_side_effect`, or `advanced` (command-backed fallback) — surfaced
  via description prefix, MCP `annotations`, and runtime resources.
- **Robust transport.** POST + JSON is preferred for `/api/command/execute`,
  with transparent 405-fallback to GET for older backends.
- **Arch-aware addresses.** 32-bit target detection rejects out-of-range
  addresses before they reach the backend.

## Architecture

```
MCP Client (Claude / Cursor / Codex)
  ↕ stdio / SSE / streamable-HTTP
dk/mcp/server.py        ← FastMCP entrypoint (106 tools, 6 resources, 4 prompts)
                          Tools are data-driven from TOOL_REGISTRY
  ↕
dk/mcp/dk_http_client.py ← httpx wrapper with POST→GET fallback
  ↕ HTTP
dk.dll embedded HTTP server in WinDbg
  ↕
DbgEng / dk internals
```

## Install

```bash
# From source
git clone https://github.com/long123king/dk-mcp.git
cd dk-mcp
python3.12 -m venv .venv
.venv/bin/pip install -r dk/tests/requirements-dev.txt
```

Runtime-only install (no test deps):

```bash
.venv/bin/pip install -e .
```

The `dk-mcp` console script is provided by `pyproject.toml`.

## Run

```bash
# Point at a running dk backend
export DK_BASE_URL="http://127.0.0.1:8080"

# stdio (use with `mcp dev`, Claude Desktop, Cursor, etc.)
.venv/bin/dk-mcp

# Or with SSE / streamable-HTTP
.venv/bin/dk-mcp --transport sse
.venv/bin/dk-mcp --transport streamable-http
```

The first call to `dk_capabilities` probes the backend and caches the
session mode flags (TTD, usermode, kernelmode) and target pointer size.

## Tool tiers

Every registered tool is classified into one of three tiers. Tiers are
surfaced in three complementary ways: a description prefix, MCP
`annotations`, and runtime resources.

| Tier              | Prefix              | Meaning                                                                 |
|-------------------|---------------------|-------------------------------------------------------------------------|
| `structured`      | `[structured]`      | First-class tools backed by a dedicated structured backend route. Preferred. |
| `ttd_mutating`    | `[ttd-side-effect]` | TTD position-aware tools. `dk_ttd_seek` persistently moves the cursor; the `dk_ttd_*_at` family reads at a transient position and restores it. |
| `advanced`        | `[advanced]`        | Command-backed `!dk` wrappers and the `dk_execute_command` escape hatch. Fallback. |

### Discovering tiers at runtime

```
resource dk://tools/by-tier
{
  "structured":   ["dk_server_status", "dk_capabilities", "dk_get_registers", ...],
  "ttd_mutating": ["dk_ttd_seek", "dk_ttd_registers_at", ...],
  "advanced":     ["dk_execute_command", "dk_help", "dk_dbgdata", ...]
}
```

### Recommended workflow

1. Start with `[structured]` tools.
2. Use `[ttd-side-effect]` reads when the question is about a TTD position.
3. Reach for `[advanced]` tools only when no structured or ttd_mutating
   tool exists.
4. Reserve `dk_execute_command` as a last-resort escape hatch.

## Configuration

| Env var            | Default                    | Description                                   |
|--------------------|----------------------------|-----------------------------------------------|
| `DK_BASE_URL`      | `http://127.0.0.1:8080`    | dk HTTP backend URL                           |
| `DK_TIMEOUT_SECS`  | `10.0`                     | HTTP request timeout (seconds)                |
| `DK_PREFER_POST`   | `1`                        | Use POST + JSON for command execution (0=GET) |
| `DK_MCP_HOST`      | `127.0.0.1`                | MCP server bind host (SSE / streamable-HTTP)  |
| `DK_MCP_PORT`      | `8000`                     | MCP server bind port (SSE / streamable-HTTP)  |
| `DK_MCP_TRANSPORT` | `stdio`                    | Default transport (stdio / sse / streamable-http) |

## Tests

503 unit tests, 49 skipped (tools with required args), 0 failed.

```bash
.venv/bin/pytest                        # full suite
.venv/bin/pytest --cov=dk.mcp           # with coverage
.venv/bin/pytest dk/tests/test_tiers.py # tier system only
```

See [`dk/tests/README.md`](dk/tests/README.md) for the full breakdown.

## Repository layout

```
dk-mcp/
├── dk/
│   ├── mcp/                 # the wrapper package
│   │   ├── server.py        # FastMCP entrypoint, TOOL_REGISTRY, tools
│   │   ├── dk_http_client.py
│   │   ├── routes.py        # ROUTE_MAP, ROUTE_MODE, mode-tag helpers
│   │   ├── tiers.py         # tier classification (structured/ttd/advanced)
│   │   ├── models.py        # per-tool Args dataclasses
│   │   ├── envelope.py      # success / error / capabilities envelopes
│   │   ├── schemas.py       # re-exports
│   │   └── pyproject.toml
│   ├── docs/                # design notes
│   │   ├── mcp.md
│   │   ├── 32bit-support.md
│   │   └── command-prioritization.md
│   ├── macos/               # macOS local-server shim
│   ├── patches/             # out-of-tree patches against the C++ dk repo
│   └── tests/               # pytest suite
├── .github/
│   └── workflows/tests.yml  # CI: 3.10 / 3.11 / 3.12
├── pyproject.toml           # top-level packaging (placeholder, see below)
├── pytest.ini
├── .gitignore
├── LICENSE
└── README.md
```

The wrapper is structured so it can be vendored into the upstream
`long123king/dk` repository under `dk/mcp/` and shipped from there. Until
that move happens, this repo is the source of truth.

## License

MIT — see [`LICENSE`](LICENSE).
