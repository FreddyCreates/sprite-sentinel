"""Explicitly enabled public-facing *fixture replay*, isolated from owner API."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

FIXTURE = {
    "schema": "pocket-voice/judge-replay/1",
    "mode": "local-fixture",
    "connectorCertified": False,
    "receiptCertified": False,
    "steps": [
        {"label": "Review issues and pull requests", "epoch": 1, "state": "queued"},
        {"label": "Issue checkpoint saved", "epoch": 1, "state": "running"},
        {"label": "Interrupt: issues only", "epoch": 2, "state": "queued"},
        {"label": "Old response discarded", "epoch": 2, "state": "running"},
        {"label": "Resume from retained checkpoint", "epoch": 2, "state": "running"},
        {"label": "Local fixture receipt committed", "epoch": 2, "state": "complete"},
    ],
}
REPLAY = json.dumps(FIXTURE, separators=(",", ":"), ensure_ascii=True).encode()
PAGE = Path(__file__).with_name("judge_demo.html")

class JudgeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *_):
        pass

    def reply(self, status, payload, ctype="application/json", head=False):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                         "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        if not head:
            self.wfile.write(payload)

    def route(self, head=False):
        if self.path == "/":
            self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8", head)
        elif self.path == "/api/demo":
            self.reply(200, REPLAY, head=head)
        else:
            self.reply(404, b'{"error":"not found"}', head=head)

    def do_GET(self): self.route()
    def do_HEAD(self): self.route(True)
    def reject(self): self.reply(405, b'{"error":"read-only fixture"}')
    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_CONNECT = do_TRACE = reject


def create_server(port, *, enabled=False):
    if not enabled:
        raise ValueError("judge demo is disabled by default")
    # Deliberately no host override: publication is a separate hosting decision.
    return ThreadingHTTPServer(("127.0.0.1", port), JudgeHandler)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--enable-judge-demo", action="store_true", help="explicit local fixture opt-in")
    p.add_argument("--port", type=int, default=8081)
    a = p.parse_args()
    if not a.enable_judge_demo:
        p.error("requires explicit --enable-judge-demo")
    with create_server(a.port, enabled=True) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
