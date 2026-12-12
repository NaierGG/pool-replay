"""Serve the board and its data, standard library only.

    python3 -m replay serve            # http://127.0.0.1:8788

Routes
    /                    the dashboard (same renderer as the exported file)
    /api/study           aggregate study
    /api/pools           every replayed pool, metrics only (no series)
    /api/pools/<address> one pool, with its series
    /api/brief.md        the Markdown brief
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import brief as brief_mod
from . import export


def serve(study: dict, host: str = "127.0.0.1", port: int = 8788) -> None:
    page = export.render(study).encode("utf-8")
    pools = {p["address"]: p for p in study["pools"]}
    metrics_only = [
        {k: v for k, v in p.items() if k not in ("series",)} for p in study["pools"]
    ]

    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: bytes, content_type: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("content-type", content_type)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 - http.server API
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                self._send(page, "text/html; charset=utf-8")
            elif path == "/api/study":
                self._send(json.dumps(study["study"]).encode(), "application/json")
            elif path == "/api/pools":
                self._send(json.dumps(metrics_only).encode(), "application/json")
            elif path.startswith("/api/pools/"):
                address = path.rsplit("/", 1)[-1]
                pool = pools.get(address)
                if not pool:
                    self._send(b'{"error":"no such pool"}', "application/json", 404)
                else:
                    self._send(json.dumps(pool).encode(), "application/json")
            elif path == "/api/brief.md":
                self._send(brief_mod.render(study).encode(), "text/markdown; charset=utf-8")
            else:
                self._send(b'{"error":"not found"}', "application/json", 404)

        def log_message(self, *args) -> None:  # keep the terminal quiet
            pass

    print(f"Pool Replay on http://{host}:{port}  ·  {len(study['pools'])} pools  ·  api at /api/study")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
