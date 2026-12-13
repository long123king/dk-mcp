from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from dk.mcp.routes import SOURCE_NAME


@dataclass(slots=True)
class SuccessEnvelope:
    data: Any
    endpoint: str
    source: str = SOURCE_NAME
    ok: bool = True
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if not payload["details"]:
            payload.pop("details")
        return payload


@dataclass(slots=True)
class ErrorEnvelope:
    error_code: str
    message: str
    endpoint: str | None = None
    status: int | None = None
    details: dict[str, Any] = field(default_factory=dict)
    source: str = SOURCE_NAME
    ok: bool = False

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if payload["endpoint"] is None:
            payload.pop("endpoint")
        if payload["status"] is None:
            payload.pop("status")
        if not payload["details"]:
            payload.pop("details")
        return payload


@dataclass(slots=True)
class DkCapabilities:
    base_url: str
    declared_routes: dict[str, str]
    supports_ttd: bool = True
    supports_live_session: bool = True
    supports_svg: bool = True
    supports_raw_command: bool = True
    backend_reachable: bool | None = None
    backend_index: Any | None = None
    backend_probe_error: dict[str, Any] | None = None
    # Runtime-discovered fields (populated from GET /api/capabilities)
    is_ttd: bool | None = None
    is_usermode: bool | None = None
    is_kernelmode: bool | None = None
    # Target architecture (populated from GET /api/capabilities)
    # pointer_size is in bytes (4 or 8); address_bits is pointer_size * 8.
    # When the backend is unreachable or the route doesn't surface the
    # field, both default to None and the wrapper falls back to 8 (x64)
    # so existing x64-only builds keep working.
    pointer_size: int | None = None
    address_bits: int | None = None
    route_status: dict[str, str] | list[str] | None = (
        None  # dk backend: list[str]; legacy/shim map: route -> "ok" | "ttd" | ...
    )
    advertised_tools: list[str] | None = None  # tool names enabled in current session
    discovered_at: str | None = None  # ISO 8601

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        supports = {
            "ttd": payload.pop("supports_ttd"),
            "live_session": payload.pop("supports_live_session"),
            "svg": payload.pop("supports_svg"),
            "raw_command": payload.pop("supports_raw_command"),
        }
        payload["supports"] = supports
        # Surface pointer size at top level for easy client discovery
        if payload.get("pointer_size") is not None:
            payload["arch"] = {
                "pointerSize": payload["pointer_size"],
                "addressBits": payload["address_bits"],
            }
        # Drop the raw fields (already nested under `arch`)
        payload.pop("pointer_size", None)
        payload.pop("address_bits", None)
        return payload


def normalize_success(
    data: Any,
    *,
    endpoint: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return SuccessEnvelope(data=data, endpoint=endpoint, details=details or {}).to_dict()


def normalize_error(
    error_code: str,
    message: str,
    *,
    endpoint: str | None = None,
    status: int | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return ErrorEnvelope(
        error_code=error_code,
        message=message,
        endpoint=endpoint,
        status=status,
        details=details or {},
    ).to_dict()
