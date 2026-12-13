"""End-to-end smoke tests: invoke every registered MCP tool via the stub
and verify it returns a properly-shaped envelope (success or DKBackendError).

Uses respx to mock the underlying HTTP transport.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx

import dk.mcp.server as server_module
from dk.mcp.routes import ROUTE_MAP

# ---------------------------------------------------------------------------
# Smoke: every tool can be called with no required args and returns a dict
# ---------------------------------------------------------------------------


# Tools that take required args; we can't smoke-test them without args
TOOLS_WITH_REQUIRED_ARGS = {
    "dk_sid",
    "dk_ps_flags",
    "dk_obj",
    "dk_obj_dir",
    "dk_vad",
    "dk_handle_table",
    "dk_page_table",
    "dk_hole",
    "dk_pages",
    "dk_poolhdr",
    "dk_free_pool",
    "dk_ex_mem",
    "dk_size",
    "dk_load_dml",
    "dk_mobj",
    "dk_call",
    "dk_ccall",
    "dk_link",
    "dk_flink",
    "dk_peguid",
    "dk_pe_hdr",
    "dk_ls_processes",
    "dk_ls_threads",
    "dk_ls_modules",
    "dk_ls_handles",
    "dk_carve_strs",
    "dk_carve_ustrs",
    "dk_page_2_svg",
    "dk_pages_2_svg",
    "dk_heap_bysize",
    "dk_heap_oversize",
    "dk_usearch_astr",
    "dk_usearch_ustr",
    "dk_usearch_bytes",
    "dk_usearch_addr_mask",
    "dk_usearch_addr",
    "dk_uaddr_ref_disp",
    "dk_uaddr_ref_by",
    "dk_uaddr_ref_tree",
    "dk_uaddr_analyze",
    "dk_uaddr_analyze2",
    "dk_uaddr_analyze_svg",
    "dk_dump_ttd_events_to_csv",
    "dk_ldttd_by_range",
    "dk_execute_command",  # requires command=
    "dk_strings",  # requires text=
    "dk_read_memory_typed",  # requires address=
    "dk_mobj_at",  # requires path=, idx=
    "dk_ttd_mem_access",  # requires start_addr=, end_addr=
}


@respx.mock
@pytest.mark.parametrize("tool_name", sorted(ROUTE_MAP.keys()))
def test_every_tool_returns_envelope(tool_name):
    """Call each MCP tool with no required args and confirm the response shape."""

    # Mock all /api/* endpoints to return a success envelope
    respx.route(url__regex=r"http://127\.0\.0\.1:8080/api/.*").mock(
        return_value=httpx.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "1",
                "data": {"ok": True},
            },
        )
    )

    if tool_name in TOOLS_WITH_REQUIRED_ARGS:
        pytest.skip(f"{tool_name} has required args — covered in unit tests")

    fn = server_module.mcp.tools.get(tool_name)
    assert fn is not None, f"{tool_name} is registered but not found in mcp.tools"

    try:
        result = fn()
    except Exception as e:
        pytest.fail(f"{tool_name} raised {type(e).__name__}: {e}")

    # All responses should be dicts with an "ok" key
    assert isinstance(result, dict), f"{tool_name} returned {type(result).__name__}"
    assert "ok" in result, f"{tool_name} response missing 'ok' key: {result}"


# ---------------------------------------------------------------------------
# safe_call: error envelope conversion
# ---------------------------------------------------------------------------


@respx.mock
def test_dk_server_status_returns_error_envelope_on_404():
    """When the backend is unreachable, safe_call should return an error envelope
    rather than raising."""

    base_url = "http://127.0.0.1:8080"
    respx.get(f"{base_url}/api/server/status").mock(
        return_value=httpx.Response(500, json={"error": "down"})
    )
    fn = server_module.mcp.tools["dk_server_status"]
    result = fn()
    assert result["ok"] is False
    assert result["error_code"] == "DK_ROUTE_ERROR"
    assert result["status"] == 500
    assert result["source"] == "dk"


# ---------------------------------------------------------------------------
# TTD tool smoke: each TTD-position tool routes to the right endpoint
# ---------------------------------------------------------------------------


TTD_POSITION_TOOLS = [
    "dk_ttd_registers_at",
    "dk_ttd_callstack_at",
    "dk_ttd_page_at",
    "dk_ttd_page_svg_at",
]


@respx.mock
@pytest.mark.parametrize("tool_name", TTD_POSITION_TOOLS)
def test_ttd_position_tools_accept_position_args(tool_name):
    """TTD-position tools should accept major/minor/time_ratio and
    serialize them as query params to the right route."""
    expected_routes = {
        "dk_ttd_registers_at": "/api/registers",
        "dk_ttd_callstack_at": "/api/callstack",
        "dk_ttd_page_at": "/api/page",
        "dk_ttd_page_svg_at": "/api/page/svg",
    }
    route = respx.route(url__regex=r"http://127\.0\.0\.1:8080/api/.*").mock(
        return_value=httpx.Response(200, json={"schemaVersion": "1.0"})
    )

    fn = server_module.mcp.tools[tool_name]
    fn(major=42, minor=7, time_ratio=None, thread_id="0xff")

    called_url = str(route.calls.last.request.url)
    assert expected_routes[tool_name] in called_url
    assert "major=42" in called_url
    assert "minor=7" in called_url
    assert "thread_id=0xff" in called_url


# ---------------------------------------------------------------------------
# dk_help wraps `!dk help`
# ---------------------------------------------------------------------------


@respx.mock
def test_dk_help_renders_to_correct_command():
    base_url = "http://127.0.0.1:8080"
    post_route = respx.route(method="POST", url=f"{base_url}/api/command/execute").mock(
        return_value=httpx.Response(200, json={"schemaVersion": "1.0"})
    )
    fn = server_module.mcp.tools["dk_help"]
    fn(command="vad")
    body = json.loads(post_route.calls.last.request.content)
    assert body == {"command": "!dk help vad"}
