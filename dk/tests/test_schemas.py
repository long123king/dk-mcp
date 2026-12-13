"""Tests for schemas.py — argument rendering and route/mode maps.

Covers:
  * to_query_params() for all v1/v1-second-wave/TTD arg dataclasses
  * to_windbg_command() for all Phase-A/B arg dataclasses
  * ROUTE_MAP / ROUTE_MODE / TOOL_MODE_REQUIREMENT consistency
  * compute_advertised_tools() for every mode combination
  * SuccessEnvelope / ErrorEnvelope shape
"""
from __future__ import annotations

import pytest

from dk.mcp.envelope import (
    DkCapabilities,
    ErrorEnvelope,
    SuccessEnvelope,
    normalize_error,
    normalize_success,
)
from dk.mcp.models import (
    # v1 core
    GetRegistersArgs,
    GetCallstackArgs,
    ExecuteCommandArgs,
    # second wave
    LifetimeEventsArgs,
    MemoryLayoutArgs,
    StringsArgs,
    PeArgs,
    PageArgs,
    PageRenderArgs,
    PageRenderCodeArgs,
    PageRenderDataArgs,
    PageSvgArgs,
    FunctionCallsArgs,
    ModelArgs,
    # TTD
    TtdRegistersAtArgs,
    TtdCallstackAtArgs,
    TtdPageAtArgs,
    TtdPageSvgAtArgs,
    TtdSeekArgs,
    # Phase A
    HelpArgs,
    ListProcessesArgs,
    DumpProcessArgs,
    PageTableArgs,
    ReadMemoryTypedArgs,
    UserRegistersArgs,
    VadArgs,
    BigPoolArgs,
    HandleTableArgs,
    KHandlesArgs,
    # Phase B
    DbgDataArgs,
    SidArgs,
    TokenArgs,
    PsFlagsArgs,
    ObjArgs,
    GObjArgs,
    ObjDirArgs,
    TypesArgs,
    ModulesArgs,
    LoadDmlArgs,
    ThreadsArgs,
    SizeArgs,
    VaRegionsArgs,
    PagesArgs,
    HoleArgs,
    PoolHdrArgs,
    PoolRangeArgs,
    PoolTrackArgs,
    PoolMetricsArgs,
    FreePoolArgs,
    ExMemArgs,
    CarveStrsArgs,
    CarveUStrsArgs,
    Page2SvgArgs,
    Pages2SvgArgs,
    SessionsArgs,
    SessionPoolArgs,
    ArgsArgs,
    LinkArgs,
    FlinkArgs,
    KAllArgs,
    PkAllArgs,
    PeGuidArgs,
    LsModelArgs,
    LsSessionsArgs,
    LsProcessesArgs,
    LsThreadsArgs,
    LsModulesArgs,
    LsHandlesArgs,
    PsTtdArgs,
    SessionTtdArgs,
    TtdCallsArgs,
    TtdVisInfoArgs,
    TtdMemAccessArgs,
    TtdMemUseArgs,
    CurContextArgs,
    MobjArgs,
    MobjAtArgs,
    CallArgs,
    CCallArgs,
    LdTtdArgs,
    LdTtdByRangeArgs,
    DumpTtdEventsArgs,
    DumpTtdEventsToCsvArgs,
    USearchAStrArgs,
    USearchUStrArgs,
    USearchBytesArgs,
    USearchAddrMaskArgs,
    USearchAddrArgs,
    UAddrRefDispArgs,
    UAddrRefByArgs,
    UAddrRefTreeArgs,
    UAddrAnalyzeArgs,
    UAddrAnalyze2Args,
    UAddrAnalyzeSvgArgs,
    UStacksArgs,
    UnloadedPeArgs,
    HeapSsumArgs,
    HeapBysizeArgs,
    HeapOversizeArgs,
    PeHdrArgs,
)
from dk.mcp.routes import (
    KERNEL_ONLY_TOOLS,
    ROUTE_MAP,
    ROUTE_MODE,
    TOOL_MODE_REQUIREMENT,
    TTD_ONLY_TOOLS,
    USER_ONLY_TOOLS,
    compute_advertised_tools,
)


# ---------------------------------------------------------------------------
# Route map consistency
# ---------------------------------------------------------------------------


class TestRouteMaps:
    def test_route_map_has_no_duplicate_routes(self):
        """Two tools sharing a route is fine, but each tool name must map uniquely."""
        assert len(ROUTE_MAP) == len(set(ROUTE_MAP)), "duplicate tool names in ROUTE_MAP"
        # Each value should be a string starting with /api/
        for tool, route in ROUTE_MAP.items():
            assert route.startswith("/api/"), f"{tool} -> {route} is not a /api/ path"

    def test_route_mode_covers_every_route_in_route_map(self):
        """Every route used in ROUTE_MAP must have a ROUTE_MODE entry."""
        for tool, route in ROUTE_MAP.items():
            assert route in ROUTE_MODE, (
                f"ROUTE_MODE is missing {route} (used by {tool})"
            )

    def test_tool_mode_requirement_includes_every_tool(self):
        assert set(TOOL_MODE_REQUIREMENT) == set(ROUTE_MAP), (
            "TOOL_MODE_REQUIREMENT drifted from ROUTE_MAP"
        )

    def test_route_mode_values_are_valid_tags(self):
        for route, tag in ROUTE_MODE.items():
            assert tag in {"ok", "ttd", "usermode", "kernelmode"}, (
                f"{route} has invalid mode tag: {tag}"
            )

    @pytest.mark.parametrize(
        "route",
        [
            "/api/page/render",
            "/api/page/render/code",
            "/api/page/render/data",
            "/api/model",
        ],
    )
    def test_new_render_and_model_routes_are_session_general(self, route):
        """Page rendering and the model browser work in any session."""
        assert route in ROUTE_MAP.values()
        assert ROUTE_MODE[route] == "ok"
        assert TOOL_MODE_REQUIREMENT[
            next(tool for tool, r in ROUTE_MAP.items() if r == route)
        ] == "ok"


# ---------------------------------------------------------------------------
# compute_advertised_tools
# ---------------------------------------------------------------------------


class TestComputeAdvertisedTools:
    def test_live_non_ttd_usermode(self):
        tools = compute_advertised_tools(
            is_ttd=False, is_usermode=True, is_kernelmode=False
        )
        # All ok + usermode tools, no ttd/kernelmode
        assert "dk_server_status" in tools
        assert "dk_environment" in tools
        assert "dk_get_registers" in tools
        assert "dk_strings" in tools  # usermode
        assert "dk_list_processes" not in tools  # kernelmode
        assert "dk_ttd_seek" not in tools  # ttd
        assert "dk_function_calls" not in tools  # ttd

    def test_ttd_usermode(self):
        tools = compute_advertised_tools(
            is_ttd=True, is_usermode=True, is_kernelmode=False
        )
        assert "dk_ttd_seek" in tools
        assert "dk_ttd_registers_at" in tools
        assert "dk_function_calls" in tools  # ttd
        assert "dk_strings" in tools  # usermode
        assert "dk_list_processes" not in tools  # kernelmode

    def test_kernelmode(self):
        tools = compute_advertised_tools(
            is_ttd=False, is_usermode=False, is_kernelmode=True
        )
        assert "dk_list_processes" in tools
        assert "dk_vad" in tools
        assert "dk_big_pool" in tools
        assert "dk_strings" not in tools  # usermode
        assert "dk_user_registers" not in tools  # usermode

    def test_all_off_yields_ok_only(self):
        tools = compute_advertised_tools(
            is_ttd=False, is_usermode=False, is_kernelmode=False
        )
        # Only "ok" tools
        for t in tools:
            assert TOOL_MODE_REQUIREMENT[t] == "ok", (
                f"{t} leaked into the all-off advertised set"
            )

    def test_no_tool_appears_twice(self):
        tools = compute_advertised_tools(
            is_ttd=True, is_usermode=True, is_kernelmode=True
        )
        assert len(tools) == len(set(tools))

    def test_full_session_advertises_every_tool(self):
        tools = compute_advertised_tools(
            is_ttd=True, is_usermode=True, is_kernelmode=True
        )
        assert set(tools) == set(ROUTE_MAP)


# ---------------------------------------------------------------------------
# TTD arg rendering
# ---------------------------------------------------------------------------


class TestTtdArgs:
    def test_registers_at_major_minor(self):
        args = TtdRegistersAtArgs(major=123, minor=456, thread_id="0x42")
        p = args.to_query_params()
        assert p == {"major": "123", "minor": "456", "thread_id": "0x42"}

    def test_registers_at_major_only(self):
        args = TtdRegistersAtArgs(major=123)
        p = args.to_query_params()
        assert p == {"major": "123"}

    def test_registers_at_time_ratio(self):
        args = TtdRegistersAtArgs(time_ratio=0.5)
        p = args.to_query_params()
        assert p == {"time": "0.500000"}

    def test_registers_at_major_wins_over_time(self):
        args = TtdRegistersAtArgs(major=1, minor=0, time_ratio=0.99)
        p = args.to_query_params()
        assert "major" in p
        assert "time" not in p

    def test_callstack_at_with_thread(self):
        args = TtdCallstackAtArgs(major=10, minor=20, thread_id="0xff")
        p = args.to_query_params()
        assert p["thread_id"] == "0xff"
        assert p["major"] == "10"

    def test_page_at_with_address(self):
        args = TtdPageAtArgs(
            address="0x7ff6abcd0000", major=5, minor=0, thread_id="0x1"
        )
        p = args.to_query_params()
        assert p["address"] == "0x7ff6abcd0000"
        assert p["major"] == "5"
        assert p["thread_id"] == "0x1"

    def test_seek_rewind(self):
        assert TtdSeekArgs(rewind=True).to_windbg_command() == "!tt 0:0"

    def test_seek_major_minor(self):
        assert TtdSeekArgs(major=42, minor=7).to_windbg_command() == "!tt 42:7"

    def test_seek_major_only(self):
        assert TtdSeekArgs(major=42).to_windbg_command() == "!tt 42:0"

    def test_seek_time_ratio(self):
        assert TtdSeekArgs(time_ratio=0.25).to_windbg_command() == "!tt -seek 0.250000"

    def test_seek_default_is_curpos(self):
        assert TtdSeekArgs().to_windbg_command() == "dx @$curpos"


# ---------------------------------------------------------------------------
# v1 / second-wave arg rendering
# ---------------------------------------------------------------------------


class TestV1Args:
    def test_registers_args(self):
        assert GetRegistersArgs(thread_id="0x1").to_query_params() == {
            "thread_id": "0x1"
        }

    def test_registers_args_no_thread(self):
        assert GetRegistersArgs().to_query_params() == {}

    def test_callstack_args(self):
        assert GetCallstackArgs(thread_id="0xff").to_query_params() == {
            "thread_id": "0xff"
        }

    def test_execute_command_args(self):
        assert ExecuteCommandArgs(command="k").to_query_params() == {"command": "k"}

    def test_strings_args_minimum(self):
        p = StringsArgs(text="hello").to_query_params()
        assert p == {"q": "hello", "limit": "100"}

    def test_strings_args_full(self):
        p = StringsArgs(
            text="needle", limit=50, range_start="0x1000", range_end="0x2000"
        ).to_query_params()
        assert p == {
            "q": "needle",
            "limit": "50",
            "start": "0x1000",
            "end": "0x2000",
        }

    def test_pe_args_image_base(self):
        assert PeArgs(image_base="0x7ff6abcd0000").to_query_params() == {
            "imageBase": "0x7ff6abcd0000"
        }

    def test_pe_args_falls_back_to_address(self):
        assert PeArgs(address="0x123").to_query_params() == {"address": "0x123"}

    def test_page_args(self):
        p = PageArgs(address="0x1", thread_id="0x2").to_query_params()
        assert p == {"address": "0x1", "thread_id": "0x2"}

    @pytest.mark.parametrize(
        "args_class",
        [PageRenderArgs, PageRenderCodeArgs, PageRenderDataArgs],
    )
    def test_page_render_args_match_page_args(self, args_class):
        # All three render variants read the same address/thread params
        # as /api/page.
        p = args_class(address="0x1", thread_id="0x2").to_query_params()
        assert p == {"address": "0x1", "thread_id": "0x2"}
        assert args_class().to_query_params() == {}

    def test_model_args_defaults(self):
        assert ModelArgs().to_query_params() == {
            "expr": "@$cursession",
            "depth": "2",
        }

    def test_model_args_depth_and_expr(self):
        p = ModelArgs(expr="@$curprocess.Threads", depth=4).to_query_params()
        assert p == {"expr": "@$curprocess.Threads", "depth": "4"}

    def test_model_args_invoke_with_args(self):
        p = ModelArgs(
            expr="@$curprocess.Modules[0].Name()",
            invoke=True,
            args=["true", '"abc"'],
        ).to_query_params()
        assert p["invoke"] == "1"
        assert p["args"] == 'true, "abc"'

    def test_model_args_no_invoke_omits_flag(self):
        p = ModelArgs().to_query_params()
        assert "invoke" not in p
        assert "args" not in p

    def test_function_calls_args(self):
        p = FunctionCallsArgs(target="NtCreateFile", limit=10).to_query_params()
        assert p == {"target": "NtCreateFile", "limit": "10"}

    def test_function_calls_args_fallback_to_query(self):
        p = FunctionCallsArgs(query="CreateFileW").to_query_params()
        assert p["target"] == "CreateFileW"

    def test_function_calls_args_fallback_to_name(self):
        p = FunctionCallsArgs(name="ReadFile").to_query_params()
        assert p["target"] == "ReadFile"


# ---------------------------------------------------------------------------
# Phase A & B arg rendering (sampled — every !dk subcommand)
# ---------------------------------------------------------------------------


class TestPhaseAArgs:
    def test_help_no_command(self):
        assert HelpArgs().to_windbg_command() == "!dk help"

    def test_help_with_command(self):
        assert HelpArgs(command="vad").to_windbg_command() == "!dk help vad"

    def test_list_processes(self):
        assert ListProcessesArgs().to_windbg_command() == "!dk pses"

    def test_dump_process_current(self):
        assert DumpProcessArgs().to_windbg_command() == "!dk process"

    def test_dump_process_with_address(self):
        assert DumpProcessArgs(address="0xffff").to_windbg_command() == "!dk process 0xffff"

    def test_page_table(self):
        assert PageTableArgs(address="0x7fff").to_windbg_command() == "!dk page 0x7fff"

    def test_read_memory_typed_qword(self):
        assert ReadMemoryTypedArgs(address="0x1", count=8).to_windbg_command() == (
            "!dk as_qword 0x1 8"
        )

    def test_read_memory_typed_byte(self):
        assert ReadMemoryTypedArgs(address="0x1", count=16, format="byte").to_windbg_command() == (
            "!dk as_mem 0x1 16"
        )

    def test_user_registers(self):
        assert UserRegistersArgs().to_windbg_command() == "!dk uregs"

    def test_vad(self):
        assert VadArgs(address="0xa").to_windbg_command() == "!dk vad 0xa"

    def test_big_pool(self):
        assert BigPoolArgs().to_windbg_command() == "!dk bigpool"

    def test_handle_table(self):
        assert HandleTableArgs(address="0xb").to_windbg_command() == (
            "!dk handle_table 0xb"
        )

    def test_khandles(self):
        assert KHandlesArgs().to_windbg_command() == "!dk khandles"


class TestPhaseBArgs:
    def test_dbgdata(self):
        assert DbgDataArgs().to_windbg_command() == "!dk dbgdata"

    def test_sid(self):
        assert SidArgs(address="0xabc").to_windbg_command() == "!dk sid 0xabc"

    def test_token_with_addr(self):
        assert TokenArgs(address="0xdef").to_windbg_command() == "!dk token 0xdef"

    def test_token_default(self):
        assert TokenArgs().to_windbg_command() == "!dk token"

    def test_ps_flags(self):
        assert PsFlagsArgs(address="0x1").to_windbg_command() == "!dk ps_flags 0x1"

    def test_obj(self):
        assert ObjArgs(address="0x2").to_windbg_command() == "!dk obj 0x2"

    def test_gobj(self):
        assert GObjArgs().to_windbg_command() == "!dk gobj"

    def test_obj_dir(self):
        assert ObjDirArgs(address="0x3").to_windbg_command() == "!dk obj_dir 0x3"

    def test_types(self):
        assert TypesArgs().to_windbg_command() == "!dk types"

    def test_modules_all(self):
        assert ModulesArgs(scope="all").to_windbg_command() == "!dk lm"

    def test_modules_user(self):
        assert ModulesArgs(scope="user").to_windbg_command() == "!dk lmu"

    def test_modules_kernel(self):
        assert ModulesArgs(scope="kernel").to_windbg_command() == "!dk lmk"

    def test_load_dml(self):
        assert LoadDmlArgs(path="C:/x.dml").to_windbg_command() == (
            "!dk load_dml C:/x.dml"
        )

    def test_threads(self):
        assert ThreadsArgs().to_windbg_command() == "!dk threads"

    def test_size(self):
        assert SizeArgs(value="0x1000").to_windbg_command() == "!dk size 0x1000"

    def test_va_regions(self):
        assert VaRegionsArgs().to_windbg_command() == "!dk va_regions"

    def test_pages(self):
        assert PagesArgs(address="0x10000").to_windbg_command() == (
            "!dk pages 0x10000"
        )

    def test_hole(self):
        assert HoleArgs(address="0x1").to_windbg_command() == "!dk hole 0x1"

    def test_poolhdr(self):
        assert PoolHdrArgs(address="0x2").to_windbg_command() == "!dk poolhdr 0x2"

    def test_poolrange(self):
        assert PoolRangeArgs().to_windbg_command() == "!dk poolrange"

    def test_pooltrack(self):
        assert PoolTrackArgs().to_windbg_command() == "!dk pooltrack"

    def test_poolmetrics(self):
        assert PoolMetricsArgs().to_windbg_command() == "!dk poolmetrics"

    def test_free_pool(self):
        assert FreePoolArgs(size_hex="0x100").to_windbg_command() == (
            "!dk free_pool 0x100"
        )

    def test_ex_mem(self):
        assert ExMemArgs(address="0x1").to_windbg_command() == "!dk ex_mem 0x1"

    def test_carve_strs(self):
        assert CarveStrsArgs(address="0x1", length=0x100).to_windbg_command() == (
            "!dk carve_strs 0x1 256"
        )

    def test_carve_ustrs(self):
        assert CarveUStrsArgs(address="0x1", length=0x100).to_windbg_command() == (
            "!dk carve_ustrs 0x1 256"
        )

    def test_page_2_svg(self):
        assert Page2SvgArgs(address="0x1", filename="out.svg").to_windbg_command() == (
            "!dk page_2_svg 0x1 out.svg"
        )

    def test_pages_2_svg(self):
        assert Pages2SvgArgs(
            address="0x1", count=4, filename="out.svg"
        ).to_windbg_command() == "!dk pages_2_svg 0x1 4 out.svg"

    def test_sessions(self):
        assert SessionsArgs().to_windbg_command() == "!dk sessions"

    def test_sessionpool(self):
        assert SessionPoolArgs().to_windbg_command() == "!dk sessionpool"

    def test_args(self):
        assert ArgsArgs().to_windbg_command() == "!dk args"

    def test_link(self):
        assert LinkArgs(address="0x1").to_windbg_command() == "!dk link 0x1"

    def test_flink(self):
        assert FlinkArgs(address="0x2").to_windbg_command() == "!dk flink 0x2"

    def test_kall(self):
        assert KAllArgs().to_windbg_command() == "!dk kall"

    def test_pkall(self):
        assert PkAllArgs().to_windbg_command() == "!dk pkall"

    def test_peguid(self):
        assert PeGuidArgs(address="0x3").to_windbg_command() == "!dk peguid 0x3"

    def test_pe_hdr(self):
        assert PeHdrArgs(address="0x4").to_windbg_command() == "!dk pe_hdr 0x4"

    def test_ls_model_default(self):
        assert LsModelArgs().to_windbg_command() == "!dk ls_model"

    def test_ls_model_with_root(self):
        assert LsModelArgs(root="Sessions").to_windbg_command() == (
            "!dk ls_model Sessions"
        )

    def test_ls_sessions(self):
        assert LsSessionsArgs().to_windbg_command() == "!dk ls_sessions"

    def test_ls_processes(self):
        assert LsProcessesArgs(session_id="0:0").to_windbg_command() == (
            "!dk ls_processes 0:0"
        )

    def test_ls_threads(self):
        assert LsThreadsArgs(session_id="0:0", process_id="0x1").to_windbg_command() == (
            "!dk ls_threads 0:0 0x1"
        )

    def test_ls_modules(self):
        assert LsModulesArgs(session_id="0:0", process_id="0x1").to_windbg_command() == (
            "!dk ls_modules 0:0 0x1"
        )

    def test_ls_handles(self):
        assert LsHandlesArgs(session_id="0:0", process_id="0x1").to_windbg_command() == (
            "!dk ls_handles 0:0 0x1"
        )

    def test_ps_ttd(self):
        assert PsTtdArgs().to_windbg_command() == "!dk ps_ttd"

    def test_session_ttd(self):
        assert SessionTtdArgs().to_windbg_command() == "!dk session_ttd"

    def test_ttd_calls(self):
        assert TtdCallsArgs().to_windbg_command() == "!dk ttd_calls"

    def test_ttd_vis_info(self):
        assert TtdVisInfoArgs().to_windbg_command() == "!dk ttd_vis_info"

    def test_ttd_mem_access(self):
        args = TtdMemAccessArgs(start_addr="0x1000", end_addr="0x2000")
        assert args.to_windbg_command() == "!dk ttd_mem_access 0 0x1000 0x2000 W"
        qp = args.to_query_params()
        assert qp["start_addr"] == "0x1000"
        assert qp["end_addr"] == "0x2000"
        assert qp["mode"] == "W"
        assert qp["maxResults"] == "500"
        assert qp["timeoutMs"] == "30000"

    def test_ttd_mem_use(self):
        assert TtdMemUseArgs().to_windbg_command() == "!dk ttd_mem_use"

    def test_cur_context(self):
        assert CurContextArgs().to_windbg_command() == "!dk cur_context"

    def test_mobj(self):
        assert MobjArgs(path="Sessions").to_windbg_command() == "!dk mobj Sessions"

    def test_mobj_at(self):
        assert MobjAtArgs(path="Sessions", idx=2).to_windbg_command() == (
            "!dk mobj_at Sessions 2"
        )

    def test_call(self):
        assert CallArgs(path="Sessions.Settings").to_windbg_command() == (
            "!dk call Sessions.Settings"
        )

    def test_ccall(self):
        assert CCallArgs(path="X", context="Y").to_windbg_command() == (
            "!dk ccall X Y"
        )

    def test_ldttd(self):
        assert LdTtdArgs().to_windbg_command() == "!dk ldttd"

    def test_ldttd_by_range(self):
        assert LdTtdByRangeArgs(start="0:0", stop="1:0").to_windbg_command() == (
            "!dk ldttd_by_range 0:0 1:0"
        )

    def test_dump_ttd_events(self):
        assert DumpTtdEventsArgs().to_windbg_command() == "!dk dump_ttd_events"

    def test_dump_ttd_events_to_csv(self):
        assert DumpTtdEventsToCsvArgs(filename="out.csv").to_windbg_command() == (
            "!dk dump_ttd_events_to_csv out.csv"
        )

    def test_usearch_astr(self):
        assert USearchAStrArgs(text="hello").to_windbg_command() == (
            "!dk usearch_astr hello"
        )

    def test_usearch_ustr(self):
        assert USearchUStrArgs(text="world").to_windbg_command() == (
            "!dk usearch_ustr world"
        )

    def test_usearch_bytes(self):
        assert USearchBytesArgs(bytes_hex="90 90 90").to_windbg_command() == (
            "!dk usearch_bytes 90 90 90"
        )

    def test_usearch_addr_mask(self):
        assert USearchAddrMaskArgs(
            bytes_hex="DE AD", mask_hex="FF 00"
        ).to_windbg_command() == "!dk usearch_addr_mask DE AD FF 00"

    def test_usearch_addr(self):
        assert USearchAddrArgs(address="0x1").to_windbg_command() == (
            "!dk usearch_addr 0x1"
        )

    def test_uaddr_ref_disp(self):
        assert UAddrRefDispArgs(address="0x1").to_windbg_command() == (
            "!dk uaddr_ref_disp 0x1"
        )

    def test_uaddr_ref_by(self):
        assert UAddrRefByArgs(address="0x1").to_windbg_command() == (
            "!dk uaddr_ref_by 0x1"
        )

    def test_uaddr_ref_tree(self):
        assert UAddrRefTreeArgs(address="0x1").to_windbg_command() == (
            "!dk uaddr_ref_tree 0x1"
        )

    def test_uaddr_analyze(self):
        assert UAddrAnalyzeArgs(address="0x1").to_windbg_command() == (
            "!dk uaddr_analyze 0x1"
        )

    def test_uaddr_analyze2(self):
        assert UAddrAnalyze2Args(address="0x1").to_windbg_command() == (
            "!dk uaddr_analyze2 0x1"
        )

    def test_uaddr_analyze_svg(self):
        assert UAddrAnalyzeSvgArgs(address="0x1").to_windbg_command() == (
            "!dk uaddr_analyze_svg 0x1"
        )

    def test_ustacks(self):
        assert UStacksArgs().to_windbg_command() == "!dk ustacks"

    def test_unloaded_pe(self):
        assert UnloadedPeArgs().to_windbg_command() == "!dk unloaded_pe"

    def test_heap_ssum(self):
        assert HeapSsumArgs().to_windbg_command() == "!dk heap_ssum"

    def test_heap_bysize(self):
        assert HeapBysizeArgs(size_hex="0x80").to_windbg_command() == (
            "!dk heap_bysize 0x80"
        )

    def test_heap_oversize(self):
        assert HeapOversizeArgs(size_hex="0x1000").to_windbg_command() == (
            "!dk heap_oversize 0x1000"
        )


# ---------------------------------------------------------------------------
# Envelope shape
# ---------------------------------------------------------------------------


class TestEnvelopes:
    def test_success_envelope(self):
        env = SuccessEnvelope(data={"foo": 1}, endpoint="/api/x")
        d = env.to_dict()
        assert d["ok"] is True
        assert d["source"] == "dk"
        assert d["data"] == {"foo": 1}
        assert d["endpoint"] == "/api/x"

    def test_success_envelope_skips_empty_details(self):
        env = SuccessEnvelope(data=42, endpoint="/x", details={})
        d = env.to_dict()
        assert "details" not in d

    def test_error_envelope(self):
        env = ErrorEnvelope(
            error_code="DK_TIMEOUT",
            message="timed out",
            endpoint="/x",
            status=504,
        )
        d = env.to_dict()
        assert d["ok"] is False
        assert d["error_code"] == "DK_TIMEOUT"
        assert d["status"] == 504

    def test_error_envelope_omits_none_endpoint(self):
        env = ErrorEnvelope(error_code="X", message="y")
        d = env.to_dict()
        assert "endpoint" not in d
        assert "status" not in d

    def test_normalize_success_helper(self):
        d = normalize_success({"a": 1}, endpoint="/e")
        assert d["ok"] is True
        assert d["data"] == {"a": 1}

    def test_normalize_error_helper(self):
        d = normalize_error("DK_BAD", "bad", endpoint="/e", status=400)
        assert d["ok"] is False
        assert d["error_code"] == "DK_BAD"
        assert d["status"] == 400


# ---------------------------------------------------------------------------
# DkCapabilities
# ---------------------------------------------------------------------------


class TestDkCapabilities:
    def test_default_to_dict(self):
        c = DkCapabilities(base_url="http://x", declared_routes=ROUTE_MAP.copy())
        d = c.to_dict()
        assert d["base_url"] == "http://x"
        assert d["supports"]["ttd"] is True
        # All route keys are in declared_routes
        assert set(d["declared_routes"]) == set(ROUTE_MAP)

    def test_runtime_fields_default_to_none(self):
        c = DkCapabilities(base_url="http://x", declared_routes={})
        d = c.to_dict()
        assert d["is_ttd"] is None
        assert d["is_usermode"] is None
        assert d["is_kernelmode"] is None
        assert d["route_status"] is None
        assert d["advertised_tools"] is None
        assert d["discovered_at"] is None
