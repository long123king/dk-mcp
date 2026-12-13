"""
Tests for server.py — env-var helpers, safe_call conversion, and the
data-driven TOOL_REGISTRY.

This file tests behavior the metaprogrammed server.py introduced, on top of
the existing tools/registration tests in test_server.py.
"""
from __future__ import annotations

import pytest

import dk.mcp.server as server_module
from dk.mcp.routes import ROUTE_MAP
from dk.mcp.server import safe_call, _env_int, _env_float, _REQUIRED


# ---------------------------------------------------------------------------
# Env-var helpers
# ---------------------------------------------------------------------------


class TestEnvFloat:
    def setup_method(self):
        # Save and clear any pre-existing value
        import os
        self._saved = os.environ.pop("TEST_DK_FLOAT", None)

    def teardown_method(self):
        import os
        os.environ.pop("TEST_DK_FLOAT", None)
        if self._saved is not None:
            os.environ["TEST_DK_FLOAT"] = self._saved

    def test_missing_returns_default(self):
        assert _env_float("TEST_DK_FLOAT_MISSING", 3.14) == 3.14

    def test_valid_value(self):
        import os
        os.environ["TEST_DK_FLOAT"] = "2.5"
        assert _env_float("TEST_DK_FLOAT", 1.0) == 2.5

    def test_invalid_value_raises(self):
        import os
        os.environ["TEST_DK_FLOAT"] = "not-a-number"
        with pytest.raises(ValueError) as exc_info:
            _env_float("TEST_DK_FLOAT", 1.0)
        assert "TEST_DK_FLOAT" in str(exc_info.value)
        assert "not-a-number" in str(exc_info.value)


class TestEnvInt:
    def setup_method(self):
        import os
        self._saved = os.environ.pop("TEST_DK_INT", None)

    def teardown_method(self):
        import os
        os.environ.pop("TEST_DK_INT", None)
        if self._saved is not None:
            os.environ["TEST_DK_INT"] = self._saved

    def test_missing_returns_default(self):
        assert _env_int("TEST_DK_INT_MISSING", 42) == 42

    def test_valid_value(self):
        import os
        os.environ["TEST_DK_INT"] = "7"
        assert _env_int("TEST_DK_INT", 0) == 7

    def test_invalid_value_raises(self):
        import os
        os.environ["TEST_DK_INT"] = "3.14"
        with pytest.raises(ValueError) as exc_info:
            _env_int("TEST_DK_INT", 0)
        assert "TEST_DK_INT" in str(exc_info.value)
        assert "3.14" in str(exc_info.value)


# ---------------------------------------------------------------------------
# safe_call conversion
# ---------------------------------------------------------------------------


class TestSafeCall:
    def test_success_path_returns_dict(self):
        result = safe_call(lambda: {"ok": True, "data": 1})
        assert result == {"ok": True, "data": 1}

    def test_passes_args_and_kwargs(self):
        def fn(a, b, c=10):
            return {"sum": a + b + c}

        assert safe_call(fn, 1, 2) == {"sum": 13}
        assert safe_call(fn, 1, 2, c=100) == {"sum": 103}

    def test_dk_backend_error_becomes_envelope(self):
        from dk.mcp.dk_http_client import DKBackendError

        def fn():
            raise DKBackendError("DK_TEST", "test message", endpoint="/api/test", status=418)

        result = safe_call(fn)
        assert result["ok"] is False
        assert result["error_code"] == "DK_TEST"
        assert result["message"] == "test message"
        assert result["endpoint"] == "/api/test"
        assert result["status"] == 418
        assert result["source"] == "dk"

    def test_non_dk_exception_propagates(self):
        with pytest.raises(RuntimeError, match="boom"):
            safe_call(lambda: (_ for _ in ()).throw(RuntimeError("boom")))


# ---------------------------------------------------------------------------
# TOOL_REGISTRY integrity
# ---------------------------------------------------------------------------


class TestToolRegistry:
    """The TOOL_REGISTRY in server.py is the single source of truth for
    tool registration.  Verify it stays in sync with ROUTE_MAP."""

    def test_every_route_in_registry(self):
        registered = {entry[0] for entry in server_module.TOOL_REGISTRY}
        missing = set(ROUTE_MAP) - registered
        assert not missing, f"TOOL_REGISTRY missing tools: {missing}"

    def test_no_duplicate_tool_names(self):
        names = [entry[0] for entry in server_module.TOOL_REGISTRY]
        dups = {n for n in names if names.count(n) > 1}
        assert not dups, f"Duplicate tool names in TOOL_REGISTRY: {dups}"

    def test_all_tool_names_start_with_dk_prefix(self):
        for name, *_ in server_module.TOOL_REGISTRY:
            assert name.startswith("dk_"), f"Tool {name} does not start with dk_"

    def test_every_client_method_exists(self):
        from dk.mcp.dk_http_client import DKHttpClient
        for _name, method, _desc, _params in server_module.TOOL_REGISTRY:
            assert hasattr(DKHttpClient, method), (
                f"TOOL_REGISTRY tool {name!r} references missing method {method!r}"
            )

    def test_registry_size(self):
        # 106 tools: should be 106 entries
        assert len(server_module.TOOL_REGISTRY) == 106

    def test_no_orphan_routes(self):
        # Sanity check: every tool in registry is in ROUTE_MAP
        for name, *_ in server_module.TOOL_REGISTRY:
            assert name in ROUTE_MAP, f"Tool {name!r} not in ROUTE_MAP"

    def test_required_marker(self):
        """The _REQUIRED sentinel exists and is a unique object."""
        assert _REQUIRED is not None
        assert _REQUIRED is not None
        # The sentinel must be distinct from common defaults
        assert _REQUIRED is not None
        assert _REQUIRED is not False
        assert _REQUIRED is not 0
        assert _REQUIRED != ""


# ---------------------------------------------------------------------------
# Auto-generated tool wrappers
# ---------------------------------------------------------------------------


class TestGeneratedToolFunctions:
    """Verify the data-driven _build_tool_function produces a callable
    wrapper with the correct signature, type hints, and behavior."""

    def test_optional_param_default_is_none(self):
        fn = server_module._build_tool_function(
            "server_status",
            [("name", str, None, False)],
        )
        # `name` is optional (default None) — call with no args
        # (it will try to call the real client which may fail, but we only
        # care about the signature)
        import inspect
        sig = inspect.signature(fn)
        assert "name" in sig.parameters
        assert sig.parameters["name"].default is None
        assert sig.parameters["name"].annotation is str

    def test_required_param_has_no_default(self):
        fn = server_module._build_tool_function(
            "sid",
            [("address", str, _REQUIRED, False)],
        )
        import inspect
        sig = inspect.signature(fn)
        assert "address" in sig.parameters
        assert sig.parameters["address"].default is inspect.Parameter.empty
        assert sig.parameters["address"].annotation is str

    def test_typed_default_value(self):
        # bool default: rewind=True for ttd_seek
        fn = server_module._build_tool_function(
            "ttd_seek",
            [
                ("major", int, None, False),
                ("minor", int, None, False),
                ("time_ratio", float, None, False),
                ("rewind", bool, False, False),
            ],
        )
        import inspect
        sig = inspect.signature(fn)
        assert sig.parameters["rewind"].default is False
        assert sig.parameters["rewind"].annotation is bool
        assert sig.parameters["major"].annotation is int
        assert sig.parameters["time_ratio"].annotation is float

    def test_no_param_function(self):
        """Tools like dk_server_status take no args."""
        fn = server_module._build_tool_function("server_status", [])
        import inspect
        sig = inspect.signature(fn)
        # All four major positionals should not appear
        assert list(sig.parameters) == []


# ---------------------------------------------------------------------------
# safe_call integration through the registered tools
# ---------------------------------------------------------------------------


class TestToolErrorEnvelopes:
    """When a tool's client method raises DKBackendError, the tool should
    return a structured error envelope — not raise.

    The smoke test in test_smoke.py verifies the end-to-end path with
    respx-mocked 500 responses.  Here we just unit-test the safe_call
    conversion itself.
    """

    def test_safe_call_wraps_dk_error(self):
        from dk.mcp.dk_http_client import DKBackendError

        def _raise():
            raise DKBackendError(
                "DK_TEST_500", "internal", endpoint="/x", status=500
            )

        result = safe_call(_raise)
        assert result["ok"] is False
        assert result["error_code"] == "DK_TEST_500"
        assert result["status"] == 500
        assert result["endpoint"] == "/x"
        assert result["message"] == "internal"
