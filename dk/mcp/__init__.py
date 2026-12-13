"""dk-mcp: MCP wrapper for the dk WinDbg extension HTTP backend.

Public surface:

- :mod:`dk.mcp.server`         — FastMCP entrypoint, ``TOOL_REGISTRY``, ``main``
- :mod:`dk.mcp.dk_http_client` — httpx wrapper with POST→GET fallback
- :mod:`dk.mcp.routes`         — ``ROUTE_MAP``, ``ROUTE_MODE``, mode-tag helpers
- :mod:`dk.mcp.tiers`          — tier classification (structured/ttd/advanced)
- :mod:`dk.mcp.models`         — per-tool ``Args`` dataclasses
- :mod:`dk.mcp.envelope`       — success / error / capabilities envelopes
- :mod:`dk.mcp.schemas`        — re-exports
- :data:`__version__`          — wrapper version (also in ``pyproject.toml``)
"""

from __future__ import annotations

try:
    from dk.mcp._version import __version__
except ImportError:  # pragma: no cover - dev-time sys.path setup
    from _version import __version__  # type: ignore[no-redef]

__all__ = ["__version__"]
