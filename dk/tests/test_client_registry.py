"""
Tests for the DKHttpClient subcommand registry and auto-generated methods.

The registry in dk_http_client.py is the single source of truth for which
Phase A/B subcommand methods exist on the client.  These tests verify:

  - Every Args class in the registry has a method on DKHttpClient
  - Every Args class is a dataclass
  - The auto-generated methods have correct signatures (required vs optional)
  - Required string fields are auto-validated (DK_BAD_ARGUMENT)
  - Hand-written overrides (in HAND_WRITTEN_METHODS) are not replaced
"""
from __future__ import annotations

import dataclasses
import inspect
from dataclasses import fields, is_dataclass

import pytest

import dk.mcp.dk_http_client as dk_http_client
from dk.mcp.dk_http_client import DKBackendError, DKClientConfig, DKHttpClient


# ---------------------------------------------------------------------------
# Registry integrity
# ---------------------------------------------------------------------------


class TestSubcommandRegistry:
    def test_registry_is_non_empty(self):
        assert len(dk_http_client.SUBCOMMAND_REGISTRY) > 50

    def test_every_registry_value_is_a_dataclass(self):
        for name, cls in dk_http_client.SUBCOMMAND_REGISTRY.items():
            assert is_dataclass(cls), (
                f"SUBCOMMAND_REGISTRY[{name!r}] = {cls} is not a dataclass"
            )

    def test_every_registry_method_attached(self):
        """The class has a method for every registry entry."""
        for name in dk_http_client.SUBCOMMAND_REGISTRY:
            assert hasattr(DKHttpClient, name), (
                f"DKHttpClient is missing method for SUBCOMMAND_REGISTRY entry {name!r}"
            )

    def test_hand_written_methods_not_in_registry(self):
        """Methods that need custom validation are kept hand-written and
        omitted from the auto-generation registry.  This prevents the
        auto-generator from clobbering their custom validation logic."""
        for name in dk_http_client.HAND_WRITTEN_METHODS:
            assert name not in dk_http_client.SUBCOMMAND_REGISTRY, (
                f"{name!r} is in HAND_WRITTEN_METHODS but also in SUBCOMMAND_REGISTRY"
            )

    def test_hand_written_methods_still_exist(self):
        for name in dk_http_client.HAND_WRITTEN_METHODS:
            method = getattr(DKHttpClient, name, None)
            assert method is not None, f"hand-written method {name!r} missing"
            assert callable(method), f"hand-written method {name!r} not callable"


# ---------------------------------------------------------------------------
# Auto-generated method signatures
# ---------------------------------------------------------------------------


class TestGeneratedClientMethods:
    """The auto-generated methods should preserve the dataclass field
    structure: required fields are positional, optional fields have defaults."""

    @pytest.mark.parametrize(
        "method_name",
        [
            "dbgdata",        # no required fields
            "sid",            # address required
            "ls_processes",   # session_id required
            "ttd_calls",      # no required fields
        ],
    )
    def test_method_signature(self, method_name):
        method = getattr(DKHttpClient, method_name)
        sig = inspect.signature(method)
        # All parameters except 'self' should be parameters of the generated fn
        params = list(sig.parameters.values())
        # The generated fn always has 'self' first
        assert params[0].name == "self"

        # Compare against the corresponding Args class
        args_class = dk_http_client.SUBCOMMAND_REGISTRY[method_name]
        expected_required = {
            f.name for f in fields(args_class)
            if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
        }
        actual_required = {
            p.name for p in params[1:]
            if p.default is inspect.Parameter.empty
        }
        assert actual_required == expected_required, (
            f"{method_name}: expected required={expected_required}, "
            f"actual required={actual_required}"
        )

    def test_method_returns_subcommand_envelope(self):
        # Methods should be bound to the client and callable; the actual
        # HTTP call is mocked by respx in the integration test suite.
        method = DKHttpClient.dbgdata
        assert callable(method)


# ---------------------------------------------------------------------------
# Auto-validated required string fields
# ---------------------------------------------------------------------------


class TestRequiredStringValidation:
    """Required string fields in a subcommand's Args class should be
    auto-validated by the generated method: an empty string raises
    DKBackendError("DK_BAD_ARGUMENT", ...)."""

    def test_sid_empty_address_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.sid("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"
        assert "address" in str(exc_info.value)

    def test_vad_empty_address_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.vad("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"
        assert "address" in str(exc_info.value)

    def test_obj_empty_address_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.obj("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    def test_page_table_empty_address_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.page_table("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    def test_handle_table_empty_address_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.handle_table("")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    def test_dump_process_accepts_none(self):
        """dump_process has an optional address, so None is valid (no auto-validation)."""
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        # Just call it; the HTTP call will fail because there's no real backend,
        # but the signature should accept None without a TypeError.
        # We expect a DKBackendError from the HTTP layer, NOT a TypeError.
        with pytest.raises(DKBackendError) as exc_info:
            client.dump_process()
        # Must NOT be DK_BAD_ARGUMENT
        assert exc_info.value.error_code != "DK_BAD_ARGUMENT"

    def test_token_accepts_none(self):
        """token has an optional address, so None is valid."""
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.token()
        assert exc_info.value.error_code != "DK_BAD_ARGUMENT"


# ---------------------------------------------------------------------------
# Hand-written method preserves its custom validation
# ---------------------------------------------------------------------------


class TestHandWrittenOverrides:
    """Methods in HAND_WRITTEN_METHODS keep their original validation
    logic.  Verify they raise on the *correct* condition, not on the
    auto-generated generic one."""

    def test_modules_invalid_scope_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.modules(scope="garbage")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"
        assert "scope" in str(exc_info.value)

    def test_modules_valid_scope_does_not_raise_bad_argument(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        # Valid scope should pass the validation step; will fail on HTTP
        with pytest.raises(DKBackendError) as exc_info:
            client.modules(scope="all")
        assert exc_info.value.error_code != "DK_BAD_ARGUMENT"

    def test_carve_strs_zero_length_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.carve_strs(address="0x1", length=0)
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    def test_carve_strs_empty_address_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.carve_strs(address="", length=16)
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"

    def test_read_memory_typed_bad_format_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.read_memory_typed(address="0x1", count=8, format="dword")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"
        # The error message comes from the hand-written method, not the
        # generic auto-generator
        assert "format" in str(exc_info.value)

    def test_read_memory_typed_zero_count_raises(self):
        client = DKHttpClient(DKClientConfig(base_url="http://127.0.0.1:8080"))
        with pytest.raises(DKBackendError) as exc_info:
            client.read_memory_typed(address="0x1", count=0, format="qword")
        assert exc_info.value.error_code == "DK_BAD_ARGUMENT"
