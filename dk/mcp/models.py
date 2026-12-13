from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dk.mcp.routes import DEFAULT_MAX_FRAMES


# ---------------------------------------------------------------------------
# v1 core argument models
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class GetRegistersArgs:
    # NOTE: the dk backend does NOT support per-register filtering.
    # It accepts only thread_id (or threadId). The `registers` field
    # is accepted by this wrapper for API symmetry but is a no-op server-side.
    registers: list[str] | None = None
    thread_id: str | None = None

    def to_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self.thread_id:
            params["thread_id"] = self.thread_id
        return params


@dataclass(slots=True)
class GetCallstackArgs:
    # NOTE: the dk backend does NOT support max_frames or include_symbols.
    # All available frames are always returned with symbol information.
    # These fields are accepted by this wrapper for API symmetry but are
    # ignored server-side.
    thread_id: str | None = None
    max_frames: int = DEFAULT_MAX_FRAMES
    include_symbols: bool = True

    def to_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self.thread_id:
            params["thread_id"] = self.thread_id
        return params


@dataclass(slots=True)
class ExecuteCommandArgs:
    """Legacy GET-form schema for /api/command/execute.

    The Python wrapper now sends POST + JSON body for this route when
    DK_PREFER_POST is enabled (default), but this dataclass is kept so
    callers that still need a query-string rendering can use it.
    """
    command: str

    def to_query_params(self) -> dict[str, Any]:
        return {"command": self.command}


# ---------------------------------------------------------------------------
# Second-wave argument models — validated against dk_server.cpp handlers
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class LifetimeEventsArgs:
    # No parameters; route takes none.
    def to_query_params(self) -> dict[str, Any]:
        return {}


@dataclass(slots=True)
class MemoryLayoutArgs:
    # No parameters; route takes none.
    def to_query_params(self) -> dict[str, Any]:
        return {}


@dataclass(slots=True)
class StringsArgs:
    # Backend param: 'q' (required), 'limit', 'start'/'rangeStart', 'end'/'rangeEnd'
    text: str
    limit: int = 100
    range_start: str | None = None
    range_end: str | None = None

    def to_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {"q": self.text, "limit": str(self.limit)}
        if self.range_start:
            params["start"] = self.range_start
        if self.range_end:
            params["end"] = self.range_end
        return params


@dataclass(slots=True)
class PeArgs:
    # Backend param: 'imageBase' or 'address' (image base address)
    image_base: str | None = None
    address: str | None = None

    def to_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self.image_base:
            params["imageBase"] = self.image_base
        elif self.address:
            params["address"] = self.address
        return params


@dataclass(slots=True)
class PageArgs:
    # Backend params: 'thread_id'/'threadId', 'address'/'addr'/'va'/'page_base'/'page'
    address: str | None = None
    thread_id: str | None = None

    def to_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self.address:
            params["address"] = self.address
        if self.thread_id:
            params["thread_id"] = self.thread_id
        return params


@dataclass(slots=True)
class PageSvgArgs(PageArgs):
    # Same params as Page; handled identically by the backend.
    pass


@dataclass(slots=True)
class PageRenderArgs(PageArgs):
    """Args for /api/page/render (kind 0).

    The handler reads the same address aliases as /api/page
    ('address'/'addr'/'va'/'page_base'/'page') and thread
    ('thread_id'/'threadId'). With no address it falls back to the
    current thread's RSP page.
    """

    pass


@dataclass(slots=True)
class PageRenderCodeArgs(PageArgs):
    """Args for /api/page/render/code (kind 1).

    Code-page variant: disassembly only, no pointer annotations.
    Same query params as /api/page/render.
    """

    pass


@dataclass(slots=True)
class PageRenderDataArgs(PageArgs):
    """Args for /api/page/render/data (kind 2).

    Data-page variant: pointer annotations only, no disassembly.
    Same query params as /api/page/render.
    """

    pass


@dataclass(slots=True)
class ModelArgs:
    """Args for /api/model (WinDbg data-model browser).

    Backend params:
      - 'expr'/'expression'/'path'/'query' (default "@$cursession")
      - 'depth'/'r' (default 2, clamped to 8 server-side)
      - 'invoke' (bool; invoke the resolved method path)
      - 'args' (comma-separated argument list for the invoked method;
        the backend splits on commas outside quotes)
    """

    expr: str = "@$cursession"
    depth: int = 2
    invoke: bool = False
    args: list[str] | None = None

    def to_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {"expr": self.expr, "depth": str(self.depth)}
        if self.invoke:
            params["invoke"] = "1"
        if self.args:
            params["args"] = ", ".join(self.args)
        return params


@dataclass(slots=True)
class FunctionCallsArgs:
    # Backend param: 'target'/'query'/'name' (required), 'limit'
    target: str | None = None
    query: str | None = None
    name: str | None = None
    limit: int = 200

    def to_query_params(self) -> dict[str, Any]:
        # Prefer the first non-empty of target/query/name (backend priority order)
        value = self.target or self.query or self.name or ""
        params: dict[str, Any] = {"target": value, "limit": str(self.limit)}
        return params


# ---------------------------------------------------------------------------
# TTD-specific argument models — wrap existing position-aware routes
# (registers/callstack/page already accept major+minor+thread_id)
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class TtdPositionArgs:
    """Base args for any TTD position-aware query.

    The dk backend's SeekToQueryPosition() reads `major` and `minor`
    (or `time` as a 0.0–1.0 ratio) and seeks the debugger there
    before executing the route handler. The position is restored on
    return — this is a transient seek, not a permanent move.
    """
    major: int | None = None
    minor: int | None = None
    time_ratio: float | None = None
    thread_id: str | None = None

    def to_query_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if self.thread_id:
            params["thread_id"] = self.thread_id
        if self.major is not None:
            params["major"] = str(self.major)
            if self.minor is not None:
                params["minor"] = str(self.minor)
        elif self.time_ratio is not None:
            params["time"] = f"{self.time_ratio:.6f}"
        return params


@dataclass(slots=True)
class TtdRegistersAtArgs(TtdPositionArgs):
    pass


@dataclass(slots=True)
class TtdCallstackAtArgs(TtdPositionArgs):
    pass


@dataclass(slots=True)
class TtdPageAtArgs(TtdPositionArgs):
    address: str | None = None

    def to_query_params(self) -> dict[str, Any]:
        # NOTE: cannot use super() with @dataclass(slots=True); call the
        # parent method directly.  This is a known Python 3.10+ limitation.
        params = TtdPositionArgs.to_query_params(self)
        if self.address:
            params["address"] = self.address
        return params


@dataclass(slots=True)
class TtdPageSvgAtArgs(TtdPageAtArgs):
    pass


@dataclass(slots=True)
class TtdSeekArgs:
    """Args for a persistent TTD cursor move.

    TTD-aware WinDbg commands: !tt 0:0 (rewind), dx @$curpos,
    !tt <major>:<minor>, !tt -seek <time-ratio>.
    The Python wrapper uses `dx @$curpos.IQ` to capture the new
    cursor position after the seek.
    """
    major: int | None = None
    minor: int | None = None
    time_ratio: float | None = None
    rewind: bool = False

    def to_windbg_command(self) -> str:
        if self.rewind:
            return "!tt 0:0"
        if self.major is not None:
            if self.minor is not None:
                return f"!tt {int(self.major)}:{int(self.minor)}"
            return f"!tt {int(self.major)}:0"
        if self.time_ratio is not None:
            return f"!tt -seek {self.time_ratio:.6f}"
        return "dx @$curpos"


# ---------------------------------------------------------------------------
# Phase-A dedicated command wrappers (no C++ changes required — these
# wrap `!dk <sub>` through /api/command/execute)
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class HelpArgs:
    command: str | None = None  # subcommand to get help for; None = full help

    def to_windbg_command(self) -> str:
        return f"!dk help {self.command}" if self.command else "!dk help"


@dataclass(slots=True)
class ListProcessesArgs:
    def to_windbg_command(self) -> str:
        return "!dk pses"


@dataclass(slots=True)
class DumpProcessArgs:
    address: str | None = None  # EPROCESS address; None = current

    def to_windbg_command(self) -> str:
        return f"!dk process {self.address}" if self.address else "!dk process"


@dataclass(slots=True)
class PageTableArgs:
    address: str  # virtual address

    def to_windbg_command(self) -> str:
        return f"!dk page {self.address}"


@dataclass(slots=True)
class ReadMemoryTypedArgs:
    address: str
    count: int = 16
    format: str = "qword"  # "qword" or "byte"

    def to_windbg_command(self) -> str:
        sub = "as_qword" if self.format == "qword" else "as_mem"
        return f"!dk {sub} {self.address} {self.count}"


@dataclass(slots=True)
class UserRegistersArgs:
    def to_windbg_command(self) -> str:
        return "!dk uregs"


@dataclass(slots=True)
class VadArgs:
    address: str  # MMVAD address

    def to_windbg_command(self) -> str:
        return f"!dk vad {self.address}"


@dataclass(slots=True)
class BigPoolArgs:
    def to_windbg_command(self) -> str:
        return "!dk bigpool"


@dataclass(slots=True)
class HandleTableArgs:
    address: str  # handle table address

    def to_windbg_command(self) -> str:
        return f"!dk handle_table {self.address}"


@dataclass(slots=True)
class KHandlesArgs:
    def to_windbg_command(self) -> str:
        return "!dk khandles"


# ---------------------------------------------------------------------------
# Phase-B argument models
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class DbgDataArgs:
    def to_windbg_command(self) -> str:
        return "!dk dbgdata"


@dataclass(slots=True)
class SidArgs:
    address: str  # SID address

    def to_windbg_command(self) -> str:
        return f"!dk sid {self.address}"


@dataclass(slots=True)
class TokenArgs:
    address: str | None = None  # token address; None = current

    def to_windbg_command(self) -> str:
        return f"!dk token {self.address}" if self.address else "!dk token"


@dataclass(slots=True)
class PsFlagsArgs:
    address: str  # EPROCESS address

    def to_windbg_command(self) -> str:
        return f"!dk ps_flags {self.address}"


@dataclass(slots=True)
class ObjArgs:
    address: str  # object address

    def to_windbg_command(self) -> str:
        return f"!dk obj {self.address}"


@dataclass(slots=True)
class GObjArgs:
    def to_windbg_command(self) -> str:
        return "!dk gobj"


@dataclass(slots=True)
class ObjDirArgs:
    address: str  # directory object address

    def to_windbg_command(self) -> str:
        return f"!dk obj_dir {self.address}"


@dataclass(slots=True)
class TypesArgs:
    def to_windbg_command(self) -> str:
        return "!dk types"


@dataclass(slots=True)
class ModulesArgs:
    scope: str = "all"  # "all" | "user" | "kernel"

    def to_windbg_command(self) -> str:
        scope_map = {"all": "lm", "user": "lmu", "kernel": "lmk"}
        return f"!dk {scope_map.get(self.scope, 'lm')}"


@dataclass(slots=True)
class LoadDmlArgs:
    path: str  # DML file path

    def to_windbg_command(self) -> str:
        return f"!dk load_dml {self.path}"


@dataclass(slots=True)
class ThreadsArgs:
    def to_windbg_command(self) -> str:
        return "!dk threads"


@dataclass(slots=True)
class SizeArgs:
    value: str  # numeric or hex string

    def to_windbg_command(self) -> str:
        return f"!dk size {self.value}"


@dataclass(slots=True)
class VaRegionsArgs:
    def to_windbg_command(self) -> str:
        return "!dk va_regions"


@dataclass(slots=True)
class PagesArgs:
    address: str  # start virtual address

    def to_windbg_command(self) -> str:
        return f"!dk pages {self.address}"


@dataclass(slots=True)
class HoleArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk hole {self.address}"


@dataclass(slots=True)
class PoolHdrArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk poolhdr {self.address}"


@dataclass(slots=True)
class PoolRangeArgs:
    def to_windbg_command(self) -> str:
        return "!dk poolrange"


@dataclass(slots=True)
class PoolTrackArgs:
    def to_windbg_command(self) -> str:
        return "!dk pooltrack"


@dataclass(slots=True)
class PoolMetricsArgs:
    def to_windbg_command(self) -> str:
        return "!dk poolmetrics"


@dataclass(slots=True)
class FreePoolArgs:
    size_hex: str  # size in hex

    def to_windbg_command(self) -> str:
        return f"!dk free_pool {self.size_hex}"


@dataclass(slots=True)
class ExMemArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk ex_mem {self.address}"


@dataclass(slots=True)
class CarveStrsArgs:
    address: str
    length: int

    def to_windbg_command(self) -> str:
        return f"!dk carve_strs {self.address} {self.length}"


@dataclass(slots=True)
class CarveUStrsArgs:
    address: str
    length: int

    def to_windbg_command(self) -> str:
        return f"!dk carve_ustrs {self.address} {self.length}"


@dataclass(slots=True)
class Page2SvgArgs:
    address: str
    filename: str

    def to_windbg_command(self) -> str:
        return f"!dk page_2_svg {self.address} {self.filename}"


@dataclass(slots=True)
class Pages2SvgArgs:
    address: str
    count: int
    filename: str

    def to_windbg_command(self) -> str:
        return f"!dk pages_2_svg {self.address} {self.count} {self.filename}"


@dataclass(slots=True)
class SessionsArgs:
    def to_windbg_command(self) -> str:
        return "!dk sessions"


@dataclass(slots=True)
class SessionPoolArgs:
    def to_windbg_command(self) -> str:
        return "!dk sessionpool"


@dataclass(slots=True)
class ArgsArgs:
    def to_windbg_command(self) -> str:
        return "!dk args"


@dataclass(slots=True)
class LinkArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk link {self.address}"


@dataclass(slots=True)
class FlinkArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk flink {self.address}"


@dataclass(slots=True)
class KAllArgs:
    def to_windbg_command(self) -> str:
        return "!dk kall"


@dataclass(slots=True)
class PkAllArgs:
    def to_windbg_command(self) -> str:
        return "!dk pkall"


@dataclass(slots=True)
class PeGuidArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk peguid {self.address}"


@dataclass(slots=True)
class LsModelArgs:
    root: str | None = None  # root model object path; None = default

    def to_windbg_command(self) -> str:
        return f"!dk ls_model {self.root}" if self.root else "!dk ls_model"


@dataclass(slots=True)
class LsSessionsArgs:
    def to_windbg_command(self) -> str:
        return "!dk ls_sessions"


@dataclass(slots=True)
class LsProcessesArgs:
    session_id: str  # session id

    def to_windbg_command(self) -> str:
        return f"!dk ls_processes {self.session_id}"


@dataclass(slots=True)
class LsThreadsArgs:
    session_id: str
    process_id: str

    def to_windbg_command(self) -> str:
        return f"!dk ls_threads {self.session_id} {self.process_id}"


@dataclass(slots=True)
class LsModulesArgs:
    session_id: str
    process_id: str

    def to_windbg_command(self) -> str:
        return f"!dk ls_modules {self.session_id} {self.process_id}"


@dataclass(slots=True)
class LsHandlesArgs:
    session_id: str
    process_id: str

    def to_windbg_command(self) -> str:
        return f"!dk ls_handles {self.session_id} {self.process_id}"


@dataclass(slots=True)
class PsTtdArgs:
    def to_windbg_command(self) -> str:
        return "!dk ps_ttd"


@dataclass(slots=True)
class SessionTtdArgs:
    def to_windbg_command(self) -> str:
        return "!dk session_ttd"


@dataclass(slots=True)
class TtdCallsArgs:
    def to_windbg_command(self) -> str:
        return "!dk ttd_calls"


@dataclass(slots=True)
class TtdVisInfoArgs:
    def to_windbg_command(self) -> str:
        return "!dk ttd_vis_info"


@dataclass(slots=True)
class TtdMemAccessArgs:
    start_addr: str   # hex address (e.g. "0x7ff700000000")
    end_addr: str     # hex address
    mode: str = "W"   # R/W/E/C/RW
    max_results: int = 500
    timeout_ms: int = 30000
    time_start_major: int | None = None
    time_start_minor: int | None = None
    time_end_major: int | None = None
    time_end_minor: int | None = None
    time_start_pct: float | None = None   # 0.0-100.0, alternative to major:minor
    time_end_pct: float | None = None     # 0.0-100.0, alternative to major:minor

    def to_query_params(self) -> dict[str, str]:
        params = {
            "start_addr": self.start_addr,
            "end_addr": self.end_addr,
            "mode": self.mode,
            "maxResults": str(self.max_results),
            "timeoutMs": str(self.timeout_ms),
        }
        if self.time_start_major is not None:
            params["timeStartMajor"] = str(self.time_start_major)
        if self.time_start_minor is not None:
            params["timeStartMinor"] = str(self.time_start_minor)
        if self.time_end_major is not None:
            params["timeEndMajor"] = str(self.time_end_major)
        if self.time_end_minor is not None:
            params["timeEndMinor"] = str(self.time_end_minor)
        if self.time_start_pct is not None:
            params["timeStartPct"] = str(self.time_start_pct)
        if self.time_end_pct is not None:
            params["timeEndPct"] = str(self.time_end_pct)
        return params

    # Fallback for legacy command-execute path
    def to_windbg_command(self) -> str:
        return f"!dk ttd_mem_access 0 {self.start_addr} {self.end_addr} {self.mode}"


@dataclass(slots=True)
class TtdMemUseArgs:
    def to_windbg_command(self) -> str:
        return "!dk ttd_mem_use"


@dataclass(slots=True)
class CurContextArgs:
    def to_windbg_command(self) -> str:
        return "!dk cur_context"


@dataclass(slots=True)
class MobjArgs:
    path: str  # model object path

    def to_windbg_command(self) -> str:
        return f"!dk mobj {self.path}"


@dataclass(slots=True)
class MobjAtArgs:
    path: str
    idx: int

    def to_windbg_command(self) -> str:
        return f"!dk mobj_at {self.path} {self.idx}"


@dataclass(slots=True)
class CallArgs:
    path: str

    def to_windbg_command(self) -> str:
        return f"!dk call {self.path}"


@dataclass(slots=True)
class CCallArgs:
    path: str
    context: str

    def to_windbg_command(self) -> str:
        return f"!dk ccall {self.path} {self.context}"


@dataclass(slots=True)
class LdTtdArgs:
    def to_windbg_command(self) -> str:
        return "!dk ldttd"


@dataclass(slots=True)
class LdTtdByRangeArgs:
    start: str
    stop: str

    def to_windbg_command(self) -> str:
        return f"!dk ldttd_by_range {self.start} {self.stop}"


@dataclass(slots=True)
class DumpTtdEventsArgs:
    def to_windbg_command(self) -> str:
        return "!dk dump_ttd_events"


@dataclass(slots=True)
class DumpTtdEventsToCsvArgs:
    filename: str

    def to_windbg_command(self) -> str:
        return f"!dk dump_ttd_events_to_csv {self.filename}"


@dataclass(slots=True)
class USearchAStrArgs:
    text: str

    def to_windbg_command(self) -> str:
        return f"!dk usearch_astr {self.text}"


@dataclass(slots=True)
class USearchUStrArgs:
    text: str

    def to_windbg_command(self) -> str:
        return f"!dk usearch_ustr {self.text}"


@dataclass(slots=True)
class USearchBytesArgs:
    bytes_hex: str  # hex bytes

    def to_windbg_command(self) -> str:
        return f"!dk usearch_bytes {self.bytes_hex}"


@dataclass(slots=True)
class USearchAddrMaskArgs:
    bytes_hex: str
    mask_hex: str

    def to_windbg_command(self) -> str:
        return f"!dk usearch_addr_mask {self.bytes_hex} {self.mask_hex}"


@dataclass(slots=True)
class USearchAddrArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk usearch_addr {self.address}"


@dataclass(slots=True)
class UAddrRefDispArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk uaddr_ref_disp {self.address}"


@dataclass(slots=True)
class UAddrRefByArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk uaddr_ref_by {self.address}"


@dataclass(slots=True)
class UAddrRefTreeArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk uaddr_ref_tree {self.address}"


@dataclass(slots=True)
class UAddrAnalyzeArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk uaddr_analyze {self.address}"


@dataclass(slots=True)
class UAddrAnalyze2Args:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk uaddr_analyze2 {self.address}"


@dataclass(slots=True)
class UAddrAnalyzeSvgArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk uaddr_analyze_svg {self.address}"


@dataclass(slots=True)
class UStacksArgs:
    def to_windbg_command(self) -> str:
        return "!dk ustacks"


@dataclass(slots=True)
class UnloadedPeArgs:
    def to_windbg_command(self) -> str:
        return "!dk unloaded_pe"


@dataclass(slots=True)
class HeapSsumArgs:
    def to_windbg_command(self) -> str:
        return "!dk heap_ssum"


@dataclass(slots=True)
class HeapBysizeArgs:
    size_hex: str

    def to_windbg_command(self) -> str:
        return f"!dk heap_bysize {self.size_hex}"


@dataclass(slots=True)
class HeapOversizeArgs:
    size_hex: str

    def to_windbg_command(self) -> str:
        return f"!dk heap_oversize {self.size_hex}"


@dataclass(slots=True)
class PeHdrArgs:
    address: str

    def to_windbg_command(self) -> str:
        return f"!dk pe_hdr {self.address}"
