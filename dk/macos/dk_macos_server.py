"""
dk_macos_server.py — Mac-side daemon that serves dk-style JSON over HTTP
by reading a TTD .run file directly via pyTTD.  Intended to be a drop-in
backend for the existing dk-mcp wrapper when running on macOS without
the Windows dk.dll.

This is a sketch/scaffold — the pyTTD API surface is large; expand the
handlers as needed.
"""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

# pip install pyTTD
# Provide TTDReplay.dll + TTDReplayCPU.dll (copied from WinDbg Preview's
# amd64\\ttd\\ folder) in the same directory as this script, or set
# TTD_REPLAY_DLL_DIR.
try:
    import pyTTD  # type: ignore
except ImportError:
    print("pyTTD not installed. pip install pyTTD", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# One-time engine initialization
# ---------------------------------------------------------------------------

TRACE_PATH = os.environ.get("DK_TRACE_PATH", "/Users/me/traces/serpentine01.run")
HOST = os.environ.get("DK_HOST", "127.0.0.1")
PORT = int(os.environ.get("DK_PORT", "8080"))


def _open_trace():
    eng = pyTTD.ReplayEngine()
    eng.initialize(TRACE_PATH)
    return eng


_ENGINE = _open_trace()
_FIRST = _ENGINE.get_first_position()
_LAST = _ENGINE.get_last_position()


# ---------------------------------------------------------------------------
# JSON helpers — emit the same envelope shape as dk_server.cpp
# ---------------------------------------------------------------------------


def ok(request_id: int, data: dict) -> dict:
    return {
        "schemaVersion": "1.0",
        "requestId": str(request_id),
        **data,
    }


def capabilities_response() -> dict:
    """What dk_capabilities returns on Mac — declares isLiveDebug=false."""
    return {
        "server": {
            "name": "dk macos server (pyTTD)",
            "phase": 2,
            "version": "0.1.0",
            "host": HOST,
            "port": PORT,
            "uptimeMs": 0,
        },
        "session": {
            "isUsermode": True,        # pyTTD is user-mode only
            "isKernelmode": False,
            "isTTD": True,
            "isLiveDebug": False,      # ← the key Mac-specific flag
            "dumpFile": TRACE_PATH,
        },
        "capabilities": {
            "ttd":      {"available": True,  "operations": ["readOnly", "metadata"]},
            "usermode": {"available": True,  "operations": ["trace_info", "modules", "threads", "events"]},
            "kernelmode": {"available": False, "operations": []},
        },
        "routes": {
            "/api/server/status":        "ok",
            "/api/capabilities":         "ok",
            "/api/ttd/trace-info":       "ok",
            "/api/ttd/threads":          "ok",
            "/api/ttd/modules":          "ok",
            "/api/ttd/events/lifetime":  "ok",
            "/api/registers":            "disabled:requiresLiveDebug",
            "/api/callstack":            "disabled:requiresLiveDebug",
            "/api/page":                 "disabled:requiresLiveDebug",
            "/api/function-calls":       "ok",   # pyTTD can list them
            "/api/command/execute":      "disabled:requiresLiveDebug",
        },
    }


# ---------------------------------------------------------------------------
# Request handler
# ---------------------------------------------------------------------------


class DKHandler(BaseHTTPRequestHandler):
    request_id = 0

    def log_message(self, *a, **kw):
        pass  # silence access log

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, code: str, message: str, status: int = 400) -> None:
        self._send_json({
            "schemaVersion": "1.0",
            "error": {"code": code, "message": message, "status": status},
        }, status=status)

    def do_GET(self):
        DKHandler.request_id += 1
        rid = DKHandler.request_id
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query)

        try:
            if path == "/api/server/status":
                return self._send_json(ok(rid, {
                    "server": {
                        "running": True,
                        "host": HOST,
                        "port": PORT,
                        "uptimeMs": 0,
                    }
                }))

            if path == "/api/capabilities":
                return self._send_json(ok(rid, capabilities_response()))

            if path == "/api/ttd/trace-info":
                return self._send_json(ok(rid, {
                    "trace": {
                        "available": True,
                        "isTTD": True,
                        "dumpFile": TRACE_PATH,
                        "firstPos": {"major": str(_FIRST.major), "minor": _FIRST.minor},
                        "lastPos":  {"major": str(_LAST.major),  "minor": _LAST.minor},
                    }
                }))

            # The remaining live-debug routes are not available
            if path in ("/api/registers", "/api/callstack", "/api/page",
                        "/api/page/svg", "/api/command/execute"):
                return self._send_error(
                    "DK_OFFLINE_MODE",
                    f"{path} requires a live WinDbg session; this is a read-only "
                    f"Mac daemon backed by pyTTD. Replay the trace in WinDbg "
                    f"and run the dk.dll backend for full functionality.",
                    status=503,
                )

            return self._send_error("DK_NOT_FOUND", f"No route for {path}", status=404)

        except Exception as e:
            return self._send_error("DK_INTERNAL", f"{type(e).__name__}: {e}", status=500)


def main():
    print(f"dk_macos_server listening on http://{HOST}:{PORT}")
    print(f"Trace: {TRACE_PATH}")
    print(f"First pos: {_FIRST}  Last pos: {_LAST}")
    HTTPServer((HOST, PORT), DKHandler).serve_forever()


if __name__ == "__main__":
    main()
