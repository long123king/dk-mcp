# Changelog

All notable changes to **dk-mcp** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] — 2026-12-13

### Added
- Four new structured tools covering the remaining dk HTTP routes:
  `dk_page_render` (`/api/page/render`), `dk_page_render_code`
  (`/api/page/render/code`), `dk_page_render_data`
  (`/api/page/render/data`), and `dk_model` (`/api/model`). All four are
  session-general (`ok` mode tag).
- Three-tier tool classification (`structured`, `ttd_mutating`, `advanced`)
  via `dk/mcp/tiers.py`, surfaced through:
  - description prefix on every registered tool
  - MCP `annotations` (`tier`, `requiresTtd`, `mutatesDebugger`, `isEscapeHatch`)
  - runtime resources `dk://tools/structured`, `dk://tools/advanced`,
    `dk://tools/by-tier`
- Two tier-guidance prompts: `prefer-structured-tools` and
  `triage-readonly-vs-side-effect`
- Repository metadata for publishing on GitHub:
  - `LICENSE` (MIT)
  - top-level `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`
  - issue / PR templates, codeowners, security policy
  - 41-test `test_tiers.py` suite

### Changed
- `dk/mcp/tiers.py`: structured-route inference now reuses
  `routes.STRUCTURED_ROUTES`, so the tier map and route registry cannot
  drift
- `dk/mcp/server.py`: tool registration now applies tier description and
  annotations; `_register_all_tools` is robust against both the real
  FastMCP and the test stub
- `dk/mcp/README.md`: documents the new tier system and resource / prompt
  layout
- `dk/tests/test_server.py`: added tier-prefix and tier-resource assertions

### Fixed
- `dk/tests/test_smoke.py`: `dk_ttd_mem_access` is now correctly listed
  among tools with required arguments
- `dk/tests/test_http_client.py`: removed an incorrect parametrize entry
  for `dk_ttd_mem_access` (it is a structured route, not a command-backed
  wrapper)

## [0.1.0] — 2026-06-14

### Added
- Initial 102-tool wrapper covering the dk `!dk` subcommand surface and
  the v1 / second-wave / TTD-position structured routes
- FastMCP entrypoint with stdio / SSE / streamable-HTTP transports
- Per-tool `Args` dataclasses (`models.py`) with `to_query_params()` and
  `to_windbg_command()` renderers
- `dk_http_client.py` with POST→GET fallback for older backends
- `compute_advertised_tools()` filtering by session mode flags
- 32-bit target detection with arch-aware address validation
- Test harness: in-test `mcp` SDK stub, `respx`-mocked HTTP transport,
  475-test suite covering schemas, routes, registry, smoke
- 32-bit support design doc and command-prioritization design doc
- macOS local-server shim (using `TTDReplay*.dll` shipped with WinDbg
  Preview) for end-to-end testing without Windows

[Unreleased]: https://github.com/long123king/dk-mcp/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/long123king/dk-mcp/releases/tag/v0.2.0
[0.1.0]: https://github.com/long123king/dk-mcp/releases/tag/v0.1.0
