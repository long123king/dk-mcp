from __future__ import annotations

import dataclasses
from dataclasses import dataclass, fields, is_dataclass
from typing import Any
from urllib.parse import urljoin

import httpx

from dk.mcp.envelope import (
    DkCapabilities,
    normalize_error,
    normalize_success,
)
from dk.mcp.models import (
    ArgsArgs,
    BigPoolArgs,
    CallArgs,
    CCallArgs,
    CarveStrsArgs,
    CarveUStrsArgs,
    CurContextArgs,
    DbgDataArgs,
    DumpProcessArgs,
    DumpTtdEventsArgs,
    DumpTtdEventsToCsvArgs,
    ExMemArgs,
    FlinkArgs,
    FreePoolArgs,
    FunctionCallsArgs,
    GetCallstackArgs,
    GetRegistersArgs,
    GObjArgs,
    HandleTableArgs,
    HeapBysizeArgs,
    HeapOversizeArgs,
    HeapSsumArgs,
    HelpArgs,
    HoleArgs,
    KAllArgs,
    KHandlesArgs,
    LdTtdArgs,
    LdTtdByRangeArgs,
    LifetimeEventsArgs,
    LinkArgs,
    ListProcessesArgs,
    LoadDmlArgs,
    LsHandlesArgs,
    LsModelArgs,
    LsModulesArgs,
    LsProcessesArgs,
    LsSessionsArgs,
    LsThreadsArgs,
    MemoryLayoutArgs,
    MobjArgs,
    MobjAtArgs,
    ModelArgs,
    ModulesArgs,
    ObjArgs,
    ObjDirArgs,
    Page2SvgArgs,
    PageArgs,
    PageRenderArgs,
    PageRenderCodeArgs,
    PageRenderDataArgs,
    PageSvgArgs,
    Pages2SvgArgs,
    PagesArgs,
    PageTableArgs,
    PeArgs,
    PeGuidArgs,
    PeHdrArgs,
    PkAllArgs,
    PoolHdrArgs,
    PoolMetricsArgs,
    PoolRangeArgs,
    PoolTrackArgs,
    PsFlagsArgs,
    PsTtdArgs,
    ReadMemoryTypedArgs,
    SessionPoolArgs,
    SessionsArgs,
    SessionTtdArgs,
    SidArgs,
    SizeArgs,
    StringsArgs,
    ThreadsArgs,
    TokenArgs,
    TtdCallstackAtArgs,
    TtdCallsArgs,
    TtdMemAccessArgs,
    TtdMemUseArgs,
    TtdPageAtArgs,
    TtdPageSvgAtArgs,
    TtdRegistersAtArgs,
    TtdSeekArgs,
    TtdVisInfoArgs,
    TypesArgs,
    UAddrAnalyze2Args,
    UAddrAnalyzeArgs,
    UAddrAnalyzeSvgArgs,
    UAddrRefByArgs,
    UAddrRefDispArgs,
    UAddrRefTreeArgs,
    UnloadedPeArgs,
    UserRegistersArgs,
    USearchAddrArgs,
    USearchAddrMaskArgs,
    USearchAStrArgs,
    USearchBytesArgs,
    USearchUStrArgs,
    UStacksArgs,
    VadArgs,
    VaRegionsArgs,
)
from dk.mcp.routes import (
    DEFAULT_BASE_URL,
    DEFAULT_TIMEOUT_SECS,
    ROUTE_MAP,
)


def _extract_pointer_size(
    data: dict[str, Any], session: dict[str, Any]
) -> int | None:
    """Best-effort detection of the target's pointer size from a dk capabilities payload.

    Checks (in order):
      1. `data["pointerSize"]` (top-level int)
      2. `data["arch"]["pointerSize"]`
      3. `session["pointerSize"]`
      4. `session["is64Bit"]` (bool, True → 8, False → 4)
      5. `session["dumpArch"]` ("x64"/"amd64"/"arm64" → 8, "x86"/"arm" → 4)

    Returns 4 or 8, or None if nothing usable was found. Callers that need
    a usable value should fall back to 8 (x64) when None is returned.
    """
    # 1. top-level pointerSize
    val = data.get("pointerSize") if isinstance(data, dict) else None
    if isinstance(val, int) and val in (4, 8):
        return val
    # 2. nested arch.pointerSize
    arch = data.get("arch") if isinstance(data, dict) else None
    if isinstance(arch, dict):
        val = arch.get("pointerSize")
        if isinstance(val, int) and val in (4, 8):
            return val
    # 3. session.pointerSize
    val = session.get("pointerSize")
    if isinstance(val, int) and val in (4, 8):
        return val
    # 4. session.is64Bit
    is64 = session.get("is64Bit")
    if isinstance(is64, bool):
        return 8 if is64 else 4
    # 5. session.dumpArch
    dump_arch = session.get("dumpArch")
    if isinstance(dump_arch, str):
        lower = dump_arch.lower()
        if lower in ("x64", "amd64", "arm64", "aarch64"):
            return 8
        if lower in ("x86", "i386", "i686", "arm"):
            return 4
    return None


def _parse_address(value: str) -> int | None:
    """Parse a hex address string into an int, or None if not parseable.

    Accepts: "0x1234", "1234", "0X1234", with or without the 0x prefix.
    Returns None for empty strings and unparseable values so callers can
    let the backend decide what to do.
    """
    if not value or not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    try:
        if s.lower().startswith("0x"):
            return int(s, 16)
        return int(s, 16)
    except ValueError:
        return None


def validate_address_param(
    name: str,
    value: str | None,
    pointer_size: int | None = None,
) -> None:
    """Raise DK_BAD_ARGUMENT if `value` doesn't fit the target's pointer size.

    Args:
        name: parameter name (used in the error message)
        value: address string (e.g. "0xfffff8031a8b0000"); ignored if empty/None
        pointer_size: 4 or 8. If None (unknown target), this is a no-op so
            existing x64 builds keep working.

    This is intended to be called from server.py tools that take address
    params (dk_page, dk_pe, dk_vad, dk_page_table, etc.) when the
    capability probe has revealed the target is 32-bit.
    """
    if pointer_size not in (4, 8):
        return  # unknown arch — let the backend decide
    n = _parse_address(value) if value is not None else None
    if n is None:
        return  # empty / unparseable — let the backend decide
    mask = (1 << (pointer_size * 8)) - 1
    if n & ~mask:
        raise DKBackendError(
            "DK_BAD_ARGUMENT",
            f"{name}={value!r} does not fit in a {pointer_size*8}-bit "
            f"address space (target is {pointer_size}-byte pointer)",
        )


class DKBackendError(RuntimeError):
    def __init__(
        self,
        error_code: str,
        message: str,
        *,
        endpoint: str | None = None,
        status: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.endpoint = endpoint
        self.status = status
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return normalize_error(
            self.error_code,
            self.message,
            endpoint=self.endpoint,
            status=self.status,
            details=self.details,
        )


@dataclass(slots=True)
class DKClientConfig:
    base_url: str = DEFAULT_BASE_URL
    timeout_secs: float = DEFAULT_TIMEOUT_SECS
    user_agent: str = "dk-mcp-starter/0.1"
    # When True, the client prefers POST + JSON body for /api/command/execute
    # (and any future writeable routes). Older dk builds that only accept GET
    # are detected via 405 and the call transparently retries as GET.
    prefer_post_json: bool = True


# ---------------------------------------------------------------------------
# Subcommand registry — Phase A and Phase B !dk wrappers
# ---------------------------------------------------------------------------
# Maps client method name → its Args dataclass.  The corresponding method
# is auto-generated at class construction.  For each dataclass:
#   - fields without a default are REQUIRED → method signature is positional
#   - fields with a default are optional   → method signature uses default
#   - required string fields are auto-validated (DK_BAD_ARGUMENT if empty)
#
# Phase-A/B methods that need custom validation (e.g. read_memory_typed's
# format enum, modules' scope whitelist, carve_strs' length > 0) keep
# their hand-written implementations and are simply omitted from this
# registry.
# ---------------------------------------------------------------------------


SUBCOMMAND_REGISTRY: dict[str, type] = {
    # Phase A — simple
    "help":            HelpArgs,
    "list_processes":  ListProcessesArgs,
    "user_registers":  UserRegistersArgs,
    "big_pool":        BigPoolArgs,
    "khandles":        KHandlesArgs,
    # Phase A — required-arg (auto-validated)
    "dump_process":    DumpProcessArgs,
    "page_table":      PageTableArgs,
    "vad":             VadArgs,
    "handle_table":    HandleTableArgs,
    # Phase B
    "dbgdata":              DbgDataArgs,
    "sid":                  SidArgs,
    "token":                TokenArgs,
    "ps_flags":             PsFlagsArgs,
    "obj":                  ObjArgs,
    "gobj":                 GObjArgs,
    "obj_dir":              ObjDirArgs,
    "types":                TypesArgs,
    "load_dml":             LoadDmlArgs,
    "threads":              ThreadsArgs,
    "size":                 SizeArgs,
    "va_regions":           VaRegionsArgs,
    "pages":                PagesArgs,
    "hole":                 HoleArgs,
    "poolhdr":              PoolHdrArgs,
    "poolrange":            PoolRangeArgs,
    "pooltrack":            PoolTrackArgs,
    "poolmetrics":          PoolMetricsArgs,
    "free_pool":            FreePoolArgs,
    "ex_mem":               ExMemArgs,
    "page_2_svg":           Page2SvgArgs,
    "pages_2_svg":          Pages2SvgArgs,
    "sessions":             SessionsArgs,
    "sessionpool":          SessionPoolArgs,
    "args":                 ArgsArgs,
    "link":                 LinkArgs,
    "flink":                FlinkArgs,
    "kall":                 KAllArgs,
    "pkall":                PkAllArgs,
    "peguid":               PeGuidArgs,
    "pe_hdr":               PeHdrArgs,
    "ls_model":             LsModelArgs,
    "ls_sessions":          LsSessionsArgs,
    "ls_processes":         LsProcessesArgs,
    "ls_threads":           LsThreadsArgs,
    "ls_modules":           LsModulesArgs,
    "ls_handles":           LsHandlesArgs,
    "ps_ttd":               PsTtdArgs,
    "session_ttd":          SessionTtdArgs,
    "ttd_calls":            TtdCallsArgs,
    "ttd_vis_info":         TtdVisInfoArgs,
    "ttd_mem_access":       TtdMemAccessArgs,
    "ttd_mem_use":          TtdMemUseArgs,
    "cur_context":          CurContextArgs,
    "mobj":                 MobjArgs,
    "mobj_at":              MobjAtArgs,
    "call":                 CallArgs,
    "ccall":                CCallArgs,
    "ldttd":                LdTtdArgs,
    "ldttd_by_range":       LdTtdByRangeArgs,
    "dump_ttd_events":      DumpTtdEventsArgs,
    "dump_ttd_events_to_csv": DumpTtdEventsToCsvArgs,
    "usearch_astr":         USearchAStrArgs,
    "usearch_ustr":         USearchUStrArgs,
    "usearch_bytes":        USearchBytesArgs,
    "usearch_addr_mask":    USearchAddrMaskArgs,
    "usearch_addr":         USearchAddrArgs,
    "uaddr_ref_disp":       UAddrRefDispArgs,
    "uaddr_ref_by":         UAddrRefByArgs,
    "uaddr_ref_tree":       UAddrRefTreeArgs,
    "uaddr_analyze":        UAddrAnalyzeArgs,
    "uaddr_analyze2":       UAddrAnalyze2Args,
    "uaddr_analyze_svg":    UAddrAnalyzeSvgArgs,
    "ustacks":              UStacksArgs,
    "unloaded_pe":          UnloadedPeArgs,
    "heap_ssum":            HeapSsumArgs,
    "heap_bysize":          HeapBysizeArgs,
    "heap_oversize":        HeapOversizeArgs,
}

# Methods that need hand-written validation beyond the auto-validation
# of required string fields.  These keep their original implementations
# further down in the class.  Listed by tool name and reason.
HAND_WRITTEN_METHODS: frozenset[str] = frozenset({
    "read_memory_typed",  # format enum + count > 0
    "modules",            # scope whitelist (all/user/kernel)
    "carve_strs",         # length >= 1
    "carve_ustrs",        # length >= 1
})


class DKHttpClient:
    def __init__(self, config: DKClientConfig | None = None) -> None:
        self.config = config or DKClientConfig()
        self.base_url = self.config.base_url.rstrip("/")
        self._client = httpx.Client(
            timeout=self.config.timeout_secs,
            headers={
                "Accept": "application/json, text/plain;q=0.9, */*;q=0.8",
                "User-Agent": self.config.user_agent,
            },
        )

    def close(self) -> None:
        self._client.close()

    def _url_for(self, path: str) -> str:
        return urljoin(f"{self.base_url}/", path.lstrip("/"))

    def _request(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        method: str = "GET",
        json_body: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        """Make an HTTP request to the dk backend.

        Args:
            path:     API path (e.g. "/api/ttd/mem-access")
            params:   Query parameters (appended as ?key=value).
            method:   HTTP method (default "GET").
            json_body: JSON body for POST requests.
            timeout:  Per-call timeout override in seconds.
                      When None, falls back to the client's configured default.
        """
        call_timeout = timeout if timeout is not None else self.config.timeout_secs
        url = self._url_for(path)
        try:
            response = self._client.request(
                method,
                url,
                params=params if method == "GET" else None,
                json=json_body if method == "POST" else None,
                timeout=call_timeout,
            )
        except httpx.TimeoutException as exc:
            raise DKBackendError(
                "DK_TIMEOUT",
                f"Timed out while calling dk backend at {url}",
                endpoint=path,
                details={"base_url": self.base_url},
            ) from exc
        except httpx.HTTPError as exc:
            raise DKBackendError(
                "DK_BACKEND_UNAVAILABLE",
                f"Could not connect to dk backend at {self.base_url}",
                endpoint=path,
                details={"base_url": self.base_url},
            ) from exc

        payload = self._decode_payload(response)
        if response.is_error:
            # 405 METHOD_NOT_ALLOWED on a POST means the dk build is too old
            # to accept POST — fall back to GET for this one call so the
            # wrapper still works against the existing phase-2 backend.
            if (
                method == "POST"
                and response.status_code == 405
                and json_body is not None
            ):
                return self._request(
                    path,
                    params=params if params is not None else self._params_from_json(json_body),
                )
            raise DKBackendError(
                "DK_ROUTE_ERROR",
                f"dk backend returned HTTP {response.status_code} for {path}",
                endpoint=path,
                status=response.status_code,
                details={"response": payload},
            )
        return payload

    @staticmethod
    def _params_from_json(body: dict[str, Any]) -> dict[str, str]:
        """Render a JSON-shaped body as flat string query params (GET fallback)."""
        out: dict[str, str] = {}
        for k, v in body.items():
            if v is None:
                continue
            if isinstance(v, bool):
                out[k] = "true" if v else "false"
            elif isinstance(v, (int, float)):
                out[k] = str(v)
            else:
                out[k] = str(v)
        return out

    @staticmethod
    def _decode_payload(response: httpx.Response) -> Any:
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            return response.json()

        text = response.text
        stripped = text.lstrip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                return response.json()
            except ValueError:
                return text
        return text

    def root_index(self) -> Any:
        return self._request("/")

    def discover_capabilities(self) -> dict[str, Any]:
        caps = DkCapabilities(base_url=self.base_url, declared_routes=ROUTE_MAP.copy())
        try:
            caps.backend_index = self.root_index()
            caps.backend_reachable = True
        except DKBackendError as exc:
            caps.backend_reachable = False
            caps.backend_probe_error = exc.to_dict()
        return caps.to_dict()

    def get_capabilities(self) -> dict[str, Any]:
        """Probe the dk backend's /api/capabilities endpoint.

        If the endpoint is not implemented (older dk build), the response
        is gracefully degraded to all-true mode flags so all tools stay
        advertised.

        Returns a dict with the full capabilities payload plus
        a computed `advertised_tools` list filtered by the current
        session's mode flags.
        """
        from datetime import datetime, timezone
        from dk.mcp.routes import compute_advertised_tools

        endpoint = ROUTE_MAP["dk_capabilities"]
        caps = DkCapabilities(
            base_url=self.base_url,
            declared_routes=ROUTE_MAP.copy(),
        )

        try:
            data = self._request(endpoint)
        except DKBackendError as exc:
            # Endpoint not implemented on older builds — degrade gracefully
            return normalize_success(
                {
                    "capabilities_supported": False,
                    "error": exc.to_dict(),
                },
                endpoint=endpoint,
            )

        # Parse the capabilities payload
        session = data.get("session", {}) if isinstance(data, dict) else {}
        caps.is_ttd = bool(session.get("isTTD", False))
        caps.is_usermode = bool(session.get("isUsermode", False))
        caps.is_kernelmode = bool(session.get("isKernelmode", False))
        # Target architecture: prefer explicit pointerSize, then pointerSize
        # nested under an "arch" object, then derive from is64Bit flag.
        # Default to 8 (x64) when unknown so existing builds keep working.
        caps.pointer_size = _extract_pointer_size(data, session)
        caps.address_bits = (caps.pointer_size * 8) if caps.pointer_size else None
        caps.route_status = data.get("routes", {}) if isinstance(data, dict) else None
        caps.advertised_tools = compute_advertised_tools(
            is_ttd=caps.is_ttd,
            is_usermode=caps.is_usermode,
            is_kernelmode=caps.is_kernelmode,
            pointer_size=caps.pointer_size,
        )
        caps.discovered_at = datetime.now(timezone.utc).isoformat()

        # Build the top-level arch block from extracted pointer_size so the
        # MCP client has a canonical answer even when the backend payload
        # doesn't include an arch key.  When pointer_size is None the block
        # is omitted (the wrapper falls back to x64 assumptions internally).
        arch_block: dict[str, int] | None = None
        if caps.pointer_size is not None:
            arch_block = {
                "pointerSize": caps.pointer_size,
                "addressBits": caps.pointer_size * 8,
            }

        payload: dict[str, Any] = {
            "capabilities_supported": True,
            "server": data.get("server"),
            "session": session,
            "capabilities": data.get("capabilities"),
            "routes": caps.route_status,
            "advertised_tools": caps.advertised_tools,
            "discovered_at": caps.discovered_at,
        }
        if arch_block is not None:
            payload["arch"] = arch_block

        return normalize_success(
            payload,
            endpoint=endpoint,
        )

    def server_status(self) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_server_status"]
        data = self._request(endpoint)
        return normalize_success(data, endpoint=endpoint)

    def environment(self) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_environment"]
        data = self._request(endpoint)
        return normalize_success(data, endpoint=endpoint)

    def get_registers(self, thread_id: str | None = None) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_get_registers"]
        args = GetRegistersArgs(thread_id=thread_id)
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def get_callstack(self, thread_id: str | None = None) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_get_callstack"]
        args = GetCallstackArgs(thread_id=thread_id)
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def list_threads(self) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_list_threads"]
        data = self._request(endpoint)
        return normalize_success(data, endpoint=endpoint)

    def list_modules(self) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_list_modules"]
        data = self._request(endpoint)
        return normalize_success(data, endpoint=endpoint)

    def trace_info(self) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_trace_info"]
        data = self._request(endpoint)
        return normalize_success(data, endpoint=endpoint)

    @staticmethod
    def _post_rejected_by_backend(data: dict[str, Any]) -> bool:
        """Return True if the dk backend silently ignored a POST body.

        Some dk builds accept POST on /api/command/execute but don't parse
        the JSON body — they return HTTP 200 with an empty command output
        and a message asking for the ``?command=`` query parameter.  This
        helper detects that so callers can retry as GET.
        """
        cmd = data.get("command") if isinstance(data, dict) else None
        if not isinstance(cmd, dict):
            return False
        msg = cmd.get("message", "")
        if isinstance(msg, str) and "Query parameter 'command' is required" in msg:
            return True
        # Also fall back when the output is clearly not the command echo.
        # Treat ``[\"\"]`` (list with one empty string) as empty too.
        lines = cmd.get("lines", [])
        if isinstance(lines, list):
            lines = [l for l in lines if l]  # strip empty strings
        if (not cmd.get("input")
                and not cmd.get("output")
                and not lines):
            return True
        return False

    def execute_command(self, command: str) -> dict[str, Any]:
        command = command.strip()
        if not command:
            raise DKBackendError(
                "DK_BAD_ARGUMENT",
                "command must not be empty",
                endpoint=ROUTE_MAP["dk_execute_command"],
            )

        endpoint = ROUTE_MAP["dk_execute_command"]
        body = {"command": command}

        # If the client was configured for POST and the backend supports it,
        # use POST with a JSON body.  If the backend returns 405, the
        # _request helper transparently retries as GET for older builds.
        # Additionally, some dk builds accept POST but ignore the body
        # (HTTP 200 with "Query parameter 'command' is required" message);
        # we detect that and retry as GET.
        if self.config.prefer_post_json:
            try:
                data = self._request(endpoint, method="POST", json_body=body)
            except DKBackendError as exc:
                # If POST is not allowed at all, fall back once to GET so the
                # wrapper remains usable against the un-patched phase-2 backend.
                if exc.status == 405:
                    data = self._request(endpoint, params=body)
                else:
                    raise
            else:
                if self._post_rejected_by_backend(data):
                    data = self._request(endpoint, params=body)
        else:
            data = self._request(endpoint, params=body)

        return normalize_success(
            data,
            endpoint=endpoint,
            details={"command": command, "method": "POST" if self.config.prefer_post_json else "GET"},
        )

    # -------------------------------------------------------------------------
    # Second-wave methods — validated against dk_server.cpp route handlers
    # -------------------------------------------------------------------------

    def lifetime_events(self) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_lifetime_events"]
        args = LifetimeEventsArgs()
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def memory_layout(self) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_memory_layout"]
        args = MemoryLayoutArgs()
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def strings(
        self,
        *,
        text: str,
        limit: int = 100,
        range_start: str | None = None,
        range_end: str | None = None,
    ) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_strings"]
        args = StringsArgs(
            text=text,
            limit=limit,
            range_start=range_start,
            range_end=range_end,
        )
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def pe(
        self,
        *,
        image_base: str | None = None,
        address: str | None = None,
    ) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_pe"]
        args = PeArgs(image_base=image_base, address=address)
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def page(
        self,
        *,
        address: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_page"]
        args = PageArgs(address=address, thread_id=thread_id)
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def page_svg(
        self,
        *,
        address: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        # The /api/page/svg route returns raw SVG text (not JSON) when
        # successful, or a JSON error object on failure.  The wrapper
        # normalises both into the standard envelope.
        endpoint = ROUTE_MAP["dk_page_svg"]
        args = PageSvgArgs(address=address, thread_id=thread_id)
        raw = self._request(endpoint, params=args.to_query_params())
        # Normalise even non-JSON SVG text through the success path
        return normalize_success(raw, endpoint=endpoint)

    def page_render(
        self,
        *,
        address: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the full page payload from /api/page/render.

        Mirrors /api/page but through the newer render route: raw page
        bytes, page address, RSP, layout constants, color scheme,
        pointer annotations, and page disassembly.
        """
        endpoint = ROUTE_MAP["dk_page_render"]
        args = PageRenderArgs(address=address, thread_id=thread_id)
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def page_render_code(
        self,
        *,
        address: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """Return disassembly-only page data from /api/page/render/code.

        Code-page variant: disassembly is emitted, pointer annotations
        are not.
        """
        endpoint = ROUTE_MAP["dk_page_render_code"]
        args = PageRenderCodeArgs(address=address, thread_id=thread_id)
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def page_render_data(
        self,
        *,
        address: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """Return annotations-only page data from /api/page/render/data.

        Data-page variant: pointer annotations are emitted, disassembly
        is not.
        """
        endpoint = ROUTE_MAP["dk_page_render_data"]
        args = PageRenderDataArgs(address=address, thread_id=thread_id)
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def model(
        self,
        *,
        expr: str = "@$cursession",
        depth: int = 2,
        invoke: bool = False,
        args: list[str] | None = None,
    ) -> dict[str, Any]:
        """Browse the WinDbg data model via /api/model.

        Args:
            expr:   model path or alias (default "@$cursession")
            depth:  traversal depth (default 2, backend max 8)
            invoke: when True, invoke the resolved method path
            args:   argument list for the invoked method; joined with
                    commas to match the backend's ParseArgList()
        """
        endpoint = ROUTE_MAP["dk_model"]
        args_model = ModelArgs(expr=expr, depth=depth, invoke=invoke, args=args)
        data = self._request(endpoint, params=args_model.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def function_calls(
        self,
        *,
        target: str | None = None,
        query: str | None = None,
        name: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        endpoint = ROUTE_MAP["dk_function_calls"]
        args = FunctionCallsArgs(
            target=target,
            query=query,
            name=name,
            limit=limit,
        )
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint)

    def ttd_mem_access(
        self,
        *,
        start_addr: str,
        end_addr: str,
        mode: str = "W",
        max_results: int = 500,
        timeout_ms: int = 60000,
        time_start_major: int | None = None,
        time_start_minor: int | None = None,
        time_end_major: int | None = None,
        time_end_minor: int | None = None,
        time_start_pct: float | None = None,
        time_end_pct: float | None = None,
    ) -> dict[str, Any]:
        """Query TTD memory access events for a given address range.

        Calls the structured /api/ttd/mem-access endpoint on the dk backend.
        Returns a JSON array of access records with position, instruction pointer,
        accessed address, old/new values, thread ID, and event type.

        Args:
            start_addr:  hex start address (e.g. "0x7ff700000000")
            end_addr:    hex end address
            mode:        access type filter: "R" (read), "W" (write), "E" (execute), "C" (all)
            max_results: maximum results to return (default 500, max 5000)
            timeout_ms:  soft timeout in ms (default 60000, max 120000)
            time_start_major: optional time window start (major position)
            time_start_minor: optional time window start (minor position)
            time_end_major:   optional time window end (major position)
            time_end_minor:   optional time window end (minor position)

        Returns:
            Normalized response with ``accesses`` array, ``collectedCount``,
            ``totalCount``, ``timedOut`` flag, and ``timing`` metadata.
            When the backend soft-timeout fires, timedOut=True and collectedCount < totalCount.
        """
        endpoint = ROUTE_MAP["dk_ttd_mem_access"]
        args = TtdMemAccessArgs(
            start_addr=start_addr,
            end_addr=end_addr,
            mode=mode,
            max_results=max_results,
            timeout_ms=timeout_ms,
            time_start_major=time_start_major,
            time_start_minor=time_start_minor,
            time_end_major=time_end_major,
            time_end_minor=time_end_minor,
            time_start_pct=time_start_pct,
            time_end_pct=time_end_pct,
        )
        data = self._request(endpoint, params=args.to_query_params(),
                             timeout=timeout_ms / 1000.0)
        return normalize_success(data, endpoint=endpoint)

    # -------------------------------------------------------------------------
    # TTD position-aware tools
    # -------------------------------------------------------------------------

    def ttd_registers_at(
        self,
        *,
        major: int | None = None,
        minor: int | None = None,
        time_ratio: float | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """Return register values at a given TTD position.

        The dk backend's /api/registers handler calls SeekToQueryPosition
        which temporarily moves the debugger to (major, minor) — or to
        a normalized time ratio in [0.0, 1.0] — executes the read, and
        restores the original position before returning.
        """
        endpoint = ROUTE_MAP["dk_get_registers"]
        args = TtdRegistersAtArgs(
            major=major, minor=minor, time_ratio=time_ratio, thread_id=thread_id,
        )
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint, details=args.to_query_params())

    def ttd_callstack_at(
        self,
        *,
        major: int | None = None,
        minor: int | None = None,
        time_ratio: float | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the call stack at a given TTD position."""
        endpoint = ROUTE_MAP["dk_get_callstack"]
        args = TtdCallstackAtArgs(
            major=major, minor=minor, time_ratio=time_ratio, thread_id=thread_id,
        )
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint, details=args.to_query_params())

    def ttd_page_at(
        self,
        *,
        address: str | None = None,
        major: int | None = None,
        minor: int | None = None,
        time_ratio: float | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the memory page at a given TTD position and address."""
        endpoint = ROUTE_MAP["dk_page"]
        args = TtdPageAtArgs(
            address=address, major=major, minor=minor,
            time_ratio=time_ratio, thread_id=thread_id,
        )
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint, details=args.to_query_params())

    def ttd_page_svg_at(
        self,
        *,
        address: str | None = None,
        major: int | None = None,
        minor: int | None = None,
        time_ratio: float | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        """Return the SVG-rendered memory page at a given TTD position and address."""
        endpoint = ROUTE_MAP["dk_page_svg"]
        args = TtdPageSvgAtArgs(
            address=address, major=major, minor=minor,
            time_ratio=time_ratio, thread_id=thread_id,
        )
        data = self._request(endpoint, params=args.to_query_params())
        return normalize_success(data, endpoint=endpoint, details=args.to_query_params())

    def ttd_seek(
        self,
        *,
        major: int | None = None,
        minor: int | None = None,
        time_ratio: float | None = None,
        rewind: bool = False,
    ) -> dict[str, Any]:
        """Persistently move the TTD cursor to a given position.

        Translates the requested position into a TTD-aware WinDbg command
        (`!tt <major>:<minor>`, `!tt -seek <ratio>`, or `!tt 0:0` to rewind)
        and executes it via /api/command/execute. Then reads back the
        current cursor position via `dx @$curpos.IQ`.
        """
        seek_args = TtdSeekArgs(
            major=major, minor=minor, time_ratio=time_ratio, rewind=rewind,
        )
        seek_command = seek_args.to_windbg_command()

        endpoint = ROUTE_MAP["dk_execute_command"]
        body = {"command": seek_command}
        if self.config.prefer_post_json:
            try:
                seek_result = self._request(endpoint, method="POST", json_body=body)
            except DKBackendError as exc:
                if exc.status == 405:
                    seek_result = self._request(endpoint, params=body)
                else:
                    raise
        else:
            seek_result = self._request(endpoint, params=body)

        # Read back the new cursor position
        curpos_result: dict[str, Any]
        try:
            curpos_result = self._request(
                endpoint,
                params={"command": "dx @$curpos.IQ"},
            )
        except DKBackendError:
            curpos_result = {"command": {"output": "(unavailable)"}}

        return normalize_success(
            {
                "seek_command": seek_command,
                "seek_result": seek_result.get("data", seek_result),
                "current_position_text": curpos_result.get("data", {}).get(
                    "command", {}
                ).get("output", ""),
            },
            endpoint=endpoint,
            details={"command": seek_command, "method": "POST" if self.config.prefer_post_json else "GET"},
        )

    # -------------------------------------------------------------------------
    # read_memory_typed — kept hand-written because of format-enum validation
    # -------------------------------------------------------------------------

    def read_memory_typed(
        self,
        address: str,
        count: int = 16,
        format: str = "qword",
    ) -> dict[str, Any]:
        if format not in ("qword", "byte"):
            raise DKBackendError(
                "DK_BAD_ARGUMENT",
                "format must be 'qword' or 'byte'",
                endpoint=ROUTE_MAP["dk_execute_command"],
            )
        if count < 1:
            raise DKBackendError(
                "DK_BAD_ARGUMENT",
                "count must be >= 1",
                endpoint=ROUTE_MAP["dk_execute_command"],
            )
        args = ReadMemoryTypedArgs(address=address, count=count, format=format)
        return self._run_dk_subcommand(args)

    # -------------------------------------------------------------------------
    # Hand-written subcommand wrappers — custom validation beyond the
    # auto-validated required-string check.  See HAND_WRITTEN_METHODS.
    # -------------------------------------------------------------------------

    def modules(self, scope: str = "all") -> dict[str, Any]:
        if scope not in ("all", "user", "kernel"):
            raise DKBackendError(
                "DK_BAD_ARGUMENT",
                "scope must be 'all'|'user'|'kernel'",
                endpoint=ROUTE_MAP["dk_execute_command"],
            )
        return self._run_dk_subcommand(ModulesArgs(scope=scope))

    def carve_strs(self, address: str, length: int) -> dict[str, Any]:
        if not address or length < 1:
            raise DKBackendError(
                "DK_BAD_ARGUMENT",
                "address and length>=1 required",
                endpoint=ROUTE_MAP["dk_execute_command"],
            )
        return self._run_dk_subcommand(CarveStrsArgs(address=address, length=length))

    def carve_ustrs(self, address: str, length: int) -> dict[str, Any]:
        if not address or length < 1:
            raise DKBackendError(
                "DK_BAD_ARGUMENT",
                "address and length>=1 required",
                endpoint=ROUTE_MAP["dk_execute_command"],
            )
        return self._run_dk_subcommand(CarveUStrsArgs(address=address, length=length))

    # -------------------------------------------------------------------------
    # Generic helpers for subcommand wrappers
    # -------------------------------------------------------------------------

    def _run_dk_command(self, command: str) -> dict[str, Any]:
        """Execute a raw `!dk <sub> [args]` and normalize the response.

        Internal helper. Honors the same POST→GET fallback as `execute_command`,
        including detection of silently-ignored POST bodies on older dk builds
        that return HTTP 200 without parsing the JSON body.
        """
        endpoint = ROUTE_MAP["dk_execute_command"]
        body = {"command": command}
        if self.config.prefer_post_json:
            try:
                data = self._request(endpoint, method="POST", json_body=body)
            except DKBackendError as exc:
                if exc.status == 405:
                    return self._request(endpoint, params=body)
                raise
            else:
                if self._post_rejected_by_backend(data):
                    return self._request(endpoint, params=body)
            return data
        return self._request(endpoint, params=body)

    def _run_dk_subcommand(self, args_obj: Any) -> dict[str, Any]:
        """Generic subcommand helper. Calls `args.to_windbg_command()` and
        runs it through `_run_dk_command`, then normalises the response.
        """
        command = args_obj.to_windbg_command()
        data = self._run_dk_command(command)
        return normalize_success(
            data,
            endpoint=ROUTE_MAP["dk_execute_command"],
            details={"dk_command": command},
        )


# ---------------------------------------------------------------------------
# Subcommand wrapper auto-generation
# ---------------------------------------------------------------------------


def _required_string_fields(args_class: type) -> list[str]:
    """Return names of fields that are REQUIRED and string-typed.

    A field is required when it has no default.  We only auto-validate
    string fields (skip int fields like `length`, `idx` whose empty
    meaning is ambiguous and is handled by the Args class).
    """
    if not (is_dataclass(args_class) and dataclasses.is_dataclass(args_class)):
        return []
    out: list[str] = []
    for f in fields(args_class):
        # has no default?
        if f.default is not dataclasses.MISSING:
            continue
        if f.default_factory is not dataclasses.MISSING:  # type: ignore[misc]
            continue
        # Required.  Only auto-validate str fields.
        if f.type is str or f.type == "str":
            out.append(f.name)
    return out


def _make_subcommand_method(args_class: type) -> Any:
    """Generate a `def method_name(self, *required, **optional):` for a
    subcommand's Args dataclass, with auto-validation of required strings.
    """
    req_strings = _required_string_fields(args_class)
    # Build signature from dataclass fields
    required: list[tuple[str, type]] = []
    optional: list[tuple[str, type, Any]] = []
    for f in fields(args_class):
        if f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING:  # type: ignore[misc]
            optional.append((f.name, str(f.type), f.default if f.default is not dataclasses.MISSING else f.default_factory()))  # type: ignore[misc]
        else:
            required.append((f.name, str(f.type)))

    sig_parts: list[str] = []
    call_kwargs: list[str] = []
    for name, _ in required:
        sig_parts.append(name)
        call_kwargs.append(f"{name}={name}")
    for name, _, default in optional:
        sig_parts.append(f"{name}={default!r}")
        call_kwargs.append(f"{name}={name}")

    # Pre-compute validation source for required string fields
    validate_lines: list[str] = []
    for name in req_strings:
        validate_lines.append(
            f"    if not {name}: raise DKBackendError("
            f"'DK_BAD_ARGUMENT', '{name} is required', "
            f"endpoint=ROUTE_MAP['dk_execute_command'])\n"
        )
    validate_src = "".join(validate_lines)

    src = (
        f"def _subcommand(self{', ' + ', '.join(sig_parts) if sig_parts else ''}):\n"
        f"{validate_src}"
        f"    return self._run_dk_subcommand({args_class.__name__}({', '.join(call_kwargs)}))\n"
    )

    # Build a global scope that includes the Args class and helpers.
    # The generated source references ArgsClass by name (e.g. "HelpArgs(...)")
    # so we must inject it into the exec scope.
    g: dict[str, Any] = {
        "DKBackendError": DKBackendError,
        "ROUTE_MAP": ROUTE_MAP,
        "self": None,
        args_class.__name__: args_class,
    }
    exec(src, g)
    fn = g["_subcommand"]
    # Annotate with the field types so it looks like a normal method
    fn.__annotations__ = {n: t for n, t in required}
    for n, t, _ in optional:
        fn.__annotations__[n] = t
    fn.__doc__ = f"Subcommand wrapper for {args_class.__name__}."
    return fn


def _attach_subcommand_methods(client_cls: type) -> None:
    """Attach auto-generated subcommand methods to a DKHttpClient subclass.

    Idempotent: if a method is already defined (e.g. read_memory_typed,
    modules, carve_strs), it's left alone.
    """
    for method_name, args_class in SUBCOMMAND_REGISTRY.items():
        if method_name in HAND_WRITTEN_METHODS:
            # Hand-written override — leave it in place
            continue
        if hasattr(client_cls, method_name):
            # Existing definition (e.g. set by metaclass) — don't clobber
            continue
        setattr(client_cls, method_name, _make_subcommand_method(args_class))


_attach_subcommand_methods(DKHttpClient)


# ---------------------------------------------------------------------------
# Registry sanity check (run at import time)
# ---------------------------------------------------------------------------


def _validate_subcommand_registry() -> None:
    """Every method in SUBCOMMAND_REGISTRY must produce a method whose
    generated function source is valid and contains the right Args class."""
    for method_name, args_class in SUBCOMMAND_REGISTRY.items():
        if not hasattr(DKHttpClient, method_name):
            raise ValueError(
                f"SUBCOMMAND_REGISTRY entry {method_name!r} did not attach a method"
            )
        if not (is_dataclass(args_class) and dataclasses.is_dataclass(args_class)):
            raise ValueError(
                f"SUBCOMMAND_REGISTRY entry {method_name!r}: {args_class} is not a dataclass"
            )


_validate_subcommand_registry()
