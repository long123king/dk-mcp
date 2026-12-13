# Tests

Pytest suite for the dk MCP wrapper. **552 tests (503 run, 49 skipped), 0 failures**.

## Quick start

```bash
# 1. Create a venv (Python 3.10+ required — wrapper uses @dataclass(slots=True))
python3.12 -m venv .venv
.venv/bin/pip install -r dk/tests/requirements-dev.txt

# 2. Run the full suite
.venv/bin/pytest

# 3. Or run just one file / class
.venv/bin/pytest dk/tests/test_schemas.py
.venv/bin/pytest dk/tests/test_smoke.py::TestTtdPosition
.venv/bin/pytest dk/tests/test_server_helpers.py

# 4. With coverage
.venv/bin/pip install pytest-cov
.venv/bin/pytest --cov=dk.mcp --cov-report=term-missing
```

## What's covered

| File | Tests | What it covers |
|---|---|---|
| `test_schemas.py` | 140 | All `to_query_params()` / `to_windbg_command()` outputs, route/mode maps, `compute_advertised_tools`, envelope shapes |
| `test_tiers.py` | 45 | Tier classification, predicate helpers, and runtime tier resources |
| `test_arch_awareness.py` | 51 | 32-bit pointer-size detection and arch-aware address validation |
| `test_http_client.py` | 134 | GET request shapes, POST→GET 405 fallback, TTD position params, ~80 subcommand wrappers, error envelopes, capabilities probe |
| `test_server.py` | 25 | All 106 tools registered with FastMCP, mode-tag consistency |
| `test_server_helpers.py` | 22 | Env-var helpers, `safe_call` envelope conversion, `TOOL_REGISTRY` integrity, generated wrapper signatures |
| `test_client_registry.py` | 23 | `SUBCOMMAND_REGISTRY` integrity, auto-generated method signatures, required-string auto-validation, hand-written overrides preserved |
| `test_smoke.py` | 112 | End-to-end invocation of every tool (the 49 with required args are skipped here and covered in `test_http_client.py`) |

## Mock strategy

The `mcp` SDK is stubbed in `conftest.py` so we don't need to install its
full dependency tree (Pydantic v1, FastAPI, sse-starlette). The stub
collects `.tool()` / `.resource()` / `.prompt()` registrations for inspection.

HTTP calls are mocked with **respx** at the httpx transport level. Tests
assert on the request URL, method, and JSON body — never on internal
state.

## Why some tools are skipped in `test_smoke.py`

Tools with required arguments (`dk_sid`, `dk_strings`, `dk_vad`, etc.) are
covered by parametrized tests in `test_http_client.py`. The smoke test
exists to catch regressions in the no-arg path.
