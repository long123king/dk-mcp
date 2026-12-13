from __future__ import annotations

from typing import Any

SOURCE_NAME = "dk"
DEFAULT_TIMEOUT_SECS = 10.0
DEFAULT_MAX_FRAMES = 40
DEFAULT_BASE_URL = "http://127.0.0.1:8080"

# Per-operation timeout overrides (seconds) for long-running endpoints.
# These are used by the MCP client when no explicit timeout is provided.
# The dk backend enforces its own soft timeout independently.
OPERATION_TIMEOUTS: dict[str, float] = {
    "/api/ttd/mem-access":     60.0,   # TTD memory access can scan many events
    "/api/function-calls":     120.0,  # function-call search over full trace
    "/api/command/execute":    30.0,   # arbitrary WinDbg commands may block
    "/api/strings":            30.0,   # large memory scans
}

# Structured backend routes. Tools that target one of these endpoints
# are classified as "structured" tier in :mod:`tiers`. The set is
# exported for callers that want to introspect route structure (e.g.
# docs, dashboards) without depending on the full tier module.
STRUCTURED_ROUTES: frozenset[str] = frozenset({
    "/api/server/status",
    "/api/server/stop",
    "/api/capabilities",
    "/api/environment",
    "/api/registers",
    "/api/callstack",
    "/api/ttd/threads",
    "/api/ttd/modules",
    "/api/ttd/trace-info",
    "/api/ttd/events/lifetime",
    "/api/memory/layout",
    "/api/strings",
    "/api/pe",
    "/api/page",
    "/api/page/svg",
    "/api/page/render",
    "/api/page/render/code",
    "/api/page/render/data",
    "/api/model",
    "/api/function-calls",
    "/api/ttd/mem-access",
})


def is_structured_route(route: str) -> bool:
    """Return True if ``route`` is a dedicated structured endpoint."""
    return route in STRUCTURED_ROUTES


ROUTE_MAP: dict[str, str] = {
    # v1 core
    "dk_server_status": "/api/server/status",
    "dk_environment": "/api/environment",
    "dk_get_registers": "/api/registers",
    "dk_get_callstack": "/api/callstack",
    "dk_list_threads": "/api/ttd/threads",
    "dk_list_modules": "/api/ttd/modules",
    "dk_trace_info": "/api/ttd/trace-info",
    "dk_execute_command": "/api/command/execute",
    # v1 second wave
    "dk_lifetime_events": "/api/ttd/events/lifetime",
    "dk_memory_layout": "/api/memory/layout",
    "dk_strings": "/api/strings",
    "dk_pe": "/api/pe",
    "dk_page": "/api/page",
    "dk_page_svg": "/api/page/svg",
    "dk_page_render": "/api/page/render",
    "dk_page_render_code": "/api/page/render/code",
    "dk_page_render_data": "/api/page/render/data",
    "dk_model": "/api/model",
    "dk_function_calls": "/api/function-calls",
    # introspection
    "dk_capabilities": "/api/capabilities",
    # TTD position-aware tools (wrap existing routes with major/minor/time)
    "dk_ttd_registers_at": "/api/registers",
    "dk_ttd_callstack_at": "/api/callstack",
    "dk_ttd_page_at": "/api/page",
    "dk_ttd_page_svg_at": "/api/page/svg",
    "dk_ttd_seek": "/api/command/execute",
    # Phase-A dedicated command wrappers
    "dk_help": "/api/command/execute",
    "dk_list_processes": "/api/command/execute",
    "dk_dump_process": "/api/command/execute",
    "dk_page_table": "/api/command/execute",
    "dk_read_memory_typed": "/api/command/execute",
    "dk_user_registers": "/api/command/execute",
    "dk_vad": "/api/command/execute",
    "dk_big_pool": "/api/command/execute",
    "dk_handle_table": "/api/command/execute",
    "dk_khandles": "/api/command/execute",
    # Phase-B dedicated command wrappers
    "dk_dbgdata": "/api/command/execute",
    "dk_sid": "/api/command/execute",
    "dk_token": "/api/command/execute",
    "dk_ps_flags": "/api/command/execute",
    "dk_obj": "/api/command/execute",
    "dk_gobj": "/api/command/execute",
    "dk_obj_dir": "/api/command/execute",
    "dk_types": "/api/command/execute",
    "dk_modules": "/api/command/execute",
    "dk_load_dml": "/api/command/execute",
    "dk_threads": "/api/command/execute",
    "dk_size": "/api/command/execute",
    "dk_va_regions": "/api/command/execute",
    "dk_pages": "/api/command/execute",
    "dk_hole": "/api/command/execute",
    "dk_poolhdr": "/api/command/execute",
    "dk_poolrange": "/api/command/execute",
    "dk_pooltrack": "/api/command/execute",
    "dk_poolmetrics": "/api/command/execute",
    "dk_free_pool": "/api/command/execute",
    "dk_ex_mem": "/api/command/execute",
    "dk_carve_strs": "/api/command/execute",
    "dk_carve_ustrs": "/api/command/execute",
    "dk_page_2_svg": "/api/command/execute",
    "dk_pages_2_svg": "/api/command/execute",
    "dk_sessions": "/api/command/execute",
    "dk_sessionpool": "/api/command/execute",
    "dk_args": "/api/command/execute",
    "dk_link": "/api/command/execute",
    "dk_flink": "/api/command/execute",
    "dk_kall": "/api/command/execute",
    "dk_pkall": "/api/command/execute",
    "dk_peguid": "/api/command/execute",
    "dk_ls_model": "/api/command/execute",
    "dk_ls_sessions": "/api/command/execute",
    "dk_ls_processes": "/api/command/execute",
    "dk_ls_threads": "/api/command/execute",
    "dk_ls_modules": "/api/command/execute",
    "dk_ls_handles": "/api/command/execute",
    "dk_ps_ttd": "/api/command/execute",
    "dk_session_ttd": "/api/command/execute",
    "dk_ttd_calls": "/api/command/execute",
    "dk_ttd_vis_info": "/api/command/execute",
    "dk_ttd_mem_access": "/api/ttd/mem-access",
    "dk_ttd_mem_use": "/api/command/execute",
    "dk_cur_context": "/api/command/execute",
    "dk_mobj": "/api/command/execute",
    "dk_mobj_at": "/api/command/execute",
    "dk_call": "/api/command/execute",
    "dk_ccall": "/api/command/execute",
    "dk_ldttd": "/api/command/execute",
    "dk_ldttd_by_range": "/api/command/execute",
    "dk_dump_ttd_events": "/api/command/execute",
    "dk_dump_ttd_events_to_csv": "/api/command/execute",
    "dk_usearch_astr": "/api/command/execute",
    "dk_usearch_ustr": "/api/command/execute",
    "dk_usearch_bytes": "/api/command/execute",
    "dk_usearch_addr_mask": "/api/command/execute",
    "dk_usearch_addr": "/api/command/execute",
    "dk_uaddr_ref_disp": "/api/command/execute",
    "dk_uaddr_ref_by": "/api/command/execute",
    "dk_uaddr_ref_tree": "/api/command/execute",
    "dk_uaddr_analyze": "/api/command/execute",
    "dk_uaddr_analyze2": "/api/command/execute",
    "dk_uaddr_analyze_svg": "/api/command/execute",
    "dk_ustacks": "/api/command/execute",
    "dk_unloaded_pe": "/api/command/execute",
    "dk_heap_ssum": "/api/command/execute",
    "dk_heap_bysize": "/api/command/execute",
    "dk_heap_oversize": "/api/command/execute",
    "dk_pe_hdr": "/api/command/execute",
}

# Map from dk backend route → mode tag the route requires to be enabled.
# Tags: "ok" | "ttd" | "usermode" | "kernelmode"
ROUTE_MODE: dict[str, str] = {
    "/api/server/status":       "ok",
    "/api/server/stop":         "ok",
    "/api/capabilities":        "ok",
    "/api/environment":         "ok",
    "/api/registers":           "ok",
    "/api/callstack":           "ok",
    "/api/ttd/threads":         "ttd",
    "/api/ttd/modules":         "ok",
    "/api/ttd/trace-info":      "ok",
    "/api/ttd/events/lifetime": "ttd",
    "/api/command/execute":     "ok",
    "/api/memory/layout":       "ok",
    "/api/strings":             "usermode",
    "/api/pe":                  "ok",
    "/api/page":                "ok",
    "/api/page/svg":            "ok",
    "/api/page/render":         "ok",
    "/api/page/render/code":    "ok",
    "/api/page/render/data":    "ok",
    "/api/model":               "ok",
    "/api/function-calls":      "ttd",
    "/api/ttd/mem-access":      "ttd",
}

# Kernel-only command wrappers — the `!dk` subcommand is a no-op (or
# errors) in pure user-mode sessions.
KERNEL_ONLY_TOOLS: frozenset[str] = frozenset({
    "dk_list_processes",       # !dk pses — kernel process enumeration
    "dk_dump_process",         # !dk process — EPROCESS inspection
    "dk_page_table",           # !dk page — page-table walk
    "dk_pages",                # !dk pages — page table entries for region
    "dk_vad",                  # !dk vad — MMVAD inspection
    "dk_hole",                 # !dk hole — memory hole inspection
    "dk_big_pool",             # !dk bigpool — kernel pool
    "dk_handle_table",         # !dk handle_table — kernel handle table
    "dk_khandles",             # !dk khandles — kernel handle enumeration
    "dk_dbgdata",              # !dk dbgdata — debugger data block
    "dk_sid",                  # !dk sid — SID
    "dk_token",                # !dk token — security token
    "dk_ps_flags",             # !dk ps_flags — process flags
    "dk_obj",                  # !dk obj — object header
    "dk_gobj",                 # !dk gobj — global object directory
    "dk_obj_dir",              # !dk obj_dir — object directory
    "dk_modules",              # !dk lmu/lmk — module enumeration
    "dk_size",                 # !dk size — size format
    "dk_va_regions",           # !dk va_regions — VA region analysis
    "dk_poolhdr",              # !dk poolhdr — pool header
    "dk_poolrange",            # !dk poolrange — pool range
    "dk_pooltrack",            # !dk pooltrack — pool tracking
    "dk_poolmetrics",          # !dk poolmetrics — pool metrics
    "dk_free_pool",            # !dk free_pool — free pool chunks
    "dk_sessions",             # !dk sessions — session list
    "dk_sessionpool",          # !dk sessionpool — session pool
    "dk_kall",                 # !dk kall — all stacks
    "dk_pkall",                # !dk pkall — all-process stacks
    "dk_link",                 # !dk link — list link
    "dk_flink",                # !dk flink — forward link
    "dk_cur_context",          # !dk cur_context — current context
    "dk_ls_model",             # !dk ls_model — model objects
    "dk_ls_sessions",          # !dk ls_sessions — model sessions
    "dk_ls_processes",         # !dk ls_processes — model processes
    "dk_ls_threads",           # !dk ls_threads — model threads
    "dk_ls_modules",           # !dk ls_modules — model modules
    "dk_ls_handles",           # !dk ls_handles — model handles
    "dk_ps_ttd",               # !dk ps_ttd — process TTD info
    "dk_session_ttd",          # !dk session_ttd — session TTD info
    "dk_mobj",                 # !dk mobj — model object dump
    "dk_mobj_at",              # !dk mobj_at — model object at index
    "dk_call",                 # !dk call — call function
    "dk_ccall",                # !dk ccall — custom call
    "dk_types",                # !dk types — managed types
    "dk_peguid",               # !dk peguid — PE GUID
    "dk_pe_hdr",               # !dk pe_hdr — PE header
})

# User-only command wrappers.
USER_ONLY_TOOLS: frozenset[str] = frozenset({
    "dk_user_registers",       # !dk uregs
    "dk_unloaded_pe",          # !dk unloaded_pe
    "dk_heap_ssum",            # !dk heap_ssum
    "dk_heap_bysize",          # !dk heap_bysize
    "dk_heap_oversize",        # !dk heap_oversize
    "dk_ustacks",              # !dk ustacks
    "dk_usearch_astr",         # !dk usearch_astr
    "dk_usearch_ustr",         # !dk usearch_ustr
    "dk_usearch_bytes",        # !dk usearch_bytes
    "dk_usearch_addr_mask",    # !dk usearch_addr_mask
    "dk_usearch_addr",         # !dk usearch_addr
    "dk_uaddr_ref_disp",       # !dk uaddr_ref_disp
    "dk_uaddr_ref_by",         # !dk uaddr_ref_by
    "dk_uaddr_ref_tree",       # !dk uaddr_ref_tree
    "dk_uaddr_analyze",        # !dk uaddr_analyze
    "dk_uaddr_analyze2",       # !dk uaddr_analyze2
    "dk_uaddr_analyze_svg",    # !dk uaddr_analyze_svg
})

# TTD-only command wrappers.
TTD_ONLY_TOOLS: frozenset[str] = frozenset({
    "dk_ttd_registers_at",
    "dk_ttd_callstack_at",
    "dk_ttd_page_at",
    "dk_ttd_page_svg_at",
    "dk_ttd_seek",
    "dk_ttd_calls",
    "dk_ttd_vis_info",
    "dk_ttd_mem_access",
    "dk_ttd_mem_use",
    "dk_dump_ttd_events",
    "dk_dump_ttd_events_to_csv",
    "dk_ldttd",
    "dk_ldttd_by_range",
})


def _tool_mode(tool: str, route: str) -> str:
    """Return the mode tag a tool requires.

    TTD-only wrappers are forced to "ttd" even when their underlying
    route has a different tag (e.g. /api/registers is "ok" but
    dk_ttd_registers_at is "ttd"). Kernel- and user-only wrappers
    are forced to "kernelmode" / "usermode" respectively.
    """
    if tool in TTD_ONLY_TOOLS:
        return "ttd"
    if tool in KERNEL_ONLY_TOOLS:
        return "kernelmode"
    if tool in USER_ONLY_TOOLS:
        return "usermode"
    return ROUTE_MODE[route]


# Reverse lookup: tool name → required mode tag (computed from ROUTE_MAP + ROUTE_MODE).
TOOL_MODE_REQUIREMENT: dict[str, str] = {
    tool: _tool_mode(tool, route)
    for tool, route in ROUTE_MAP.items()
}


def compute_advertised_tools(
    is_ttd: bool,
    is_usermode: bool,
    is_kernelmode: bool,
    pointer_size: int | None = None,
) -> list[str]:
    """Filter TOOL_MODE_REQUIREMENT by the current session's mode flags.

    Returns the list of tool names that can be advertised right now.
    Tools with requirement "ok" are always included; the others require
    a matching mode flag.

    The optional `pointer_size` argument is currently used to:
      - Fall back to "all tools" (None) when unknown so legacy x64 builds
        keep working unchanged.
      - Allow the wrapper to filter tools by arch in the future
        (e.g. arch=4 vs arch=8) without breaking the existing 4-tag model.
    Today every tool is arch-portable, so this argument is observed for
    future use but does not filter the result.
    """
    enabled: list[str] = []
    for tool, tag in TOOL_MODE_REQUIREMENT.items():
        if tag == "ok":
            enabled.append(tool)
        elif tag == "ttd" and is_ttd:
            enabled.append(tool)
        elif tag == "usermode" and is_usermode:
            enabled.append(tool)
        elif tag == "kernelmode" and is_kernelmode:
            enabled.append(tool)
    return enabled
