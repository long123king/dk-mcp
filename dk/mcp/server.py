"""
dk MCP server.

Exposes the dk WinDbg extension HTTP backend as 106 typed MCP tools, 6 resources,
and 4 prompts.  Tool registrations are data-driven: see `TOOL_REGISTRY` below.

The `TOOL_REGISTRY` is the single source of truth for the dk_* tool surface.
Each entry is `(name, client_method_name, description, params)` where:
  - name: the public tool name (must be a key in routes.ROUTE_MAP)
  - client_method_name: a method on DKHttpClient to call
  - description: tool description surfaced to the MCP client
  - params: list of (name, type, default) tuples for the tool signature

Adding a new tool is a single line.  Renaming a tool is one line.  The auto-
generated wrapper is type-annotated so `mcp.tool()` can build JSON schemas from
it via `typing.get_type_hints`.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable
from functools import lru_cache
from typing import Any

from dk.mcp.dk_http_client import DKBackendError, DKClientConfig, DKHttpClient
from dk.mcp.routes import DEFAULT_BASE_URL, DEFAULT_TIMEOUT_SECS, ROUTE_MAP
from dk.mcp.tiers import (
    ADVANCED_TOOLS,
    STRUCTURED_TOOLS,
    TTD_MUTATING_TOOLS,
    annotations_for,
    description_for,
    tools_by_tier,
)
from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Environment variable helpers
# ---------------------------------------------------------------------------


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        raise ValueError(
            f"Environment variable {name}={raw!r} is not a valid float; using default {default}"
        ) from None


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ValueError(
            f"Environment variable {name}={raw!r} is not a valid integer; using default {default}"
        ) from None


# ---------------------------------------------------------------------------
# MCP server + client
# ---------------------------------------------------------------------------


mcp = FastMCP(
    name="dk",
    instructions=(
        "Wrap the dk WinDbg extension HTTP backend as structured MCP tools. "
        "Prefer typed tools over raw command execution; use dk_execute_command "
        "only as an escape hatch.\n\n"
        "Tools are tagged by tier in their description and in MCP annotations: "
        "[structured] for dedicated backend routes (preferred), "
        "[ttd-side-effect] for TTD position-aware reads and the cursor seek, "
        "[advanced] for command-backed `!dk` wrappers (fallback)."
    ),
    host=os.getenv("DK_MCP_HOST", "127.0.0.1"),
    port=_env_int("DK_MCP_PORT", 8000),
    dependencies=["httpx>=0.27"],
)


@lru_cache(maxsize=1)
def get_client() -> DKHttpClient:
    return DKHttpClient(
        DKClientConfig(
            base_url=os.getenv("DK_BASE_URL", DEFAULT_BASE_URL),
            timeout_secs=_env_float("DK_TIMEOUT_SECS", DEFAULT_TIMEOUT_SECS),
            prefer_post_json=_env_int("DK_PREFER_POST", 1) != 0,
        )
    )


@lru_cache(maxsize=1)
def get_pointer_size() -> int | None:
    """Discover the target's pointer size by probing /api/capabilities.

    Returns 4, 8, or None (unknown / unreachable backend). Cached so the
    first call does the probe and subsequent tool calls are zero-overhead.
    """
    from dk.mcp.dk_http_client import _extract_pointer_size

    try:
        payload = get_client().get_capabilities()
    except DKBackendError:
        return None
    if not isinstance(payload, dict) or not payload.get("ok"):
        return None
    data = payload.get("data") or {}
    # The capabilities route normalises the backend response into a
    # sub-envelope with "data.session".  Unwrap it for the extractor.
    session = data.get("session") or {}
    return _extract_pointer_size(data, session)


def validate_arch_address(name: str, value: str | None) -> None:
    """Arch-aware address validator for tools that take hex addresses.

    Calls `get_pointer_size()` (cached) and uses it to decide whether to
    reject values that don't fit.  If the target pointer size is unknown
    (None) or 8, this is a no-op so existing x64 builds work unchanged.
    """
    from dk.mcp.dk_http_client import validate_address_param

    validate_address_param(name, value, pointer_size=get_pointer_size())


def safe_call(
    callable_obj: Callable[..., dict[str, Any]], *args: Any, **kwargs: Any
) -> dict[str, Any]:
    try:
        return callable_obj(*args, **kwargs)
    except DKBackendError as exc:
        return exc.to_dict()


# ---------------------------------------------------------------------------
# Tool registry — data-driven tool registration
# ---------------------------------------------------------------------------
# Each entry: (tool_name, client_method, description, params)
#   tool_name      — public MCP tool name (must be in ROUTE_MAP)
#   client_method  — method on DKHttpClient to call
#   description    — surfaced to the MCP client
#   params         — list of (name, type_annotation, default) for the tool
#                    signature.  default=None means required-when-passed.
#
# `safe_call` wraps every call so any DKBackendError becomes a structured
# error envelope rather than an exception.
# ---------------------------------------------------------------------------


# Sentinel: a parameter is REQUIRED (no default) when its default is _REQUIRED.
# `None` is a valid optional default — most optional params default to None.
_REQUIRED = object()


def _p(name: str, t: type, default: Any = ...) -> tuple[str, type, Any, bool]:
    """Shorthand for a parameter spec (a non-address string).

    `default=...` (Ellipsis) means the parameter is REQUIRED (no default).
    `default=None` means optional with default `None` (most common).
    `default=<value>` means optional with that default.
    """
    return (name, t, default, False)


def _a(name: str, t: type, default: Any = ...) -> tuple[str, type, Any, bool]:
    """Shorthand for a parameter that holds a target address.

    Same shape as `_p`, but flags the param so the auto-generated
    wrapper validates the value against the target's pointer size at
    call time (e.g. on 32-bit targets, `0xffffffff80000000` is rejected
    with DK_BAD_ARGUMENT before reaching the dk backend).
    """
    return (name, t, default, True)


TOOL_REGISTRY: list[tuple[str, str, str, list[tuple[str, type, Any]]]] = [
    # ── v1 core ──
    (
        "dk_server_status",
        "server_status",
        "Check whether the dk HTTP backend is reachable and return its status payload.",
        [],
    ),
    (
        "dk_capabilities",
        "get_capabilities",
        "Probe the dk backend for runtime capabilities (TTD/usermode/kernelmode flags, "
        "per-route enablement, and the list of tools that are valid to call in the current session). "
        "If the dk build does not implement /api/capabilities, the tool degrades gracefully.",
        [],
    ),
    (
        "dk_environment",
        "environment",
        "Return the current debug environment from /api/environment.",
        [],
    ),
    (
        "dk_get_registers",
        "get_registers",
        "Return register values for the current (or specified) thread. "
        "Note: per-register filtering is not supported by the dk backend; all registers are always returned.",
        [_p("thread_id", str, None)],
    ),
    (
        "dk_get_callstack",
        "get_callstack",
        "Return the full call stack of the current (or specified) thread.",
        [_p("thread_id", str, None)],
    ),
    ("dk_list_threads", "list_threads", "List threads via the dk TTD threads endpoint.", []),
    ("dk_list_modules", "list_modules", "List modules via the dk TTD modules endpoint.", []),
    ("dk_trace_info", "trace_info", "Return TTD trace metadata via /api/ttd/trace-info.", []),
    (
        "dk_execute_command",
        "execute_command",
        "Execute a raw dk/WinDbg command through /api/command/execute. Use only when no structured tool fits.",
        [_p("command", str, _REQUIRED)],
    ),
    # ── second wave ──
    (
        "dk_lifetime_events",
        "lifetime_events",
        "Return all module-load and thread-create/terminate events recorded in the current TTD trace.",
        [],
    ),
    (
        "dk_memory_layout",
        "memory_layout",
        "Return a memory-layout overview: well-known VA landmarks, loaded modules, threads, and heap allocations.",
        [],
    ),
    (
        "dk_strings",
        "strings",
        "Search for strings (ASCII and Unicode) within a process address range. "
        "Supported in user-mode sessions only. Requires: text (search query), "
        "optional: limit (default 100), range_start, range_end.",
        [
            _p("text", str, _REQUIRED),
            _p("limit", int, 100),
            _a("range_start", str, None),
            _a("range_end", str, None),
        ],
    ),
    (
        "dk_pe",
        "pe",
        "Parse and return PE headers, sections, data directories, imports, exports "
        "for the module at the given image base or address.",
        [_a("image_base", str, None), _a("address", str, None)],
    ),
    (
        "dk_page",
        "page",
        "Return the memory page at the given virtual address (or current stack page) "
        "for the current (or specified) thread. Includes raw bytes, pointer-to-symbol "
        "mappings, and pointer-to-heap/local/string analysis.",
        [_a("address", str, None), _p("thread_id", str, None)],
    ),
    (
        "dk_page_svg",
        "page_svg",
        "Return the same data as dk_page but rendered as an SVG diagram showing "
        "memory layout and pointer relationships.",
        [_a("address", str, None), _p("thread_id", str, None)],
    ),
    (
        "dk_page_render",
        "page_render",
        "Return the full page payload from /api/page/render: raw page bytes, "
        "page address, RSP, layout constants, color scheme, pointer annotations, "
        "and page disassembly. With no address, defaults to the current thread's "
        "RSP page. Session-general (no TTD requirement).",
        [_a("address", str, None), _p("thread_id", str, None)],
    ),
    (
        "dk_page_render_code",
        "page_render_code",
        "Return the code-page variant from /api/page/render/code: the page bytes "
        "plus disassembly, without pointer annotations. Use for pages known to "
        "hold code. Session-general (no TTD requirement).",
        [_a("address", str, None), _p("thread_id", str, None)],
    ),
    (
        "dk_page_render_data",
        "page_render_data",
        "Return the data-page variant from /api/page/render/data: the page bytes "
        "plus pointer annotations (symbols, locals, heap, strings, calls), without "
        "disassembly. Use for pages known to hold data. Session-general "
        "(no TTD requirement).",
        [_a("address", str, None), _p("thread_id", str, None)],
    ),
    (
        "dk_model",
        "model",
        "Browse the WinDbg data model via /api/model. expr is a model path or "
        "alias (default @$cursession; e.g. Debugger.Sessions, @$curprocess, "
        "@$curthread). depth caps traversal (default 2, backend max 8). Set "
        "invoke=True with args to call a method path such as "
        "'@$curprocess.Modules[0].Name()'. Returns roots, snippets, notes, a "
        "summary, properties, and items. Session-general (no TTD requirement).",
        [
            _p("expr", str, "@$cursession"),
            _p("depth", int, 2),
            _p("invoke", bool, False),
            _p("args", list, None),
        ],
    ),
    (
        "dk_function_calls",
        "function_calls",
        "Search for all calls to (or returns from) a given symbol or pattern in a TTD trace. "
        "Requires TTD mode. Use target/query/name; limit caps events returned (default 200, max 1000).",
        [
            _p("target", str, None),
            _p("query", str, None),
            _p("name", str, None),
            _p("limit", int, 200),
        ],
    ),
    # ── TTD position-aware ──
    (
        "dk_ttd_registers_at",
        "ttd_registers_at",
        "TTD: return CPU registers at a given position in the trace. "
        "Specify either (major, minor) or a time ratio in [0.0, 1.0]. "
        "Position is restored after the read. Requires TTD mode.",
        [
            _p("major", int, None),
            _p("minor", int, None),
            _p("time_ratio", float, None),
            _p("thread_id", str, None),
        ],
    ),
    (
        "dk_ttd_callstack_at",
        "ttd_callstack_at",
        "TTD: return the call stack at a given position in the trace. "
        "Specify either (major, minor) or a time ratio in [0.0, 1.0]. "
        "Position is restored after the read. Requires TTD mode.",
        [
            _p("major", int, None),
            _p("minor", int, None),
            _p("time_ratio", float, None),
            _p("thread_id", str, None),
        ],
    ),
    (
        "dk_ttd_page_at",
        "ttd_page_at",
        "TTD: return the memory page at a given position and address. "
        "Position is restored after the read. Requires TTD mode.",
        [
            _a("address", str, None),
            _p("major", int, None),
            _p("minor", int, None),
            _p("time_ratio", float, None),
            _p("thread_id", str, None),
        ],
    ),
    (
        "dk_ttd_page_svg_at",
        "ttd_page_svg_at",
        "TTD: return the SVG-rendered memory page at a given position and address. Requires TTD mode.",
        [
            _a("address", str, None),
            _p("major", int, None),
            _p("minor", int, None),
            _p("time_ratio", float, None),
            _p("thread_id", str, None),
        ],
    ),
    (
        "dk_ttd_seek",
        "ttd_seek",
        "TTD: persistently move the cursor to a given position. "
        "Use (major, minor), time_ratio in [0.0, 1.0], or rewind=True to go to start. "
        "Returns the new current position read from `dx @$curpos.IQ`. Requires TTD mode.",
        [
            _p("major", int, None),
            _p("minor", int, None),
            _p("time_ratio", float, None),
            _p("rewind", bool, False),
        ],
    ),
    # ── Phase A ──
    (
        "dk_help",
        "help",
        "Show help for `!dk` subcommands. Pass a subcommand name to get focused help, "
        "or omit to get the full subcommand listing.",
        [_p("command", str, None)],
    ),
    (
        "dk_list_processes",
        "list_processes",
        "List all processes in the system (kernel-mode). Maps to `!dk pses`.",
        [],
    ),
    (
        "dk_dump_process",
        "dump_process",
        "Dump detailed information about a process given its EPROCESS address, "
        "or the current process if no address is given. Maps to `!dk process [addr]`.",
        [_a("address", str, None)],
    ),
    (
        "dk_page_table",
        "page_table",
        "Walk the page table for a given virtual address and return the translation. "
        "Maps to `!dk page <addr>`. Kernel-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_read_memory_typed",
        "read_memory_typed",
        "Read memory at an address with heuristic type enrichment. "
        "Use format='qword' (default, 8-byte values) or 'byte' (raw bytes). "
        "Maps to `!dk as_qword` or `!dk as_mem`.",
        [_a("address", str, _REQUIRED), _p("count", int, 16), _p("format", str, "qword")],
    ),
    (
        "dk_user_registers",
        "user_registers",
        "Display user-mode registers. Maps to `!dk uregs`. User-mode only.",
        [],
    ),
    (
        "dk_vad",
        "vad",
        "Display VAD (Virtual Address Descriptor) information for a given MMVAD address. "
        "Maps to `!dk vad <addr>`. Kernel-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_big_pool",
        "big_pool",
        "Dump kernel Big Pool allocations. Maps to `!dk bigpool`. Kernel-mode.",
        [],
    ),
    (
        "dk_handle_table",
        "handle_table",
        "Dump a kernel handle table given its address. Maps to `!dk handle_table <TableAddr>`. Kernel-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_khandles",
        "khandles",
        "Enumerate all kernel handles. Maps to `!dk khandles`. Kernel-mode.",
        [],
    ),
    # ── Phase B ──
    ("dk_dbgdata", "dbgdata", "Dump the debugger data block. Maps to `!dk dbgdata`.", []),
    (
        "dk_sid",
        "sid",
        "Dump a Security Identifier (SID) at the given address. Maps to `!dk sid <addr>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_token",
        "token",
        "Dump a security token. Maps to `!dk token [addr]`.",
        [_a("address", str, None)],
    ),
    (
        "dk_ps_flags",
        "ps_flags",
        "Analyze process flags. Maps to `!dk ps_flags <EPROCESS_Addr>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_obj",
        "obj",
        "Display object header and type info. Maps to `!dk obj <Object_Addr>`.",
        [_a("address", str, _REQUIRED)],
    ),
    ("dk_gobj", "gobj", "Dump the global root object directory. Maps to `!dk gobj`.", []),
    (
        "dk_obj_dir",
        "obj_dir",
        "List an object directory's contents. Maps to `!dk obj_dir <Directory_Addr>`.",
        [_a("address", str, _REQUIRED)],
    ),
    ("dk_types", "types", "List managed type information. Maps to `!dk types`.", []),
    (
        "dk_modules",
        "modules",
        "List modules. scope='all' (lm), 'user' (lmu), or 'kernel' (lmk).",
        [_p("scope", str, "all")],
    ),
    (
        "dk_load_dml",
        "load_dml",
        "Load a DML file. Maps to `!dk load_dml <File_Path>`.",
        [_p("path", str, _REQUIRED)],
    ),
    ("dk_threads", "threads", "List threads for the current process. Maps to `!dk threads`.", []),
    (
        "dk_size",
        "size",
        "Show a size in different format. Maps to `!dk size <Size_Value>`.",
        [_p("value", str, _REQUIRED)],
    ),
    (
        "dk_va_regions",
        "va_regions",
        "Analyze virtual address regions. Maps to `!dk va_regions`.",
        [],
    ),
    (
        "dk_pages",
        "pages",
        "Dump page table entries for a region. Maps to `!dk pages <Virtual_Addr>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_hole",
        "hole",
        "Inspect a memory hole. Maps to `!dk hole <Address>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_poolhdr",
        "poolhdr",
        "Decode a pool header. Maps to `!dk poolhdr <Address>`.",
        [_a("address", str, _REQUIRED)],
    ),
    ("dk_poolrange", "poolrange", "Dump pool allocation range. Maps to `!dk poolrange`.", []),
    ("dk_pooltrack", "pooltrack", "Analyze pool tracking info. Maps to `!dk pooltrack`.", []),
    ("dk_poolmetrics", "poolmetrics", "Display pool metrics. Maps to `!dk poolmetrics`.", []),
    (
        "dk_free_pool",
        "free_pool",
        "Search for free pool chunks of a given size. Maps to `!dk free_pool <Size_Hex>`.",
        [_p("size_hex", str, _REQUIRED)],
    ),
    (
        "dk_ex_mem",
        "ex_mem",
        "Examine memory at an address. Maps to `!dk ex_mem <Address>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_carve_strs",
        "carve_strs",
        "Carve ANSI strings in a memory range. Maps to `!dk carve_strs <Addr> <Len>`.",
        [_a("address", str, _REQUIRED), _p("length", int, _REQUIRED)],
    ),
    (
        "dk_carve_ustrs",
        "carve_ustrs",
        "Carve Unicode strings in a memory range. Maps to `!dk carve_ustrs <Addr> <Len>`.",
        [_a("address", str, _REQUIRED), _p("length", int, _REQUIRED)],
    ),
    (
        "dk_page_2_svg",
        "page_2_svg",
        "Export a single page to SVG. Maps to `!dk page_2_svg <Addr> <Filename>`.",
        [_a("address", str, _REQUIRED), _p("filename", str, _REQUIRED)],
    ),
    (
        "dk_pages_2_svg",
        "pages_2_svg",
        "Export a range of pages to SVG. Maps to `!dk pages_2_svg <Addr> <Count> <Filename>`.",
        [
            _a("address", str, _REQUIRED),
            _p("count", int, _REQUIRED),
            _p("filename", str, _REQUIRED),
        ],
    ),
    ("dk_sessions", "sessions", "List sessions. Maps to `!dk sessions`.", []),
    ("dk_sessionpool", "sessionpool", "Display the session pool. Maps to `!dk sessionpool`.", []),
    ("dk_args", "args", "Argument analysis (current call). Maps to `!dk args`.", []),
    (
        "dk_link",
        "link",
        "Follow a list link. Maps to `!dk link <Address>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_flink",
        "flink",
        "Follow a forward link. Maps to `!dk flink <Address>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_kall",
        "kall",
        "Dump all stack backtraces for the current process. Maps to `!dk kall`.",
        [],
    ),
    ("dk_pkall", "pkall", "Dump all stack backtraces for all processes. Maps to `!dk pkall`.", []),
    (
        "dk_peguid",
        "peguid",
        "Extract the PE GUID of a module. Maps to `!dk peguid <Address>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_pe_hdr",
        "pe_hdr",
        "Dump a PE header. Maps to `!dk pe_hdr <Addr>`.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_ls_model",
        "ls_model",
        "List model objects (Sessions, Settings, State, Utility, LastEvent). "
        "Maps to `!dk ls_model [root]`.",
        [_p("root", str, None)],
    ),
    ("dk_ls_sessions", "ls_sessions", "List model sessions. Maps to `!dk ls_sessions`.", []),
    (
        "dk_ls_processes",
        "ls_processes",
        "List model processes for a session. Maps to `!dk ls_processes <session_id>`.",
        [_p("session_id", str, _REQUIRED)],
    ),
    (
        "dk_ls_threads",
        "ls_threads",
        "List model threads. Maps to `!dk ls_threads <session_id> <process_id>`.",
        [_p("session_id", str, _REQUIRED), _p("process_id", str, _REQUIRED)],
    ),
    (
        "dk_ls_modules",
        "ls_modules",
        "List model modules. Maps to `!dk ls_modules <session_id> <process_id>`.",
        [_p("session_id", str, _REQUIRED), _p("process_id", str, _REQUIRED)],
    ),
    (
        "dk_ls_handles",
        "ls_handles",
        "List model handles. Maps to `!dk ls_handles <session_id> <process_id>`.",
        [_p("session_id", str, _REQUIRED), _p("process_id", str, _REQUIRED)],
    ),
    ("dk_ps_ttd", "ps_ttd", "Process TTD info. Maps to `!dk ps_ttd`.", []),
    ("dk_session_ttd", "session_ttd", "Session TTD info. Maps to `!dk session_ttd`.", []),
    ("dk_ttd_calls", "ttd_calls", "List TTD calls. Maps to `!dk ttd_calls`.", []),
    (
        "dk_ttd_vis_info",
        "ttd_vis_info",
        "Generate TTD visualization info. Maps to `!dk ttd_vis_info`.",
        [],
    ),
    (
        "dk_ttd_mem_access",
        "ttd_mem_access",
        "Query TTD memory access events for a given address range and access mode — "
        "returns structured JSON with position, IP, address, old/new values, thread ID. "
        "Supports optional time range via explicit positions (major:minor) or percentages (0-100). "
        "Uses the /api/ttd/mem-access endpoint. Requires TTD mode.",
        [
            _a("start_addr", str, _REQUIRED),
            _a("end_addr", str, _REQUIRED),
            _p("mode", str, "W"),
            _p("max_results", int, 500),
            _p("timeout_ms", int, 60000),
            _p("time_start_major", int, None),
            _p("time_start_minor", int, None),
            _p("time_end_major", int, None),
            _p("time_end_minor", int, None),
            _p("time_start_pct", float, None),
            _p("time_end_pct", float, None),
        ],
    ),
    ("dk_ttd_mem_use", "ttd_mem_use", "TTD memory usage info. Maps to `!dk ttd_mem_use`.", []),
    (
        "dk_cur_context",
        "cur_context",
        "Display the current context. Maps to `!dk cur_context`.",
        [],
    ),
    (
        "dk_mobj",
        "mobj",
        "Dump a model object by path. Maps to `!dk mobj <mobj_path>`.",
        [_p("path", str, _REQUIRED)],
    ),
    (
        "dk_mobj_at",
        "mobj_at",
        "Dump a model object at a specific index. Maps to `!dk mobj_at <path> <idx>`.",
        [_p("path", str, _REQUIRED), _p("idx", int, _REQUIRED)],
    ),
    (
        "dk_call",
        "call",
        "Call a model-object function. Maps to `!dk call <mobj_path>`.",
        [_p("path", str, _REQUIRED)],
    ),
    (
        "dk_ccall",
        "ccall",
        "Custom call with context. Maps to `!dk ccall <mobj_path> <context_path>`.",
        [_p("path", str, _REQUIRED), _p("context", str, _REQUIRED)],
    ),
    ("dk_ldttd", "ldttd", "Load/initialize TTD support. Maps to `!dk ldttd`.", []),
    (
        "dk_ldttd_by_range",
        "ldttd_by_range",
        "Load TTD support for a specific range. Maps to `!dk ldttd_by_range <Start> <Stop>`.",
        [_p("start", str, _REQUIRED), _p("stop", str, _REQUIRED)],
    ),
    (
        "dk_dump_ttd_events",
        "dump_ttd_events",
        "Dump recorded TTD events. Maps to `!dk dump_ttd_events`.",
        [],
    ),
    (
        "dk_dump_ttd_events_to_csv",
        "dump_ttd_events_to_csv",
        "Dump recorded TTD events to a CSV file. Maps to `!dk dump_ttd_events_to_csv <Filename>`.",
        [_p("filename", str, _REQUIRED)],
    ),
    (
        "dk_usearch_astr",
        "usearch_astr",
        "Search user memory for an ASCII string. Maps to `!dk usearch_astr <String>`. User-mode.",
        [_p("text", str, _REQUIRED)],
    ),
    (
        "dk_usearch_ustr",
        "usearch_ustr",
        "Search user memory for a Unicode string. Maps to `!dk usearch_ustr <String>`. User-mode.",
        [_p("text", str, _REQUIRED)],
    ),
    (
        "dk_usearch_bytes",
        "usearch_bytes",
        "Search user memory for bytes. Maps to `!dk usearch_bytes <Bytes>`. User-mode.",
        [_p("bytes_hex", str, _REQUIRED)],
    ),
    (
        "dk_usearch_addr_mask",
        "usearch_addr_mask",
        "Search user memory for bytes with a mask. Maps to `!dk usearch_addr_mask <Bytes> <Mask>`. User-mode.",
        [_p("bytes_hex", str, _REQUIRED), _p("mask_hex", str, _REQUIRED)],
    ),
    (
        "dk_usearch_addr",
        "usearch_addr",
        "Search user memory for an address. Maps to `!dk usearch_addr <Address>`. User-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_uaddr_ref_disp",
        "uaddr_ref_disp",
        "Display a user address's references. Maps to `!dk uaddr_ref_disp <Address>`. User-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_uaddr_ref_by",
        "uaddr_ref_by",
        "Find who references a user address. Maps to `!dk uaddr_ref_by <Address>`. User-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_uaddr_ref_tree",
        "uaddr_ref_tree",
        "Build a reference tree for a user address. Maps to `!dk uaddr_ref_tree <Address>`. User-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_uaddr_analyze",
        "uaddr_analyze",
        "Analyze a user address. Maps to `!dk uaddr_analyze <Address>`. User-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_uaddr_analyze2",
        "uaddr_analyze2",
        "Deep analysis of a user address. Maps to `!dk uaddr_analyze2 <Address>`. User-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    (
        "dk_uaddr_analyze_svg",
        "uaddr_analyze_svg",
        "Analyze a user address and render as SVG. Maps to `!dk uaddr_analyze_svg <Address>`. User-mode.",
        [_a("address", str, _REQUIRED)],
    ),
    ("dk_ustacks", "ustacks", "Summarize user-mode stacks. Maps to `!dk ustacks`. User-mode.", []),
    (
        "dk_unloaded_pe",
        "unloaded_pe",
        "Search for potential unloaded PE modules. Maps to `!dk unloaded_pe`. User-mode.",
        [],
    ),
    (
        "dk_heap_ssum",
        "heap_ssum",
        "Display heap size summary. Maps to `!dk heap_ssum`. User-mode.",
        [],
    ),
    (
        "dk_heap_bysize",
        "heap_bysize",
        "List heap allocations of a given size. Maps to `!dk heap_bysize <Size_Hex>`. User-mode.",
        [_p("size_hex", str, _REQUIRED)],
    ),
    (
        "dk_heap_oversize",
        "heap_oversize",
        "List heap allocations larger than a given size. Maps to `!dk heap_oversize <Size_Hex>`. User-mode.",
        [_p("size_hex", str, _REQUIRED)],
    ),
]


# ---------------------------------------------------------------------------
# Auto-generated tool wrappers
# ---------------------------------------------------------------------------


def _build_tool_function(
    client_method_name: str,
    params: list[tuple[str, type, Any, bool]],
) -> Callable[..., dict[str, Any]]:
    """Generate a typed wrapper function that calls a DKHttpClient method.

    The generated function preserves the parameter signature (with type hints
    and defaults) so `mcp.tool()` and `inspect.signature()` see the same
    surface that an explicit hand-written wrapper would expose.

    A parameter is REQUIRED when its default is `_REQUIRED` (i.e. when the
    registry spec used `_REQUIRED` as the default, signalled by Ellipsis in
    the shorthand).  `None` is always a valid optional default.

    Params flagged as addresses (4th tuple element = True) are validated
    against the target's pointer size via `validate_arch_address()` before
    delegating.  This is a no-op for unknown arch (None) and 8-byte arch.
    """
    annotations: dict[str, type] = {}
    signature_parts: list[str] = []
    call_kwargs: list[str] = []
    validate_calls: list[str] = []

    required: list[tuple[str, type, bool]] = []
    optional: list[tuple[str, type, Any, bool]] = []
    for name, typ, default, is_addr in params:
        annotations[name] = typ
        if default is _REQUIRED:
            required.append((name, typ, is_addr))
        else:
            optional.append((name, typ, default, is_addr))

    for name, _, is_addr in required:
        signature_parts.append(name)
        call_kwargs.append(f"{name}={name}")
        if is_addr:
            validate_calls.append(f"    validate_arch_address({name!r}, {name})")
    for name, _, default, is_addr in optional:
        signature_parts.append(f"{name}={default!r}")
        call_kwargs.append(f"{name}={name}")
        if is_addr:
            validate_calls.append(f"    validate_arch_address({name!r}, {name})")

    # Build the validation block.  Indent each pre-call to fit the function body.
    validate_block = "\n".join(validate_calls) + ("\n" if validate_calls else "")

    src = (
        f"def generated_tool({', '.join(signature_parts)}):\n"
        f"{validate_block}"
        f"    return safe_call(get_client().{client_method_name}, {', '.join(call_kwargs)})\n"
    )

    g: dict[str, Any] = {
        "safe_call": safe_call,
        "get_client": get_client,
        "validate_arch_address": validate_arch_address,
    }
    exec(src, g)
    fn = g["generated_tool"]
    fn.__annotations__ = annotations
    fn.__doc__ = None
    return fn


def _validate_registry() -> None:
    """Sanity-check the registry: every tool_name must be a route, every
    client_method must exist on DKHttpClient, and tool names must be unique.
    """
    seen: set[str] = set()
    for entry in TOOL_REGISTRY:
        if len(entry) != 4:
            raise ValueError(f"Bad TOOL_REGISTRY entry: {entry!r}")
        name, method, _desc, params = entry
        if name in seen:
            raise ValueError(f"Duplicate tool name in TOOL_REGISTRY: {name}")
        seen.add(name)
        if name not in ROUTE_MAP:
            raise ValueError(f"TOOL_REGISTRY tool {name!r} is not in ROUTE_MAP")
        if not hasattr(DKHttpClient, method):
            raise ValueError(
                f"TOOL_REGISTRY tool {name!r} references missing client method {method!r}"
            )
    # And: every route in ROUTE_MAP must be registered
    missing_routes = set(ROUTE_MAP) - seen
    if missing_routes:
        raise ValueError(f"TOOL_REGISTRY is missing entries for: {sorted(missing_routes)}")


_validate_registry()


def _register_all_tools() -> None:
    """Attach every tool in TOOL_REGISTRY to the MCP server.

    Each tool is registered with:
      - a tier-prefixed description (``[structured]``, ``[ttd-side-effect]``,
        or ``[advanced]``)
      - MCP ``annotations`` (``tier``, ``requiresTtd``, ``mutatesDebugger``,
        ``isEscapeHatch``)
    """
    for tool_name, client_method, description, params in TOOL_REGISTRY:
        fn = _build_tool_function(client_method, params)
        mcp.tool(
            name=tool_name,
            description=description_for(tool_name, description),
            annotations=annotations_for(tool_name),
        )(fn)
        # Expose under the public name so the stubbed test can find it
        # (FastMCP stores the function under the registered `name` kwarg).
        # The real FastMCP exposes a `_tool_manager._tools` mapping; the
        # test stub exposes `tools` directly. Support both.
        registered = None
        tool_manager = getattr(mcp, "_tool_manager", None)
        if tool_manager is not None and hasattr(tool_manager, "_tools"):
            registered = tool_manager._tools
        elif hasattr(mcp, "tools"):
            registered = mcp.tools
        assert registered is not None and tool_name in registered, (
            f"Tool {tool_name} not registered"
        )


_register_all_tools()


# ---------------------------------------------------------------------------
# Resources and prompts (manually defined — small enough to read at a glance)
# ---------------------------------------------------------------------------


@mcp.resource(
    "dk://capabilities",
    name="dk-capabilities",
    mime_type="application/json",
    description="Declared route map plus best-effort probe of backend reachability.",
)
def dk_capabilities_resource() -> str:
    payload = get_client().discover_capabilities()
    return json.dumps(payload, indent=2, sort_keys=True)


@mcp.resource(
    "dk://session/status",
    name="dk-session-status",
    mime_type="application/json",
    description="Current backend status payload from /api/server/status.",
)
def dk_session_status_resource() -> str:
    payload = safe_call(get_client().server_status)
    return json.dumps(payload, indent=2, sort_keys=True)


@mcp.resource(
    "dk://session/environment",
    name="dk-session-environment",
    mime_type="application/json",
    description="Current debug environment payload from /api/environment.",
)
def dk_session_environment_resource() -> str:
    payload = safe_call(get_client().environment)
    return json.dumps(payload, indent=2, sort_keys=True)


# ---------------------------------------------------------------------------
# Tier discovery resources — let agents introspect the tiering at runtime.
# ---------------------------------------------------------------------------


@mcp.resource(
    "dk://tools/structured",
    name="dk-tools-structured",
    mime_type="application/json",
    description="Sorted list of structured-tier MCP tool names (preferred).",
)
def dk_tools_structured_resource() -> str:
    return json.dumps(sorted(STRUCTURED_TOOLS), indent=2)


@mcp.resource(
    "dk://tools/advanced",
    name="dk-tools-advanced",
    mime_type="application/json",
    description="Sorted list of advanced (command-backed) MCP tool names (fallback).",
)
def dk_tools_advanced_resource() -> str:
    return json.dumps(sorted(ADVANCED_TOOLS), indent=2)


@mcp.resource(
    "dk://tools/by-tier",
    name="dk-tools-by-tier",
    mime_type="application/json",
    description=(
        "Tiered view of all MCP tools: {structured, ttd_mutating, advanced}. "
        "structured tools are preferred; advanced tools are command-backed fallbacks."
    ),
)
def dk_tools_by_tier_resource() -> str:
    payload = tools_by_tier()
    payload["ttd_mutating"] = sorted(TTD_MUTATING_TOOLS)
    return json.dumps(payload, indent=2, sort_keys=True)


@mcp.prompt(
    name="triage-current-state",
    description="Guide an agent through basic dk health, environment, register, callstack, and module inspection.",
)
def triage_current_state() -> str:
    return (
        "Use dk_server_status, dk_environment, dk_get_registers, dk_get_callstack, "
        "and dk_list_modules in that order. Summarize the current debugging state, "
        "highlight anomalies, and recommend the most useful next inspection step."
    )


@mcp.prompt(
    name="analyze-crash-context",
    description="Guide an agent through a minimal crash-context walkthrough.",
)
def analyze_crash_context() -> str:
    return (
        "Gather dk_environment, dk_get_callstack, and dk_get_registers first. "
        "If needed, use dk_list_modules to resolve suspicious frames. "
        "Summarize likely faulting context and next hypotheses."
    )


@mcp.prompt(
    name="prefer-structured-tools",
    description=(
        "Instruct the agent to prefer structured (Tier 1) tools over "
        "command-backed (Tier 3) tools when both can answer the same question."
    ),
)
def prefer_structured_tools() -> str:
    return (
        "Prefer structured-tier tools ([structured]) whenever they cover the "
        "question. Use TTD position-aware reads ([ttd-side-effect]) when "
        "context is a TTD trace position. Reach for advanced-tier tools "
        "([advanced]) only when no structured or ttd_mutating tool exists, "
        "and use dk_execute_command only as a last-resort escape hatch."
    )


@mcp.prompt(
    name="triage-readonly-vs-side-effect",
    description=(
        "Explain which tools mutate the debugger cursor (side effect) "
        "vs which only read state (read-only)."
    ),
)
def triage_readonly_vs_side_effect() -> str:
    return (
        "Read-only tools: all [structured] tools and the dk_ttd_*_at "
        "family under [ttd-side-effect]. These restore the debugger "
        "position before returning.\n\n"
        "Side-effect tools: dk_ttd_seek (under [ttd-side-effect]) "
        "persistently moves the TTD cursor. All other [advanced] tools "
        "may also mutate WinDbg state depending on the underlying "
        "subcommand. Confirm with the user before invoking any "
        "side-effect tool."
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="dk MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default=os.getenv("DK_MCP_TRANSPORT", "stdio"),
        help="MCP transport to use (default: stdio)",
    )
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    mcp.run(args.transport)


if __name__ == "__main__":
    main()
