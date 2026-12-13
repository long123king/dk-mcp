# dk Subcommand → MCP Wrapper Prioritization

> Source: `dk-repo/CmdList.cpp` (96 subcommands under `!dk`).
> Snapshot: 2026-06-14.
> **Status: ~85/96 subcommands now have dedicated MCP tools. See `dk/mcp/server.py`.**

This document ranks every exported `!dk <sub>` by **how much an LLM agent would
benefit from a dedicated typed tool** versus just calling it through
`dk_execute_command`. The goal is to identify the highest-value wrappers.

## Scoring rubric

| Axis | Weight | Description |
|------|--------|-------------|
| **Frequency** | ×3 | How often would a typical debugging session call this? |
| **Structured value** | ×2 | Does a typed tool produce better JSON than raw text? |
| **Risk** | ×1 | Is the raw form dangerous (mutations, side effects)? |
| **Already typed** | ×-3 | Already exposed as a dedicated route (deduct) |

**Score range**: 0 (skip) → 18 (urgent).

## Coverage summary

After the 2026-06-14 rollout, the wrapper exposes:

| Status | Count | Subcommands |
|---|---|---|
| **Wrapped as dedicated MCP tool** | ~85 | All non-destructive subcommands |
| **Reachable via `dk_execute_command` only** | 8 | `memcpy`, `kill`, `add_privilege`, `exec`, `serve_start` (deprecated), `tpool` (reserved) |
| **Deferred / not exposed** | 0 | — |
| **Total** | 96 | |

### Wrapped (85)
- **Phase A (P0-P1, daily driver)**: 10 tools — `dk_help`, `dk_list_processes`, `dk_dump_process`, `dk_page_table`, `dk_read_memory_typed`, `dk_user_registers`, `dk_vad`, `dk_big_pool`, `dk_handle_table`, `dk_khandles`
- **Phase B (P1-P2, specialist)**: 70 tools — all remaining non-destructive subcommands
- **TTD-specific (P0)**: 5 tools — `dk_ttd_seek`, `dk_ttd_registers_at`, `dk_ttd_callstack_at`, `dk_ttd_page_at`, `dk_ttd_page_svg_at`

### Not wrapped (8 — intentionally)

| `!dk` sub | Why skip | Mitigation |
|---|---|---|
| `memcpy` | Writes to debuggee memory | Always reachable via `dk_execute_command`; user can confirm |
| `kill` | Terminates a process | Always reachable via `dk_execute_command` |
| `add_privilege` | Mutates current token | Always reachable via `dk_execute_command` |
| `exec` | Generic escape hatch | Covered by `dk_execute_command` |
| `serve_start` | Manages the HTTP server itself | Out of scope (server lifecycle) |
| `serve_stop` | (commented out in C++) | N/A |
| `serve_status` | (commented out in C++) | Use `dk_server_status` (HTTP route) |
| `tpool` | Reserved / not implemented | N/A |

## Tier 1 — Dedicated tool urgent (score 12-18)

These are daily-use commands whose raw output is **highly structured** and
where typed tools materially help the LLM. Wrap these first.

| # | `!dk` sub | Description | Existing route? | Score | Priority |
|---|-----------|-------------|-----------------|-------|----------|
| 1 | `help` | Help for any subcommand | – | 14 | P0 |
| 2 | `regs` | Registers (current thread) | `/api/registers` | 9 | – already |
| 3 | `threads` | List threads of current process | `/api/ttd/threads` | 9 | – already |
| 4 | `lm` / `lmu` / `lmk` | List modules (all / user / kernel) | `/api/ttd/modules` | 9 | – already |
| 5 | `process` | Dump detailed process info | – | 12 | P0 |
| 6 | `pses` | List all processes (system-wide) | – | 12 | P0 |
| 7 | `page` | Page-table translation for a VA | `/api/page` | 9 | – already |
| 8 | `as_mem` / `as_qword` | Memory display with type enrichment | – | 14 | P0 |
| 9 | `regs` (user mode) | User-mode registers | – | 10 | P1 |
| 10 | `vad` | VAD info for an address | – | 12 | P0 |
| 11 | `pool` | Kernel pool display | – | 10 | P1 |
| 12 | `bigpool` | Kernel big-pool allocations | – | 10 | P1 |
| 13 | `handle_table` | Dump a handle table | – | 10 | P1 |
| 14 | `khandles` | Kernel handles enumeration | – | 10 | P1 |
| 15 | `peguid` | Extract PE GUID for a module | – | 8 | P2 |
| 16 | `pe_hdr` | Dump PE header | `/api/pe` | 9 | – already |
| 17 | `unloaded_pe` | Find unloaded PE modules | – | 10 | P1 |
| 18 | `usearch_astr` | Search ASCII strings in user memory | `/api/strings` | 9 | – already |
| 19 | `usearch_ustr` | Search Unicode strings | `/api/strings` | 9 | – already |
| 20 | `ustacks` | Summarize user-mode stacks | – | 10 | P1 |
| 21 | `poolmetrics` | Pool usage metrics | – | 8 | P2 |
| 22 | `poolrange` | Pool allocation range | – | 8 | P2 |
| 23 | `args` | Argument analysis (current call) | `/api/environment` | 9 | – already |
| 24 | `cur_context` | Display current context | – | 10 | P1 |
| 25 | `sessions` | List sessions | – | 10 | P1 |
| 26 | `types` | Managed type info | – | 8 | P2 |
| 27 | `token` | Dump security token | – | 10 | P1 |
| 28 | `sid` | Dump SID | – | 8 | P2 |

## Tier 2 — Worth wrapping (score 8-11)

Useful for specific debugging flows; worth typed tools but not urgent.

| # | `!dk` sub | Description | Score | Priority |
|---|-----------|-------------|-------|----------|
| 29 | `kall` | All-process kernel stacks | 9 | P2 |
| 30 | `pkall` | All-thread all-process stacks | 9 | P2 |
| 31 | `poolhdr` | Decode pool header at an address | 9 | P2 |
| 32 | `pooltrack` | Pool tracking info | 8 | P2 |
| 33 | `free_pool` | Search for free pool chunks | 8 | P2 |
| 34 | `tpool` | Thread-pool entries (reserved) | 5 | P3 |
| 35 | `obj` | Object header + type info | 10 | P1 |
| 36 | `gobj` | Global root object directory | 8 | P2 |
| 37 | `obj_dir` | Object directory contents | 8 | P2 |
| 38 | `add_privilege` | Add privilege to current token (DESTRUCTIVE-ish) | 6 | P3 |
| 39 | `ls_model` | List model objects | 8 | P2 |
| 40 | `ls_sessions` | List model sessions | 8 | P2 |
| 41 | `ls_processes` | List model processes | 8 | P2 |
| 42 | `ls_threads` | List model threads | 8 | P2 |
| 43 | `ls_modules` | List model modules | 8 | P2 |
| 44 | `ls_handles` | List model handles | 8 | P2 |
| 45 | `ps_flags` | Analyze process flags | 8 | P2 |
| 46 | `mobj` | Dump model object by path | 10 | P1 |
| 47 | `mobj_at` | Dump model object at index | 9 | P2 |
| 48 | `call` | Call a model-object function | 9 | P2 |
| 49 | `ccall` | Custom call with context | 8 | P2 |
| 50 | `va_regions` | VA region analysis | 10 | P1 |
| 51 | `size` | Convert a size between formats | 6 | P3 |
| 52 | `pages` | Page table entries for a region | 10 | P1 |
| 53 | `hole` | Memory hole inspection | 7 | P3 |
| 54 | `link` | Follow list link | 7 | P3 |
| 55 | `flink` | Follow forward link | 7 | P3 |
| 56 | `dbgdata` | Dump debugger data block | 8 | P2 |
| 57 | `sessionpool` | Display session pool | 7 | P3 |
| 58 | `load_dml` | Load a DML file | 6 | P3 |
| 59 | `ex_mem` | Examine memory | 8 | P2 |
| 60 | `carve_strs` | Carve ANSI strings | 8 | P2 |
| 61 | `carve_ustrs` | Carve Unicode strings | 8 | P2 |
| 62 | `pages_2_svg` | Export page range to SVG | 8 | P2 |
| 63 | `page_2_svg` | Export single page to SVG | 8 | P2 |
| 64 | `uaddr_ref_disp` | User-addr reference display | 9 | P2 |
| 65 | `uaddr_ref_by` | Find who references a user addr | 9 | P2 |
| 66 | `uaddr_ref_tree` | User-addr reference tree | 8 | P2 |
| 67 | `uaddr_analyze` | Analyze user address | 10 | P1 |
| 68 | `uaddr_analyze2` | Deep user-addr analysis | 9 | P2 |
| 69 | `uaddr_analyze_svg` | User-addr analysis to SVG | 8 | P2 |
| 70 | `uregs` | User-mode registers | 9 | P2 |
| 71 | `heap_ssum` | Heap size summary | 8 | P2 |
| 72 | `heap_bysize` | List heap allocs by size | 8 | P2 |
| 73 | `heap_oversize` | List oversize heap allocs | 8 | P2 |
| 74 | `usearch_bytes` | Search bytes in user memory | 8 | P2 |
| 75 | `usearch_addr_mask` | Search bytes w/ mask | 7 | P3 |
| 76 | `usearch_addr` | Search for an address in user memory | 7 | P3 |
| 77 | `ps_ttd` | Process TTD info | 9 | – already |
| 78 | `session_ttd` | Session TTD info | 9 | – already |
| 79 | `ttd_calls` | List TTD calls | 9 | – already (function-calls) |
| 80 | `ttd_vis_info` | Generate TTD visualization info | 8 | P2 |
| 81 | `ttd_mem_access` | TTD memory access analysis | 9 | P2 |
| 82 | `ttd_mem_use` | TTD memory usage info | 8 | P2 |
| 83 | `dump_ttd_events` | Dump recorded TTD events | 8 | P2 |
| 84 | `dump_ttd_events_to_csv` | Dump TTD events to CSV | 7 | P3 |
| 85 | `ldttd` | Load / initialize TTD support | 6 | P3 |
| 86 | `ldttd_by_range` | Load TTD for a range | 6 | P3 |
| 87 | `serve_start` | Start the HTTP server | – | – | – already |

## Tier 3 — Skip (or leave as `dk_execute_command` fallback)

| # | `!dk` sub | Why skip |
|---|-----------|----------|
| 88 | `memcpy` | Side-effect (writes to debuggee memory). Better as raw cmd with confirmation. |
| 89 | `kill` | Destructive (terminates a process). Needs a confirm-before-execute layer. |
| 90 | `exec` | Generic escape hatch — already covered by `dk_execute_command`. |
| 91 | `pses` (alt) | Already added in Tier 1. |
| 92–96 | duplicates / commented-out (`serve_stop`, `serve_status`) | Phase-2 HTTP API covers these. |

---

## Recommended next-30-day rollout

### Phase A — "Daily driver" (1-2 weeks, ~10 tools)
Add dedicated tools for the 10 highest-scoring missing subcommands:

1. `dk_help(command="...")` → `!dk help <cmd>` (typed schema of available subcommands)
2. `dk_list_processes()` → `!dk pses` (typed process list)
3. `dk_dump_process(address="...")` → `!dk process [addr]`
4. `dk_page_table(address="...")` → `!dk page <addr>` (transient, like `dk_page`)
5. `dk_read_memory_typed(address, count, format="qword"|"byte")` → `!dk as_qword` / `as_mem`
6. `dk_read_user_registers()` → `!dk uregs` (user-mode)
7. `dk_dump_vad(address="...")` → `!dk vad <addr>`
8. `dk_big_pool()` → `!dk bigpool`
9. `dk_search_handle_table(table_addr="...")` → `!dk handle_table`
10. `dk_kernel_handles()` → `!dk khandles`

### Phase B — "Specialist" (3-4 weeks, ~10 more)
11–20. PE/heap/usermode utilities: `peguid`, `unloaded_pe`, `ustacks`,
     `poolmetrics`, `poolrange`, `cur_context`, `sessions`, `types`, `token`,
     `obj`, `mobj`, `uaddr_analyze`, `va_regions`, `pages`, `uaddr_ref_by`,
     `uaddr_ref_disp`.

### Phase C — "Power user" (later)
TTD-specific (`ttd_vis_info`, `ttd_mem_access`, `ttd_mem_use`),
model-object navigation (`ls_*`, `mobj`, `call`, `ccall`).

### Destructive ops — **never auto-wrap**
- `kill` (terminates a process)
- `memcpy` (writes to debuggee memory)
- `add_privilege` (mutates current token)

For these, require explicit `confirm=True` in the MCP tool and log the action.
Always also reachable via `dk_execute_command` for the user.

---

## Implementation strategy

For each new tool:

1. Add a `DKHttpClient.<method>` that posts `!dk <sub> <args>` via
   `/api/command/execute` (no C++ changes needed unless the existing route
   doesn't help).
2. For tools whose output is highly structured (e.g. `process`, `vad`,
   `handle_table`, `bigpool`), consider adding a dedicated C++ route that
   returns JSON. New patches in `dk/patches/`.
3. Register the new tool in `ROUTE_MODE` with the right tag
   (`ok` / `ttd` / `usermode` / `kernelmode`).
4. Add a `tools/call` schema and `@mcp.tool` registration.
5. Update README and this matrix.

The wrapper can ship **Phase A entirely in Python** (no C++ changes) because
all these subcommands are already exposed via `/api/command/execute`. C++
patches only become worthwhile when the JSON output of a particular subcommand
needs to be richer than `execute_cmd`'s `vector<string>`.
