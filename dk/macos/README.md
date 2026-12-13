# Mac-side TTD Trace Analysis

`dk.dll` is a Windows-only WinDbg extension. It cannot be loaded on macOS.
But you can still analyze TTD `.run` files from macOS via the cross-platform
replay engine exposed by the [commial/ttd-bindings](https://github.com/commial/ttd-bindings)
project (which wraps the same `TTDReplay.dll` / `TTDReplayCPU.dll` shipped
with WinDbg Preview).

## Files in a TTD trace

| File | Purpose |
|---|---|
| `*.run` | The trace database (iDNA binary format, GB-scale possible) |
| `*.idx` | Index built lazily on first replay — accelerates random access |
| `*.out` | Recorder log (small, troubleshooting only) |

## On-disk structure of `.run`

The format is reverse-engineered and exposed through the Replay API.
Logical structure:

```
TraceDatabase
├── Header / metadata (magic, version, arch, host)
├── Thread table       (tid, unique_id, lifetime positions)
├── Module table       (path, base, size, checksum, load/unload positions)
├── Events log         (ThreadCreated/Terminated, ModuleLoaded/Unloaded, Exception)
├── Memory access log  (R/W/X, address, size, value, instr_address, time)
├── Call log           (function, params, return_value, time_start/end)
└── Delta-encoded instruction stream (per-thread)
```

A position is `(Major:Minor)` — `B:0` is the synthetic start.

## What's in this directory

- `dk_macos_server.py` — a stub HTTP server that serves dk-style JSON
  from a TTD trace on macOS. Currently handles `/api/server/status`,
  `/api/capabilities`, `/api/ttd/trace-info` directly; the remaining
  live-debug routes return a clear `DK_OFFLINE_MODE` 503 explaining
  that the user needs to run the Windows backend for those.

  Extend it by adding handlers that call the equivalent pyTTD APIs:
  - `eng.get_thread_list()`       → `/api/ttd/threads`
  - `eng.get_module_list()`       → `/api/ttd/modules`
  - `eng.get_lifetime_events()`   → `/api/ttd/events/lifetime`
  - `cursor.get_calls_to(symbol)` → `/api/function-calls`

## Setup

```bash
pip install pyTTD
# (optional) cross-compile TTDReplay*.dll into a place pyTTD can find
```

## Hooking into the MCP wrapper

Point the wrapper's `DK_BASE_URL` at the Mac daemon instead of the
Windows dk server:

```bash
export DK_BASE_URL="http://127.0.0.1:8080"
.venv/bin/python -m mcp.server
```

The wrapper's `dk_capabilities` will report `isTTD=true`, `isLive=false`,
and `pointerSize=8`, matching the dk backend's `/api/capabilities` schema
(`routes` is an array of route strings, and there is no `capabilities`
block). The mode-tag filter (`compute_advertised_tools`) will continue to
work. Any tool that requires a live WinDbg engine will return a structured
error envelope, which the LLM agent can read and act on (e.g., "tell the
user to start WinDbg and load dk.dll for this query").
