"""MCP tool tiering for the dk wrapper.

This module is the single source of truth for the tier classification
of every MCP tool registered in :mod:`routes`. The tiers are surfaced
to MCP clients in three complementary ways:

1. Description prefix on each tool (``[structured]``, ``[ttd-side-effect]``,
   ``[advanced]``)
2. MCP ``annotations`` on each tool registration
3. ``dk://tools/by-tier``, ``dk://tools/structured``, and
   ``dk://tools/advanced`` resources

Tier definitions
================

- ``structured``
    First-class tools backed by a dedicated, structured dk backend route.
    Preferred for new agents and workflows.

- ``ttd_mutating``
    TTD position-aware tools. ``dk_ttd_seek`` persistently moves the
    cursor; the ``dk_ttd_*_at`` family reads at a transient position
    that is restored on return. All require a TTD trace session.

- ``advanced``
    Command-backed ``!dk ...`` wrappers and the ``dk_execute_command``
    escape hatch. These pass through ``/api/command/execute`` and rely
    on subcommand-level validation. Kept for compatibility; clients
    should prefer structured or ttd_mutating tools first.

This module deliberately depends only on :data:`routes.ROUTE_MAP` (read
lazily) so it can be imported without side effects, and it raises
:class:`KeyError` for unknown tools to make drift between the registry
and the tier map easy to detect.
"""

from __future__ import annotations

from typing import Any

# Tier constants ----------------------------------------------------------

TIERS: tuple[str, ...] = ("structured", "ttd_mutating", "advanced")

TIER_PREFIX: dict[str, str] = {
    "structured": "[structured]",
    "ttd_mutating": "[ttd-side-effect]",
    "advanced": "[advanced]",
}


# Tier membership (driven by TOOL_REGISTRY in server.py / ROUTE_MAP) ------
#
# A tool's tier is determined by:
#   - whether it wraps a structured backend route (structured)
#   - whether it mutates the TTD cursor (ttd_mutating)
#   - otherwise it is a command-backed wrapper (advanced)
#
# The set of all registered tools is derived at import time from
# routes.ROUTE_MAP to guarantee a 1:1 mapping. Tools not listed in
# the explicit overrides below default to "advanced" because every
# remaining entry in ROUTE_MAP routes through /api/command/execute.


# TTD-required tools. These tools will not work without a TTD session.
_TTD_REQUIRED: frozenset[str] = frozenset(
    {
        # structured TTD routes
        "dk_list_threads",
        "dk_lifetime_events",
        "dk_function_calls",
        "dk_ttd_mem_access",
        # ttd_mutating
        "dk_ttd_seek",
        "dk_ttd_registers_at",
        "dk_ttd_callstack_at",
        "dk_ttd_page_at",
        "dk_ttd_page_svg_at",
        # advanced (TTD-only command wrappers)
        "dk_ttd_calls",
        "dk_ttd_vis_info",
        "dk_ttd_mem_use",
        "dk_dump_ttd_events",
        "dk_dump_ttd_events_to_csv",
        "dk_ldttd",
        "dk_ldttd_by_range",
    }
)

# Tools that persistently mutate the debugger cursor.
# All other ttd_*_at tools use a transient seek that is restored
# before the route returns, so they are not in this set.
_MUTATES_DEBUGGER: frozenset[str] = frozenset(
    {
        "dk_ttd_seek",
    }
)

# The single escape hatch: arbitrary command passthrough.
_ESCAPE_HATCH: frozenset[str] = frozenset(
    {
        "dk_execute_command",
    }
)


def _build_tool_tier() -> dict[str, str]:
    """Compute the tier for every tool in ``ROUTE_MAP``.

    Structured routes are inferred from the path; the rest default to
    ``advanced`` (command-backed). The few TTD-aware structured tools
    that are explicitly classified as ``ttd_mutating`` are listed in
    :data:`_TTD_MUTATING`.
    """
    # Local import to avoid a circular import at module load time.
    from dk.mcp.routes import ROUTE_MAP, STRUCTURED_ROUTES

    # Tools whose route is a dedicated structured endpoint.  The route
    # set is owned by routes.py so the two registries cannot drift.
    _STRUCTURED_ROUTES: frozenset[str] = STRUCTURED_ROUTES

    # TTD position-aware structured tools.
    _TTD_MUTATING: frozenset[str] = frozenset(
        {
            "dk_ttd_seek",
            "dk_ttd_registers_at",
            "dk_ttd_callstack_at",
            "dk_ttd_page_at",
            "dk_ttd_page_svg_at",
        }
    )

    out: dict[str, str] = {}
    for tool, route in ROUTE_MAP.items():
        if tool in _TTD_MUTATING:
            out[tool] = "ttd_mutating"
        elif route in _STRUCTURED_ROUTES:
            out[tool] = "structured"
        else:
            out[tool] = "advanced"
    return out


TOOL_TIER: dict[str, str] = _build_tool_tier()


# Pre-derived sets, used by resources and tests --------------------------

STRUCTURED_TOOLS: frozenset[str] = frozenset(
    t for t, tier in TOOL_TIER.items() if tier == "structured"
)
TTD_MUTATING_TOOLS: frozenset[str] = frozenset(
    t for t, tier in TOOL_TIER.items() if tier == "ttd_mutating"
)
ADVANCED_TOOLS: frozenset[str] = frozenset(t for t, tier in TOOL_TIER.items() if tier == "advanced")


# Public API --------------------------------------------------------------


def get_tool_tier(tool: str) -> str:
    """Return the tier for a tool, or raise ``KeyError`` if unknown."""
    return TOOL_TIER[tool]


def is_structured(tool: str) -> bool:
    return TOOL_TIER.get(tool) == "structured"


def is_ttd_mutating(tool: str) -> bool:
    return TOOL_TIER.get(tool) == "ttd_mutating"


def is_advanced(tool: str) -> bool:
    return TOOL_TIER.get(tool) == "advanced"


def is_escape_hatch(tool: str) -> bool:
    return tool in _ESCAPE_HATCH


def mutates_debugger(tool: str) -> bool:
    return tool in _MUTATES_DEBUGGER


def requires_ttd(tool: str) -> bool:
    return tool in _TTD_REQUIRED


def tools_by_tier() -> dict[str, list[str]]:
    """Return ``{tier: [tool, ...]}`` with sorted tool lists."""
    out: dict[str, list[str]] = {t: [] for t in TIERS}
    for tool, tier in TOOL_TIER.items():
        out[tier].append(tool)
    for tier in out:
        out[tier].sort()
    return out


def description_for(tool: str, description: str) -> str:
    """Prefix ``description`` with the tier tag for the given tool.

    The prefix is the canonical, human-readable way to surface the tier
    to MCP clients that don't read annotations (e.g. simple tool
    listings).
    """
    tier = get_tool_tier(tool)
    prefix = TIER_PREFIX[tier]
    if description.startswith(prefix):
        return description
    return f"{prefix} {description}"


def annotations_for(tool: str) -> dict[str, Any]:
    """Return the MCP ``annotations`` dict for the given tool.

    Fields:
      - ``tier``                : one of :data:`TIERS`
      - ``requiresTtd``         : True if the tool needs a TTD session
      - ``mutatesDebugger``     : True if the tool changes the debugger
                                 cursor persistently
      - ``isEscapeHatch``       : True if the tool is the raw command
                                 passthrough
    """
    return {
        "tier": get_tool_tier(tool),
        "requiresTtd": requires_ttd(tool),
        "mutatesDebugger": mutates_debugger(tool),
        "isEscapeHatch": is_escape_hatch(tool),
    }
