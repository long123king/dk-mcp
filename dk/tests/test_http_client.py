"""Tests for dk_http_client.py — request shapes, POST/GET fallback, error handling.

Uses respx to mock the dk C++ backend at the httpx transport level.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from dk.mcp.dk_http_client import (
    DKBackendError,
    DKClientConfig,
    DKHttpClient,
)

# ---------------------------------------------------------------------------
# GET requests — v1 routes
# ---------------------------------------------------------------------------


class TestGetRequests:
    @respx.mock
    def test_server_status(self, client, base_url):
        respx.get(f"{base_url}/api/server/status").mock(
            return_value=httpx.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "1",
                    "server": {"running": True, "host": "127.0.0.1", "port": 8080},
                },
            )
        )
        result = client.server_status()
        assert result["ok"] is True
        assert result["data"]["server"]["running"] is True
        assert result["endpoint"] == "/api/server/status"

    @respx.mock
    def test_get_registers_with_thread(self, client, base_url):
        route = respx.get(f"{base_url}/api/registers").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "requestId": "1", "registers": {}}
            )
        )
        client.get_registers(thread_id="0xff")
        # thread_id should be sent as query param
        assert route.calls.call_count == 1
        request = route.calls.last.request
        assert "thread_id=0xff" in str(request.url)

    @respx.mock
    def test_get_callstack_no_args(self, client, base_url):
        respx.get(f"{base_url}/api/callstack").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "frames": []})
        )
        result = client.get_callstack()
        assert result["ok"] is True

    @respx.mock
    def test_environment(self, client, base_url):
        respx.get(f"{base_url}/api/environment").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "available": True})
        )
        result = client.environment()
        assert result["ok"] is True
        assert result["data"]["available"] is True

    @respx.mock
    def test_list_threads(self, client, base_url):
        respx.get(f"{base_url}/api/ttd/threads").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "threads": []})
        )
        result = client.list_threads()
        assert result["ok"] is True

    @respx.mock
    def test_list_modules(self, client, base_url):
        respx.get(f"{base_url}/api/ttd/modules").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "modules": []})
        )
        result = client.list_modules()
        assert result["ok"] is True

    @respx.mock
    def test_trace_info(self, client, base_url):
        respx.get(f"{base_url}/api/ttd/trace-info").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "trace": {}})
        )
        result = client.trace_info()
        assert result["ok"] is True

    @respx.mock
    def test_lifetime_events(self, client, base_url):
        respx.get(f"{base_url}/api/ttd/events/lifetime").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "events": []})
        )
        result = client.lifetime_events()
        assert result["ok"] is True

    @respx.mock
    def test_memory_layout(self, client, base_url):
        respx.get(f"{base_url}/api/memory/layout").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "modules": []})
        )
        result = client.memory_layout()
        assert result["ok"] is True

    @respx.mock
    def test_strings_with_query(self, client, base_url):
        route = respx.get(f"{base_url}/api/strings").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "ascii": []})
        )
        client.strings(text="hello", limit=50)
        request = route.calls.last.request
        url = str(request.url)
        assert "q=hello" in url
        assert "limit=50" in url

    @respx.mock
    def test_pe_with_image_base(self, client, base_url):
        route = respx.get(f"{base_url}/api/pe").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0"})
        )
        client.pe(image_base="0x7ff6")
        url = str(route.calls.last.request.url)
        assert "imageBase=0x7ff6" in url

    @respx.mock
    def test_pe_falls_back_to_address(self, client, base_url):
        route = respx.get(f"{base_url}/api/pe").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0"})
        )
        client.pe(address="0x7ff6")
        url = str(route.calls.last.request.url)
        assert "address=0x7ff6" in url

    @respx.mock
    def test_page(self, client, base_url):
        respx.get(f"{base_url}/api/page").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "pageAddr": "0x1"})
        )
        result = client.page(address="0x1")
        assert result["ok"] is True

    @respx.mock
    @pytest.mark.parametrize(
        "method,route",
        [
            ("page_render", "/api/page/render"),
            ("page_render_code", "/api/page/render/code"),
            ("page_render_data", "/api/page/render/data"),
        ],
    )
    def test_page_render_variants(self, client, base_url, method, route):
        respx.get(f"{base_url}{route}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "schemaVersion": "2.0",
                    "pageAddr": "0x7ff600001000",
                    "available": True,
                    "bytes": "00" * 16,
                },
            )
        )
        result = getattr(client, method)(address="0x7ff600001234", thread_id="0xff")
        assert result["ok"] is True
        assert result["endpoint"] == route
        params = respx.calls.last.request.url.params
        assert params["address"] == "0x7ff600001234"
        assert params["thread_id"] == "0xff"

    @respx.mock
    def test_model_defaults(self, client, base_url):
        route = respx.get(f"{base_url}/api/model").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "2.0", "expression": "@$cursession"}
            )
        )
        result = client.model()
        assert result["ok"] is True
        assert result["endpoint"] == "/api/model"
        params = route.calls.last.request.url.params
        assert params["expr"] == "@$cursession"
        assert params["depth"] == "2"

    @respx.mock
    def test_model_invoke_with_args(self, client, base_url):
        route = respx.get(f"{base_url}/api/model").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "2.0"})
        )
        client.model(
            expr="@$curprocess.Modules[0].Name()",
            depth=4,
            invoke=True,
            args=["true"],
        )
        params = route.calls.last.request.url.params
        assert params["expr"] == "@$curprocess.Modules[0].Name()"
        assert params["depth"] == "4"
        assert params["invoke"] == "1"
        assert params["args"] == "true"

    @respx.mock
    def test_function_calls(self, client, base_url):
        route = respx.get(f"{base_url}/api/function-calls").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "events": []})
        )
        client.function_calls(target="NtCreateFile", limit=10)
        url = str(route.calls.last.request.url)
        assert "target=NtCreateFile" in url
        assert "limit=10" in url


# ---------------------------------------------------------------------------
# POST → GET fallback for execute_command
# ---------------------------------------------------------------------------


class TestExecuteCommand:
    @respx.mock
    def test_prefer_post_sends_json_body(self, base_url):
        # C++ with patch 0002 accepts POST
        route = respx.post(f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "ok"}}
            )
        )
        c = DKHttpClient(DKClientConfig(base_url=base_url, prefer_post_json=True))
        c.execute_command("k")
        request = route.calls.last.request
        assert request.method == "POST"
        body = json.loads(request.content)
        assert body == {"command": "k"}

    @respx.mock
    def test_post_405_falls_back_to_get(self, base_url):
        # Old dk build: 405 on POST, must fall back to GET
        post_route = respx.post(f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                405,
                json={"schemaVersion": "1.0", "error": {"code": "METHOD_NOT_ALLOWED"}},
            )
        )
        get_route = respx.get(f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "ok"}}
            )
        )
        c = DKHttpClient(DKClientConfig(base_url=base_url, prefer_post_json=True))
        result = c.execute_command("k")
        assert result["ok"] is True
        assert post_route.calls.call_count == 1
        assert get_route.calls.call_count == 1

    @respx.mock
    def test_prefer_post_disabled_sends_get(self, base_url):
        get_route = respx.get(f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "ok"}}
            )
        )
        c = DKHttpClient(DKClientConfig(base_url=base_url, prefer_post_json=False))
        c.execute_command("k")
        assert get_route.calls.call_count == 1

    @respx.mock
    def test_empty_command_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.execute_command("   ")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_execute_command_error_envelope(self, client, base_url):
        respx.post(f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(500, json={"schemaVersion": "1.0", "error": {}})
        )
        # POST + 500 should NOT fall back (only 405 does)
        with pytest.raises(DKBackendError) as exc_info:
            client.execute_command("k")
        assert exc_info.value.error_code == "DK_ROUTE_ERROR"
        assert exc_info.value.status == 500


# ---------------------------------------------------------------------------
# TTD position-aware tools
# ---------------------------------------------------------------------------


class TestTtdPosition:
    @respx.mock
    def test_ttd_registers_at_with_major_minor(self, client, base_url):
        route = respx.get(f"{base_url}/api/registers").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "registers": {}})
        )
        client.ttd_registers_at(major=42, minor=7, thread_id="0xff")
        url = str(route.calls.last.request.url)
        assert "major=42" in url
        assert "minor=7" in url
        assert "thread_id=0xff" in url

    @respx.mock
    def test_ttd_registers_at_with_time_ratio(self, client, base_url):
        route = respx.get(f"{base_url}/api/registers").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0"})
        )
        client.ttd_registers_at(time_ratio=0.5)
        url = str(route.calls.last.request.url)
        assert "time=0.500000" in url
        assert "major" not in url

    @respx.mock
    def test_ttd_callstack_at(self, client, base_url):
        route = respx.get(f"{base_url}/api/callstack").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0", "frames": []})
        )
        client.ttd_callstack_at(major=10, minor=20)
        url = str(route.calls.last.request.url)
        assert "major=10" in url
        assert "minor=20" in url

    @respx.mock
    def test_ttd_page_at_with_address(self, client, base_url):
        route = respx.get(f"{base_url}/api/page").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0"})
        )
        client.ttd_page_at(address="0x1", major=5, minor=0, thread_id="0x1")
        url = str(route.calls.last.request.url)
        assert "address=0x1" in url
        assert "major=5" in url
        assert "thread_id=0x1" in url

    @respx.mock
    def test_ttd_page_svg_at(self, client, base_url):
        route = respx.get(f"{base_url}/api/page/svg").mock(
            return_value=httpx.Response(200, json={"schemaVersion": "1.0"})
        )
        client.ttd_page_svg_at(address="0x1", major=5)
        url = str(route.calls.last.request.url)
        assert "address=0x1" in url
        assert "major=5" in url

    @respx.mock
    def test_ttd_seek_rewind(self, client, base_url):
        # ttd_seek does: POST !tt ..., then GET dx @$curpos.IQ
        post_route = respx.route(method="POST", url=f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "ok"}}
            )
        )
        get_route = respx.route(method="GET", url__regex=r".*/api/command/execute.*").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "0:0"}}
            )
        )
        result = client.ttd_seek(rewind=True)
        assert result["ok"] is True
        assert post_route.calls.call_count == 1
        assert get_route.calls.call_count == 1
        body = json.loads(post_route.calls.last.request.content)
        assert body == {"command": "!tt 0:0"}

    @respx.mock
    def test_ttd_seek_with_time_ratio(self, client, base_url):
        post_route = respx.route(method="POST", url=f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "ok"}}
            )
        )
        respx.route(method="GET", url__regex=r".*/api/command/execute.*").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "0.25"}}
            )
        )
        result = client.ttd_seek(time_ratio=0.25)
        assert result["ok"] is True
        body = json.loads(post_route.calls.last.request.content)
        assert body == {"command": "!tt -seek 0.250000"}


# ---------------------------------------------------------------------------
# Phase A/B subcommand wrappers — all use /api/command/execute
# ---------------------------------------------------------------------------


class TestPhaseACommands:
    """Sample a few Phase A wrappers to confirm the `!dk <sub>` command is sent."""

    @pytest.mark.parametrize(
        "method,args,expected_sub",
        [
            ("list_processes", {}, "!dk pses"),
            ("dump_process", {"address": "0xfff"}, "!dk process 0xfff"),
            ("dump_process", {}, "!dk process"),
            ("page_table", {"address": "0x1000"}, "!dk page 0x1000"),
            ("user_registers", {}, "!dk uregs"),
            ("vad", {"address": "0xa"}, "!dk vad 0xa"),
            ("big_pool", {}, "!dk bigpool"),
            ("handle_table", {"address": "0xb"}, "!dk handle_table 0xb"),
            ("khandles", {}, "!dk khandles"),
            ("help", {}, "!dk help"),
            ("help", {"command": "vad"}, "!dk help vad"),
            ("read_memory_typed", {"address": "0x1", "count": 8}, "!dk as_qword 0x1 8"),
            (
                "read_memory_typed",
                {"address": "0x1", "count": 8, "format": "byte"},
                "!dk as_mem 0x1 8",
            ),
        ],
    )
    @respx.mock
    def test_phase_a_command_is_correct(self, client, base_url, method, args, expected_sub):
        respx.post(f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "ok"}}
            )
        )
        result = getattr(client, method)(**args)
        assert result["ok"] is True
        assert result["details"]["dk_command"] == expected_sub

    @respx.mock
    def test_page_table_empty_address_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.page_table("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_read_memory_typed_bad_format_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.read_memory_typed(address="0x1", count=8, format="dword")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_read_memory_typed_zero_count_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.read_memory_typed(address="0x1", count=0)
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"


class TestPhaseBCommands:
    """Sample a representative slice of Phase B wrappers."""

    @pytest.mark.parametrize(
        "method,args,expected_sub",
        [
            ("dbgdata", {}, "!dk dbgdata"),
            ("sid", {"address": "0xabc"}, "!dk sid 0xabc"),
            ("token", {"address": "0xdef"}, "!dk token 0xdef"),
            ("token", {}, "!dk token"),
            ("ps_flags", {"address": "0x1"}, "!dk ps_flags 0x1"),
            ("obj", {"address": "0x2"}, "!dk obj 0x2"),
            ("gobj", {}, "!dk gobj"),
            ("obj_dir", {"address": "0x3"}, "!dk obj_dir 0x3"),
            ("types", {}, "!dk types"),
            ("modules", {"scope": "all"}, "!dk lm"),
            ("modules", {"scope": "user"}, "!dk lmu"),
            ("modules", {"scope": "kernel"}, "!dk lmk"),
            ("threads", {}, "!dk threads"),
            ("size", {"value": "0x1000"}, "!dk size 0x1000"),
            ("va_regions", {}, "!dk va_regions"),
            ("pages", {"address": "0x10000"}, "!dk pages 0x10000"),
            ("hole", {"address": "0x1"}, "!dk hole 0x1"),
            ("poolhdr", {"address": "0x2"}, "!dk poolhdr 0x2"),
            ("poolrange", {}, "!dk poolrange"),
            ("pooltrack", {}, "!dk pooltrack"),
            ("poolmetrics", {}, "!dk poolmetrics"),
            ("free_pool", {"size_hex": "0x100"}, "!dk free_pool 0x100"),
            ("ex_mem", {"address": "0x1"}, "!dk ex_mem 0x1"),
            ("carve_strs", {"address": "0x1", "length": 0x100}, "!dk carve_strs 0x1 256"),
            ("carve_ustrs", {"address": "0x1", "length": 0x100}, "!dk carve_ustrs 0x1 256"),
            ("page_2_svg", {"address": "0x1", "filename": "f.svg"}, "!dk page_2_svg 0x1 f.svg"),
            (
                "pages_2_svg",
                {"address": "0x1", "count": 4, "filename": "f.svg"},
                "!dk pages_2_svg 0x1 4 f.svg",
            ),
            ("sessions", {}, "!dk sessions"),
            ("sessionpool", {}, "!dk sessionpool"),
            ("args", {}, "!dk args"),
            ("link", {"address": "0x1"}, "!dk link 0x1"),
            ("flink", {"address": "0x2"}, "!dk flink 0x2"),
            ("kall", {}, "!dk kall"),
            ("pkall", {}, "!dk pkall"),
            ("peguid", {"address": "0x3"}, "!dk peguid 0x3"),
            ("pe_hdr", {"address": "0x4"}, "!dk pe_hdr 0x4"),
            ("ls_model", {}, "!dk ls_model"),
            ("ls_model", {"root": "Sessions"}, "!dk ls_model Sessions"),
            ("ls_sessions", {}, "!dk ls_sessions"),
            ("ls_processes", {"session_id": "0:0"}, "!dk ls_processes 0:0"),
            ("ls_threads", {"session_id": "0:0", "process_id": "0x1"}, "!dk ls_threads 0:0 0x1"),
            ("ls_modules", {"session_id": "0:0", "process_id": "0x1"}, "!dk ls_modules 0:0 0x1"),
            ("ls_handles", {"session_id": "0:0", "process_id": "0x1"}, "!dk ls_handles 0:0 0x1"),
            ("ps_ttd", {}, "!dk ps_ttd"),
            ("session_ttd", {}, "!dk session_ttd"),
            ("ttd_calls", {}, "!dk ttd_calls"),
            ("ttd_vis_info", {}, "!dk ttd_vis_info"),
            ("ttd_mem_use", {}, "!dk ttd_mem_use"),
            ("cur_context", {}, "!dk cur_context"),
            ("mobj", {"path": "Sessions"}, "!dk mobj Sessions"),
            ("mobj_at", {"path": "Sessions", "idx": 2}, "!dk mobj_at Sessions 2"),
            ("call", {"path": "X"}, "!dk call X"),
            ("ccall", {"path": "X", "context": "Y"}, "!dk ccall X Y"),
            ("ldttd", {}, "!dk ldttd"),
            ("ldttd_by_range", {"start": "0:0", "stop": "1:0"}, "!dk ldttd_by_range 0:0 1:0"),
            ("dump_ttd_events", {}, "!dk dump_ttd_events"),
            ("dump_ttd_events_to_csv", {"filename": "o.csv"}, "!dk dump_ttd_events_to_csv o.csv"),
            ("usearch_astr", {"text": "hello"}, "!dk usearch_astr hello"),
            ("usearch_ustr", {"text": "world"}, "!dk usearch_ustr world"),
            ("usearch_bytes", {"bytes_hex": "90 90"}, "!dk usearch_bytes 90 90"),
            (
                "usearch_addr_mask",
                {"bytes_hex": "DE AD", "mask_hex": "FF 00"},
                "!dk usearch_addr_mask DE AD FF 00",
            ),
            ("usearch_addr", {"address": "0x1"}, "!dk usearch_addr 0x1"),
            ("uaddr_ref_disp", {"address": "0x1"}, "!dk uaddr_ref_disp 0x1"),
            ("uaddr_ref_by", {"address": "0x1"}, "!dk uaddr_ref_by 0x1"),
            ("uaddr_ref_tree", {"address": "0x1"}, "!dk uaddr_ref_tree 0x1"),
            ("uaddr_analyze", {"address": "0x1"}, "!dk uaddr_analyze 0x1"),
            ("uaddr_analyze2", {"address": "0x1"}, "!dk uaddr_analyze2 0x1"),
            ("uaddr_analyze_svg", {"address": "0x1"}, "!dk uaddr_analyze_svg 0x1"),
            ("ustacks", {}, "!dk ustacks"),
            ("unloaded_pe", {}, "!dk unloaded_pe"),
            ("heap_ssum", {}, "!dk heap_ssum"),
            ("heap_bysize", {"size_hex": "0x80"}, "!dk heap_bysize 0x80"),
            ("heap_oversize", {"size_hex": "0x1000"}, "!dk heap_oversize 0x1000"),
        ],
    )
    @respx.mock
    def test_phase_b_command_is_correct(self, client, base_url, method, args, expected_sub):
        respx.post(f"{base_url}/api/command/execute").mock(
            return_value=httpx.Response(
                200, json={"schemaVersion": "1.0", "command": {"output": "ok"}}
            )
        )
        result = getattr(client, method)(**args)
        assert result["ok"] is True
        assert result["details"]["dk_command"] == expected_sub

    @respx.mock
    def test_modules_invalid_scope_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.modules(scope="garbage")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_sid_empty_address_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.sid("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_carve_strs_zero_length_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.carve_strs(address="0x1", length=0)
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_load_dml_empty_path_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.load_dml("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_mobj_empty_path_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.mobj("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    @respx.mock
    def test_call_empty_path_raises(self, client):
        with pytest.raises(DKBackendError) as exc_info:
            client.call("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


class TestErrorHandling:
    @respx.mock
    def test_timeout_raises_dk_timeout(self, client, base_url):
        import httpx as h

        def _timeout(request):
            raise h.TimeoutException("slow", request=request)

        respx.get(f"{base_url}/api/server/status").mock(side_effect=_timeout)
        with pytest.raises(DKBackendError) as exc_info:
            client.server_status()
        assert exc_info.value.error_code == "DK_TIMEOUT"

    @respx.mock
    def test_connection_error_raises_dk_backend_unavailable(self, client, base_url):
        import httpx as h

        def _conn_err(request):
            raise h.ConnectError("refused", request=request)

        respx.get(f"{base_url}/api/server/status").mock(side_effect=_conn_err)
        with pytest.raises(DKBackendError) as exc_info:
            client.server_status()
        assert exc_info.value.error_code == "DK_BACKEND_UNAVAILABLE"

    @respx.mock
    def test_404_raises_dk_route_error(self, client, base_url):
        respx.get(f"{base_url}/api/server/status").mock(
            return_value=httpx.Response(404, json={"error": "not found"})
        )
        with pytest.raises(DKBackendError) as exc_info:
            client.server_status()
        assert exc_info.value.error_code == "DK_ROUTE_ERROR"
        assert exc_info.value.status == 404

    def test_dk_backend_error_to_dict(self):
        e = DKBackendError("X", "msg", endpoint="/e", status=503)
        d = e.to_dict()
        assert d["ok"] is False
        assert d["error_code"] == "X"
        assert d["status"] == 503
        assert d["endpoint"] == "/e"


# ---------------------------------------------------------------------------
# discover_capabilities + get_capabilities
# ---------------------------------------------------------------------------


class TestCapabilities:
    @respx.mock
    def test_discover_capabilities_reachable(self, client, base_url):
        respx.get(f"{base_url}/").mock(
            return_value=httpx.Response(
                200,
                json={"schemaVersion": "1.0", "name": "dk", "phase": 2, "routes": []},
            )
        )
        result = client.discover_capabilities()
        assert result["backend_reachable"] is True
        assert result["base_url"] == base_url
        assert "dk_server_status" in result["declared_routes"]

    @respx.mock
    def test_discover_capabilities_unreachable(self, client, base_url):
        import httpx as h

        def _err(request):
            raise h.ConnectError("refused", request=request)

        respx.get(f"{base_url}/").mock(side_effect=_err)
        result = client.discover_capabilities()
        assert result["backend_reachable"] is False
        assert result["backend_probe_error"] is not None

    @respx.mock
    def test_get_capabilities_supported(self, client, base_url):
        respx.get(f"{base_url}/api/capabilities").mock(
            return_value=httpx.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "1",
                    "server": {
                        "schemaVersion": "1.0",
                        "name": "dk embedded server",
                        "phase": 2,
                        "uptimeMs": "1234",
                        "requestCount": "7",
                    },
                    "session": {
                        "isTTD": True,
                        "isUsermode": True,
                        "isKernelmode": False,
                        "isDump": False,
                        "isLive": False,
                        "isNT": True,
                        "pointerSize": 8,
                        "is64Bit": True,
                    },
                    "routes": [
                        "/api/registers",
                        "/api/function-calls",
                    ],
                },
            )
        )
        result = client.get_capabilities()
        assert result["ok"] is True
        assert result["data"]["capabilities_supported"] is True
        assert result["data"]["session"]["isTTD"] is True
        assert result["data"]["server"]["schemaVersion"] == "1.0"
        assert "version" not in result["data"]["server"]
        # routes is an ARRAY in the dk backend schema, not a map.
        assert result["data"]["routes"] == ["/api/registers", "/api/function-calls"]
        assert result["data"]["capabilities"] is None
        assert result["data"]["arch"]["pointerSize"] == 8
        assert "dk_ttd_seek" in result["data"]["advertised_tools"]
        assert "dk_server_status" in result["data"]["advertised_tools"]
        assert result["data"]["discovered_at"] is not None

    @respx.mock
    def test_get_capabilities_unsupported_graceful(self, client, base_url):
        # Old dk build returns 404
        respx.get(f"{base_url}/api/capabilities").mock(
            return_value=httpx.Response(404, json={"error": "not found"})
        )
        result = client.get_capabilities()
        assert result["ok"] is True
        assert result["data"]["capabilities_supported"] is False
        assert result["data"]["error"]["error_code"] == "DK_ROUTE_ERROR"
