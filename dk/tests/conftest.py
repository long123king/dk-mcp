"""Test suite for the dk MCP wrapper.

Run with:  .venv/bin/pytest dk/tests/ -v
or:        .venv/bin/pytest dk/tests/ --cov=dk.mcp --cov-report=term-missing
"""
import os
import sys
import types
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — `dk.mcp` must already be importable (editable install is
# the recommended way: `pip install -e .`). We intentionally do NOT
# prepend the `dk/mcp/` directory to sys.path, because that would shadow
# the proper package and would let bare imports like `import server`
# silently mask real `dk.mcp` import bugs.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Stub the `mcp` SDK before any dk.mcp module is imported.
#
# The real `mcp` package pulls in Pydantic v1 + FastAPI + sse-starlette,
# which aren't required dependencies for unit testing the wrapper's
# business logic.  We only need the *shape* of `FastMCP` — `.tool()`,
# `.resource()`, `.prompt()` decorators and `.run()` no-op.
# ---------------------------------------------------------------------------

_mcp = types.ModuleType("mcp")
_mcp_server = types.ModuleType("mcp.server")
_mcp_fastmcp = types.ModuleType("mcp.server.fastmcp")


class _StubFastMCP:
    """Minimal FastMCP stand-in.  Collects registrations for inspection."""

    def __init__(self, *args, **kwargs):
        self.name = kwargs.get("name", "stub")
        self.tools: dict[str, callable] = {}
        self.tool_descriptions: dict[str, str] = {}
        self.resources: dict[str, callable] = {}
        self.prompts: dict[str, callable] = {}

    def tool(self, *args, **kwargs):
        # Real FastMCP signature: tool(self, *, name=None, description=None, ...)
        # We capture both for inspection.
        name = kwargs.get("name")
        description = kwargs.get("description", "")

        def deco(fn):
            key = name or fn.__name__
            self.tools[key] = fn
            self.tool_descriptions[key] = description or (fn.__doc__ or "")
            return fn

        return deco

    def resource(self, *args, **kwargs):
        name = kwargs.get("name")

        def deco(fn):
            key = name or fn.__name__
            self.resources[key] = fn
            return fn

        return deco

    def prompt(self, *args, **kwargs):
        name = kwargs.get("name")

        def deco(fn):
            key = name or fn.__name__
            self.prompts[key] = fn
            return fn

        return deco

    def run(self, *args, **kwargs):
        pass


_mcp_fastmcp.FastMCP = _StubFastMCP
sys.modules["mcp"] = _mcp
sys.modules["mcp.server"] = _mcp_server
sys.modules["mcp.server.fastmcp"] = _mcp_fastmcp

# ---------------------------------------------------------------------------
# Now safe to import the dk.mcp modules
# ---------------------------------------------------------------------------

import pytest  # noqa: E402
import httpx  # noqa: E402
import respx  # noqa: E402

from dk.mcp.envelope import (
    DkCapabilities,
    ErrorEnvelope,
    SuccessEnvelope,
)
from dk.mcp.routes import (
    DEFAULT_BASE_URL,
    KERNEL_ONLY_TOOLS,
    ROUTE_MAP,
    ROUTE_MODE,
    TOOL_MODE_REQUIREMENT,
    TTD_ONLY_TOOLS,
    USER_ONLY_TOOLS,
    compute_advertised_tools,
)
import dk.mcp.dk_http_client  # noqa: E402
from dk.mcp.dk_http_client import (  # noqa: E402
    DKBackendError,
    DKClientConfig,
    DKHttpClient,
)


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def base_url() -> str:
    return DEFAULT_BASE_URL


@pytest.fixture
def config() -> DKClientConfig:
    return DKClientConfig(base_url=DEFAULT_BASE_URL, timeout_secs=5.0)


@pytest.fixture
def client(config: DKClientConfig) -> DKHttpClient:
    return DKHttpClient(config)


# Standard success envelope returned by the dk C++ backend
def ok_envelope(
    request_id: str = "1",
    data: dict | None = None,
    command: dict | None = None,
) -> dict:
    payload: dict = {
        "schemaVersion": "1.0",
        "requestId": request_id,
    }
    if data is not None:
        payload.update(data)
    if command is not None:
        payload["command"] = command
    return payload


def http_response(payload: dict | str, status: int = 200) -> dict:
    """Return a respx-callable route kwargs dict."""
    if isinstance(payload, str):
        body = payload
        content_type = "text/plain"
    else:
        import json
        body = json.dumps(payload)
        content_type = "application/json"
    return {
        "status_code": status,
        "content": body,
        "headers": {"content-type": content_type},
    }
