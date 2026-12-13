"""Tests for 32-bit address awareness — _extract_pointer_size, _parse_address,
validate_address_param, and DkCapabilities arch surface.

Reference: dk/docs/32bit-support.md Section 5.
"""
from __future__ import annotations

import pytest

from dk.mcp.dk_http_client import (
    DKBackendError,
    _extract_pointer_size,
    _parse_address,
    validate_address_param,
)
from dk.mcp.envelope import DkCapabilities


# ---------------------------------------------------------------------------
# _parse_address
# ---------------------------------------------------------------------------

class TestParseAddress:
    @pytest.mark.parametrize(
        "value,expected",
        [
            ("0x1000", 0x1000),
            ("0X1000", 0x1000),
            ("1000", 0x1000),
            ("0x0", 0),
            ("0", 0),
            ("0xFFFFFFFF", 0xFFFFFFFF),
            ("0xffffffff80000000", 0xFFFF_FFFF_8000_0000),
        ],
    )
    def test_parses_valid_hex(self, value, expected):
        assert _parse_address(value) == expected

    @pytest.mark.parametrize(
        "value",
        ["", "   ", None, 42, "not_hex", "0xGGGG"],
    )
    def test_returns_none_for_invalid(self, value):
        # None means "let the backend decide"
        assert _parse_address(value) is None


# ---------------------------------------------------------------------------
# _extract_pointer_size
# ---------------------------------------------------------------------------

class TestExtractPointerSize:
    def test_top_level_pointerSize(self):
        data = {"pointerSize": 4}
        result = _extract_pointer_size(data, {})
        assert result == 4

    def test_top_level_pointerSize_8(self):
        data = {"pointerSize": 8}
        result = _extract_pointer_size(data, {})
        assert result == 8

    def test_nested_arch_pointerSize(self):
        data = {"arch": {"pointerSize": 4}}
        result = _extract_pointer_size(data, {})
        assert result == 4

    def test_session_pointerSize(self):
        data = {}
        session = {"pointerSize": 4}
        result = _extract_pointer_size(data, session)
        assert result == 4

    def test_session_is64Bit_true(self):
        session = {"is64Bit": True}
        result = _extract_pointer_size({}, session)
        assert result == 8

    def test_session_is64Bit_false(self):
        session = {"is64Bit": False}
        result = _extract_pointer_size({}, session)
        assert result == 4

    @pytest.mark.parametrize("arch_str", ["x64", "amd64", "AMD64", "arm64", "aarch64"])
    def test_dumpArch_64bit_strings(self, arch_str):
        session = {"dumpArch": arch_str}
        result = _extract_pointer_size({}, session)
        assert result == 8

    @pytest.mark.parametrize("arch_str", ["x86", "i386", "i686", "arm"])
    def test_dumpArch_32bit_strings(self, arch_str):
        session = {"dumpArch": arch_str}
        result = _extract_pointer_size({}, session)
        assert result == 4

    def test_priority_top_level_over_nested(self):
        # top-level pointerSize=8 should win over nested arch.pointerSize=4
        data = {"pointerSize": 8, "arch": {"pointerSize": 4}}
        result = _extract_pointer_size(data, {})
        assert result == 8

    def test_fallback_to_session_when_data_empty(self):
        data = {}
        session = {"pointerSize": 4}
        result = _extract_pointer_size(data, session)
        assert result == 4

    def test_returns_none_when_no_clue(self):
        result = _extract_pointer_size({}, {})
        assert result is None

    def test_returns_none_for_bad_pointerSize_value(self):
        data = {"pointerSize": 16}  # not 4 or 8
        result = _extract_pointer_size(data, {})
        assert result is None

    def test_none_data_does_not_crash(self):
        result = _extract_pointer_size(None, {})
        assert result is None


# ---------------------------------------------------------------------------
# validate_address_param
# ---------------------------------------------------------------------------

class TestValidateAddressParam:
    def test_noop_when_pointer_size_none(self):
        # Unknown arch → let the backend decide, never reject
        validate_address_param("address", "0xFFFF_FFFF_8000_0000", pointer_size=None)

    def test_noop_when_pointer_size_8(self):
        # x64 → all addresses up to 64-bit are fine
        validate_address_param("address", "0xFFFF_FFFF_8000_0000", pointer_size=8)
        validate_address_param("address", "0x7FFF_FFFF_0000", pointer_size=8)

    def test_noop_when_value_is_none(self):
        validate_address_param("address", None, pointer_size=4)

    def test_noop_when_value_is_empty(self):
        validate_address_param("address", "", pointer_size=4)

    def test_rejects_64bit_address_on_32bit_target(self):
        with pytest.raises(DKBackendError) as exc_info:
            validate_address_param(
                "image_base", "0xffffffff80000000", pointer_size=4
            )
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"
        assert "image_base" in exc_info.value.message
        assert "32-bit" in exc_info.value.message

    def test_accepts_32bit_address_on_32bit_target(self):
        # Should not raise
        validate_address_param("address", "0x7FFF_FFFF", pointer_size=4)
        validate_address_param("address", "0xFFFFFFFF", pointer_size=4)
        validate_address_param("address", "0x0", pointer_size=4)

    def test_rejects_address_just_over_32bit_boundary(self):
        # 0x1_0000_0000 = 2^32, exactly one past the 32-bit mask
        with pytest.raises(DKBackendError):
            validate_address_param("address", "0x100000000", pointer_size=4)

    def test_accepts_edge_case_max_32bit(self):
        # 0xFFFF_FFFF = 2^32 - 1
        validate_address_param("address", "0xFFFFFFFF", pointer_size=4)

    def test_noop_for_unparseable_address(self):
        # Let the backend decide
        validate_address_param("address", "not_hex", pointer_size=4)

    def test_error_message_includes_param_name_and_value(self):
        with pytest.raises(DKBackendError) as exc_info:
            validate_address_param("range_start", "0xDEADBEEF_DEADBEEF", pointer_size=4)
        msg = exc_info.value.message
        assert "range_start" in msg
        assert "DEADBEEF" in msg.upper() or "deadbeef" in msg.lower()


# ---------------------------------------------------------------------------
# DkCapabilities arch surface
# ---------------------------------------------------------------------------

class TestDkCapabilitiesArch:
    def test_to_dict_surfaces_arch_when_pointer_size_known(self):
        caps = DkCapabilities(
            base_url="http://127.0.0.1:8080",
            declared_routes={},
            pointer_size=4,
            address_bits=32,
        )
        d = caps.to_dict()
        assert "arch" in d
        assert d["arch"]["pointerSize"] == 4
        assert d["arch"]["addressBits"] == 32
        # Raw fields should be removed from top level
        assert "pointer_size" not in d
        assert "address_bits" not in d

    def test_to_dict_omits_arch_when_pointer_size_none(self):
        caps = DkCapabilities(
            base_url="http://127.0.0.1:8080",
            declared_routes={},
            pointer_size=None,
            address_bits=None,
        )
        d = caps.to_dict()
        assert "arch" not in d

    def test_to_dict_64bit(self):
        caps = DkCapabilities(
            base_url="http://127.0.0.1:8080",
            declared_routes={},
            pointer_size=8,
            address_bits=64,
        )
        d = caps.to_dict()
        assert d["arch"]["pointerSize"] == 8
        assert d["arch"]["addressBits"] == 64

    def test_supports_section_present(self):
        caps = DkCapabilities(
            base_url="http://127.0.0.1:8080",
            declared_routes={},
        )
        d = caps.to_dict()
        assert "supports" in d
        assert d["supports"]["ttd"] is True
        assert d["supports"]["svg"] is True

    def test_null_fields_handled(self):
        caps = DkCapabilities(
            base_url="http://127.0.0.1:8080",
            declared_routes={},
            pointer_size=None,
            address_bits=None,
            backend_reachable=None,
            backend_index=None,
            backend_probe_error=None,
            is_ttd=None,
            is_usermode=None,
            is_kernelmode=None,
            route_status=None,
            advertised_tools=None,
            discovered_at=None,
        )
        d = caps.to_dict()
        # Should not crash and should have the expected top-level keys
        assert d["base_url"] == "http://127.0.0.1:8080"
        assert "supports" in d
        assert "arch" not in d  # pointer_size is None → no arch block


# ---------------------------------------------------------------------------
# validate_arch_address integration (via server.py helpers)
# ---------------------------------------------------------------------------

class TestValidateArchAddress:
    """Test the server-side validate_arch_address helper.

    Because validate_arch_address calls get_pointer_size() → get_client().get_capabilities()
    which normally hits the network, we test the underlying validate_address_param
    directly above.  This class adds a smoke test that the server.py bridge function
    exists and is importable.
    """

    def test_validate_arch_address_is_importable(self):
        from dk.mcp.server import validate_arch_address
        assert callable(validate_arch_address)

    def test_get_pointer_size_is_importable(self):
        from dk.mcp.server import get_pointer_size
        assert callable(get_pointer_size)

    def test_address_params_use_a_helper(self):
        """Confirm that _a() is used in TOOL_REGISTRY and sets is_addr=True."""
        from dk.mcp.server import _a, _p, TOOL_REGISTRY

        # Collect all tools that have at least one address param
        addr_tools: set[str] = set()
        for tool_name, _method, _desc, params in TOOL_REGISTRY:
            for p in params:
                # p is (name, type, default, is_addr)
                if len(p) == 4 and p[3]:
                    addr_tools.add(tool_name)
                    break

        # There should be at least a few tools with address params
        assert len(addr_tools) >= 10, (
            f"Expected at least 10 tools with address params, got {len(addr_tools)}"
        )
        # dk_page, dk_pe, dk_vad are canonical examples
        for tool in ("dk_page", "dk_pe", "dk_vad", "dk_page_table"):
            assert tool in addr_tools, f"{tool} should have an address param via _a()"
