# Contributing

Thanks for your interest in **dk-mcp**! This document explains how to
set up a development environment, run the test suite, and submit a change.

## Code of conduct

By participating, you agree to abide by the project's code of conduct: be
respectful, assume good faith, and focus on the technical question.

## Development setup

```bash
git clone https://github.com/long123king/dk-mcp.git
cd dk-mcp
python3.12 -m venv .venv
.venv/bin/pip install -r dk/tests/requirements-dev.txt
```

Python 3.10 or newer is required. The wrapper uses
`@dataclass(slots=True)` and modern type-hint syntax that older
interpreters cannot parse.

## Running the tests

```bash
.venv/bin/pytest                                # full suite
.venv/bin/pytest --cov=dk.mcp --cov-report=term-missing  # with coverage
.venv/bin/pytest dk/tests/test_tiers.py         # tier system only
```

The test harness stubs the `mcp` SDK so we don't need to install its
full dependency tree (Pydantic v1, FastAPI, sse-starlette). HTTP calls
are mocked with `respx` at the httpx transport level. See
[`dk/tests/README.md`](dk/tests/README.md) for the full breakdown.

## Repository layout

| Path                    | Purpose                                                     |
|-------------------------|-------------------------------------------------------------|
| `dk/mcp/server.py`      | FastMCP entrypoint, `TOOL_REGISTRY`, tool registration      |
| `dk/mcp/dk_http_client.py` | httpx wrapper, POST→GET fallback                          |
| `dk/mcp/routes.py`      | `ROUTE_MAP`, `ROUTE_MODE`, mode-tag helpers                 |
| `dk/mcp/tiers.py`       | tier classification (`structured` / `ttd_mutating` / `advanced`) |
| `dk/mcp/models.py`      | per-tool `Args` dataclasses                                  |
| `dk/mcp/envelope.py`    | success / error / capabilities envelopes                    |
| `dk/mcp/schemas.py`     | re-exports                                                  |
| `dk/mcp/pyproject.toml` | package definition (runtime install)                        |
| `dk/tests/`             | pytest suite                                                |
| `dk/docs/`              | design notes                                                |
| `dk/macos/`             | macOS local-server shim for end-to-end testing              |
| `dk/patches/`           | out-of-tree patches against the upstream C++ `dk` repo      |

## Adding a new tool

The wrapper is data-driven. Most new tools are one line.

### 1. Add the route to `ROUTE_MAP` in `dk/mcp/routes.py`

```python
ROUTE_MAP["dk_my_new_tool"] = "/api/my/route"
```

### 2. Add the client method in `dk/mcp/dk_http_client.py`

Either as a hand-written method (preferred for non-trivial cases) or as
an entry in `SUBCOMMAND_REGISTRY` that auto-generates a method from a
small `Args` dataclass.

```python
# Hand-written
def my_new_tool(self, *, foo: str) -> dict[str, Any]:
    endpoint = ROUTE_MAP["dk_my_new_tool"]
    data = self._request(endpoint, params={"foo": foo})
    return normalize_success(data, endpoint=endpoint)

# Auto-generated
SUBCOMMAND_REGISTRY["my_new_tool"] = MyNewToolArgs
```

### 3. Add a row to `TOOL_REGISTRY` in `dk/mcp/server.py`

```python
TOOL_REGISTRY.append((
    "dk_my_new_tool", "my_new_tool",
    "What this tool does.",
    [_p("foo", str, _REQUIRED)],
))
```

The tier classification is automatic: tools that target a structured
backend route become `structured`; tools in the explicit TTD-mutating
list become `ttd_mutating`; everything else becomes `advanced`. See
`dk/mcp/tiers.py` for the rules.

### 4. Add tests

Add a request-shape assertion to `dk/tests/test_http_client.py` and (if
it's an auto-generated command wrapper) to the `TestPhaseBCommands`
parametrize. Add an `Args` rendering test to `dk/tests/test_schemas.py`
if you introduced a new dataclass.

## Adding a new tier

The tier system is intentionally small. To add a fourth tier:

1. Add the constant to `TIERS` and the prefix to `TIER_PREFIX` in
   `dk/mcp/tiers.py`.
2. Add the classification rule in `_build_tool_tier()`.
3. Add the description-prefix branch in `description_for()` and
   annotations in `annotations_for()`.
4. Update `dk/tests/test_tiers.py` to cover the new tier and run the
   suite to confirm everything else still passes.

## Style

- Follow the existing code style (PEP 8, type hints everywhere).
- Avoid adding new dependencies unless absolutely required. The runtime
  dependency set is `httpx` and the `mcp` SDK only.
- Don't commit the `.venv/` directory.
- Keep the public tool names stable. The list of 106 tools is part of
  the contract with clients.

## Pull requests

- Branch from `main`.
- Keep changes focused. One logical change per PR.
- Make sure `pytest` passes locally before pushing.
- If you change the public tool surface, update the tier test
  (`dk/tests/test_tiers.py`) and the `dk/mcp/README.md` accordingly.
- Reference any related issue in the PR description.

## Reporting issues

Use the GitHub issue templates under `.github/ISSUE_TEMPLATE/`. Include:

- the dk backend version (`dk_server_status` payload)
- the wrapper version
- a minimal reproduction (which tool, which arguments, what you got,
  what you expected)
- the relevant `dk` log lines if available
