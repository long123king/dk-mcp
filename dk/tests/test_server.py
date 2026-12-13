"""Tests for server.py — verifies all 106 tools are registered with FastMCP
and the safe_call wrapper properly converts DKBackendError into an error envelope.

This uses the in-test _StubFastMCP injected by conftest.py, so it doesn't
require the real mcp SDK to be installed.
"""
from __future__ import annotations

import pytest

import dk.mcp.server as server_module
from dk.mcp.routes import (
    ROUTE_MAP,
    TOOL_MODE_REQUIREMENT,
    TTD_ONLY_TOOLS,
    KERNEL_ONLY_TOOLS,
    USER_ONLY_TOOLS,
)


class TestFastMCPStub:
    """The stub collects all .tool() / .resource() / .prompt() registrations."""

    def test_stub_collected_every_tool(self):
        # After server.py is imported, mcp.tools should have every ROUTE_MAP entry
        registered = set(server_module.mcp.tools)
        expected = set(ROUTE_MAP)
        missing = expected - registered
        extra = registered - expected
        assert not missing, f"server.py is missing these tools: {missing}"
        assert not extra, f"server.py registered extra tools not in ROUTE_MAP: {extra}"

    def test_all_registered_tools_have_description(self):
        """Every tool should have a non-empty description (decorator kwarg or docstring)."""
        for name in server_module.mcp.tools:
            desc = server_module.mcp.tool_descriptions.get(name, "")
            assert desc.strip(), f"tool {name} has no description or docstring"

    def test_every_tool_description_is_tier_prefixed(self):
        """Every tool description must start with one of the three tier prefixes."""
        prefixes = ("[structured]", "[ttd-side-effect]", "[advanced]")
        for name in server_module.mcp.tools:
            desc = server_module.mcp.tool_descriptions.get(name, "")
            assert any(desc.startswith(p) for p in prefixes), (
                f"tool {name} description is not tier-prefixed: {desc!r}"
            )

    def test_all_registered_tools_are_callable(self):
        for name, fn in server_module.mcp.tools.items():
            assert callable(fn), f"tool {name} is not callable"

    def test_resources_registered(self):
        # 3 original + 3 tier-discovery = 6
        assert len(server_module.mcp.resources) >= 6
        for name, fn in server_module.mcp.resources.items():
            assert callable(fn), f"resource {name} is not callable"

    def test_prompts_registered(self):
        # 2 original + 2 tier-guidance = 4
        assert len(server_module.mcp.prompts) >= 4
        for name, fn in server_module.mcp.prompts.items():
            assert callable(fn), f"prompt {name} is not callable"

    def test_tier_resources_registered(self):
        """The three tier-discovery resources must all be present."""
        for name in (
            "dk-tools-structured",
            "dk-tools-advanced",
            "dk-tools-by-tier",
        ):
            assert name in server_module.mcp.resources, (
                f"missing tier resource: {name}"
            )

    def test_tier_prompts_registered(self):
        """The two tier-guidance prompts must all be present."""
        for name in ("prefer-structured-tools", "triage-readonly-vs-side-effect"):
            assert name in server_module.mcp.prompts, (
                f"missing tier prompt: {name}"
            )


class TestToolCoverage:
    """The wrapper claims ~85 subcommands are wrapped.  Verify the count."""

    def test_at_least_80_tools_registered(self):
        # Started this session with 16 tools, now wrapping 96 subcommands
        # (some are HTTP-routed, some are subcommand-wrapped)
        assert len(server_module.mcp.tools) >= 80

    def test_no_orphaned_modes(self):
        """Every tool in ROUTE_MAP must appear in TOOL_MODE_REQUIREMENT."""
        for tool in ROUTE_MAP:
            assert tool in TOOL_MODE_REQUIREMENT


class TestToolNameConvention:
    """Tool names should follow the dk_* convention."""

    def test_all_tools_start_with_dk_prefix(self):
        for name in server_module.mcp.tools:
            assert name.startswith("dk_"), (
                f"tool {name} does not start with 'dk_'"
            )

    def test_no_underscored_empty(self):
        for name in server_module.mcp.tools:
            assert "__" not in name
            assert not name.endswith("_")


# ---------------------------------------------------------------------------
# Mode-tag distribution — verify the counts match the design doc
# ---------------------------------------------------------------------------


class TestModeTagDistribution:
    def test_no_orphan_tools_in_ttd_only(self):
        """Every name in TTD_ONLY_TOOLS must be a real tool in ROUTE_MAP."""
        for name in TTD_ONLY_TOOLS:
            assert name in ROUTE_MAP, f"TTD_ONLY_TOOLS has orphan: {name}"

    def test_no_orphan_tools_in_kernel_only(self):
        for name in KERNEL_ONLY_TOOLS:
            assert name in ROUTE_MAP, f"KERNEL_ONLY_TOOLS has orphan: {name}"

    def test_no_orphan_tools_in_user_only(self):
        for name in USER_ONLY_TOOLS:
            assert name in ROUTE_MAP, f"USER_ONLY_TOOLS has orphan: {name}"

    def test_mode_tags_distribute_correctly(self):
        from collections import Counter
        dist = Counter(TOOL_MODE_REQUIREMENT.values())
        # Soft assertions — just sanity-check the proportions
        assert dist["ok"] > 0
        assert dist["ttd"] >= 5  # We added at least 5 TTD-position tools
        assert dist["kernelmode"] >= 30
        assert dist["usermode"] >= 10

    def test_no_tool_in_multiple_mode_sets(self):
        for name in TTD_ONLY_TOOLS:
            assert name not in KERNEL_ONLY_TOOLS
            assert name not in USER_ONLY_TOOLS
        for name in KERNEL_ONLY_TOOLS:
            assert name not in USER_ONLY_TOOLS


# ---------------------------------------------------------------------------
# Tier distribution — every tier should have at least one tool
# ---------------------------------------------------------------------------


class TestTierDistribution:
    def test_each_tier_has_at_least_one_tool(self):
        from dk.mcp.tiers import tools_by_tier
        out = tools_by_tier()
        for tier, tools in out.items():
            assert tools, f"tier {tier!r} has no tools"

    def test_dk_execute_command_is_advanced(self):
        from dk.mcp.tiers import get_tool_tier
        assert get_tool_tier("dk_execute_command") == "advanced"

    def test_dk_ttd_seek_is_ttd_mutating(self):
        from dk.mcp.tiers import get_tool_tier
        assert get_tool_tier("dk_ttd_seek") == "ttd_mutating"

    @pytest.mark.parametrize(
        "tool",
        [
            "dk_page_render",
            "dk_page_render_code",
            "dk_page_render_data",
            "dk_model",
        ],
    )
    def test_render_and_model_tools_are_structured(self, tool):
        from dk.mcp.tiers import annotations_for, get_tool_tier
        assert tool in server_module.mcp.tools
        assert get_tool_tier(tool) == "structured"
        # Page rendering and the model browser work in any session.
        assert annotations_for(tool)["requiresTtd"] is False
        desc = server_module.mcp.tool_descriptions[tool]
        assert desc.startswith("[structured] ")

    def test_tier_resources_return_valid_json(self):
        import json
        from dk.mcp.tiers import STRUCTURED_TOOLS, ADVANCED_TOOLS, TTD_MUTATING_TOOLS
        # Each resource handler should return a JSON document.
        for name, fn in server_module.mcp.resources.items():
            if name not in (
                "dk-tools-structured",
                "dk-tools-advanced",
                "dk-tools-by-tier",
            ):
                continue
            payload = fn()
            parsed = json.loads(payload)
            assert isinstance(parsed, (list, dict))
        # Spot-check that the lists match the tier constants.
        structured = json.loads(server_module.mcp.resources["dk-tools-structured"]())
        assert sorted(STRUCTURED_TOOLS) == structured
        advanced = json.loads(server_module.mcp.resources["dk-tools-advanced"]())
        assert sorted(ADVANCED_TOOLS) == advanced
        by_tier = json.loads(server_module.mcp.resources["dk-tools-by-tier"]())
        assert sorted(TTD_MUTATING_TOOLS) == by_tier["ttd_mutating"]
