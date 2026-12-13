"""Tests for the tool tiering system (dk/mcp/tiers.py).

These tests verify the tier classification is complete, consistent,
and that the helpers used by server.py and the runtime resources
behave correctly.
"""
from __future__ import annotations

import pytest

import dk.mcp.tiers as tiers
from dk.mcp.routes import ROUTE_MAP
from dk.mcp.tiers import (
    ADVANCED_TOOLS,
    STRUCTURED_TOOLS,
    TIERS,
    TIER_PREFIX,
    TTD_MUTATING_TOOLS,
    annotations_for,
    description_for,
    get_tool_tier,
    is_advanced,
    is_escape_hatch,
    is_structured,
    is_ttd_mutating,
    mutates_debugger,
    requires_ttd,
    tools_by_tier,
)


# ---------------------------------------------------------------------------
# Tier constants and prefix table
# ---------------------------------------------------------------------------


class TestTierConstants:
    def test_tiers_order(self):
        assert TIERS == ("structured", "ttd_mutating", "advanced")

    def test_tier_prefix_covers_every_tier(self):
        for tier in TIERS:
            assert tier in TIER_PREFIX
            prefix = TIER_PREFIX[tier]
            assert prefix.startswith("[")
            assert prefix.endswith("]")

    def test_tier_prefix_values(self):
        assert TIER_PREFIX["structured"] == "[structured]"
        assert TIER_PREFIX["ttd_mutating"] == "[ttd-side-effect]"
        assert TIER_PREFIX["advanced"] == "[advanced]"


# ---------------------------------------------------------------------------
# Tier coverage
# ---------------------------------------------------------------------------


class TestToolTierCoverage:
    def test_tool_tier_covers_every_route(self):
        assert set(tiers.TOOL_TIER) == set(ROUTE_MAP), (
            "TOOL_TIER drifted from ROUTE_MAP"
        )

    def test_every_tool_has_a_valid_tier(self):
        for tool, tier in tiers.TOOL_TIER.items():
            assert tier in TIERS, f"{tool} has invalid tier {tier!r}"

    def test_sets_partition(self):
        union = STRUCTURED_TOOLS | TTD_MUTATING_TOOLS | ADVANCED_TOOLS
        assert union == frozenset(ROUTE_MAP), (
            f"tier sets are missing tools: {set(ROUTE_MAP) - union}"
        )
        # The sets must be disjoint.
        assert STRUCTURED_TOOLS & TTD_MUTATING_TOOLS == frozenset()
        assert STRUCTURED_TOOLS & ADVANCED_TOOLS == frozenset()
        assert TTD_MUTATING_TOOLS & ADVANCED_TOOLS == frozenset()


# ---------------------------------------------------------------------------
# Sample tools
# ---------------------------------------------------------------------------


class TestKnownTierAssignments:
    """Lock the tier for a sample of well-known tools so the
    classification cannot silently drift."""

    @pytest.mark.parametrize(
        "tool,expected",
        [
            ("dk_server_status", "structured"),
            ("dk_capabilities", "structured"),
            ("dk_get_registers", "structured"),
            ("dk_get_callstack", "structured"),
            ("dk_page", "structured"),
            ("dk_page_svg", "structured"),
            ("dk_page_render", "structured"),
            ("dk_page_render_code", "structured"),
            ("dk_page_render_data", "structured"),
            ("dk_model", "structured"),
            ("dk_function_calls", "structured"),
            ("dk_ttd_mem_access", "structured"),
            ("dk_ttd_seek", "ttd_mutating"),
            ("dk_ttd_registers_at", "ttd_mutating"),
            ("dk_ttd_callstack_at", "ttd_mutating"),
            ("dk_ttd_page_at", "ttd_mutating"),
            ("dk_ttd_page_svg_at", "ttd_mutating"),
            ("dk_execute_command", "advanced"),
            ("dk_help", "advanced"),
            ("dk_dbgdata", "advanced"),
            ("dk_mobj", "advanced"),
        ],
    )
    def test_known_tier(self, tool, expected):
        assert get_tool_tier(tool) == expected
        assert (
            is_structured(tool)
            if expected == "structured"
            else is_ttd_mutating(tool)
            if expected == "ttd_mutating"
            else is_advanced(tool)
        )


# ---------------------------------------------------------------------------
# Predicates
# ---------------------------------------------------------------------------


class TestPredicates:
    def test_escape_hatch_only_dk_execute_command(self):
        assert is_escape_hatch("dk_execute_command") is True
        for tool in ROUTE_MAP:
            if tool == "dk_execute_command":
                continue
            assert is_escape_hatch(tool) is False, (
                f"{tool} should not be flagged as an escape hatch"
            )

    def test_mutates_debugger_only_ttd_seek(self):
        assert mutates_debugger("dk_ttd_seek") is True
        # ttd_*_at tools use a transient seek that is restored.
        for tool in (
            "dk_ttd_registers_at",
            "dk_ttd_callstack_at",
            "dk_ttd_page_at",
            "dk_ttd_page_svg_at",
        ):
            assert mutates_debugger(tool) is False, (
                f"{tool} should not be flagged as persistently mutating"
            )

    def test_requires_ttd_subset_of_known(self):
        for tool in (
            "dk_list_threads",
            "dk_lifetime_events",
            "dk_function_calls",
            "dk_ttd_mem_access",
            "dk_ttd_seek",
            "dk_ttd_calls",
            "dk_ttd_vis_info",
            "dk_ldttd",
            "dk_dump_ttd_events",
        ):
            assert requires_ttd(tool) is True, f"{tool} should require TTD"

    def test_requires_ttd_false_for_always_available(self):
        for tool in ("dk_server_status", "dk_get_registers", "dk_page_svg"):
            assert requires_ttd(tool) is False


# ---------------------------------------------------------------------------
# tools_by_tier
# ---------------------------------------------------------------------------


class TestToolsByTier:
    def test_returns_three_keys(self):
        out = tools_by_tier()
        assert set(out) == set(TIERS)

    def test_lists_are_sorted(self):
        out = tools_by_tier()
        for tier, tools in out.items():
            assert tools == sorted(tools), (
                f"{tier} list is not sorted: {tools}"
            )

    def test_no_overlap(self):
        out = tools_by_tier()
        flat = [t for ts in out.values() for t in ts]
        assert len(flat) == len(set(flat))


# ---------------------------------------------------------------------------
# description_for
# ---------------------------------------------------------------------------


class TestDescriptionFor:
    def test_adds_prefix_for_structured(self):
        out = description_for("dk_get_registers", "Read registers.")
        assert out.startswith("[structured] ")
        assert "Read registers." in out

    def test_adds_prefix_for_ttd_mutating(self):
        out = description_for("dk_ttd_seek", "Move TTD cursor.")
        assert out.startswith("[ttd-side-effect] ")
        assert "Move TTD cursor." in out

    def test_adds_prefix_for_advanced(self):
        out = description_for("dk_dbgdata", "Dump debugger data block.")
        assert out.startswith("[advanced] ")
        assert "Dump debugger data block." in out

    def test_idempotent_when_already_prefixed(self):
        first = description_for("dk_get_registers", "Read registers.")
        second = description_for("dk_get_registers", first)
        assert first == second

    def test_unknown_tool_raises(self):
        with pytest.raises(KeyError):
            description_for("dk_does_not_exist", "anything")


# ---------------------------------------------------------------------------
# annotations_for
# ---------------------------------------------------------------------------


class TestAnnotationsFor:
    def test_structured_annotation(self):
        ann = annotations_for("dk_get_registers")
        assert ann == {
            "tier": "structured",
            "requiresTtd": False,
            "mutatesDebugger": False,
            "isEscapeHatch": False,
        }

    def test_ttd_seek_annotation(self):
        ann = annotations_for("dk_ttd_seek")
        assert ann == {
            "tier": "ttd_mutating",
            "requiresTtd": True,
            "mutatesDebugger": True,
            "isEscapeHatch": False,
        }

    def test_ttd_registers_at_annotation(self):
        # ttd_*_at: requiresTtd, but does NOT mutate persistently
        ann = annotations_for("dk_ttd_registers_at")
        assert ann == {
            "tier": "ttd_mutating",
            "requiresTtd": True,
            "mutatesDebugger": False,
            "isEscapeHatch": False,
        }

    def test_execute_command_annotation(self):
        ann = annotations_for("dk_execute_command")
        assert ann == {
            "tier": "advanced",
            "requiresTtd": False,
            "mutatesDebugger": False,
            "isEscapeHatch": True,
        }

    def test_advanced_ttd_command_annotation(self):
        # dk_ttd_calls is a TTD-only command wrapper, advanced tier.
        ann = annotations_for("dk_ttd_calls")
        assert ann == {
            "tier": "advanced",
            "requiresTtd": True,
            "mutatesDebugger": False,
            "isEscapeHatch": False,
        }

    def test_annotations_keys(self):
        # Every annotation must have exactly the documented keys.
        for tool in ROUTE_MAP:
            ann = annotations_for(tool)
            assert set(ann) == {
                "tier",
                "requiresTtd",
                "mutatesDebugger",
                "isEscapeHatch",
            }, f"{tool} annotations drifted: {set(ann)}"
