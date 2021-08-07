"""Loopback service for local Kinweave workspaces."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import BoundedSemaphore

from kinweave.inference import assessment
from kinweave.native import MAX_REQUEST, ROOT, NativeError, call

WEB = ROOT / "web"
DEMO = ROOT / "examples/fern-vale.json"
EXPLICIT_ASSETS = {
    "/": (WEB / "index.html", "text/html; charset=utf-8"),
    "/mark.svg": (WEB / "mark.svg", "image/svg+xml"),
    "/style.css": (WEB / "style.css", "text/css; charset=utf-8"),
    "/demo.json": (DEMO, "application/json; charset=utf-8"),
}


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    slots = BoundedSemaphore(8)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        request.close()


class LocalHandler(BaseHTTPRequestHandler):
    server_version = "Kinweave"
    sys_version = ""

    def setup(self):
        self.request.settimeout(15)
        super().setup()

    def log_message(self, format, *args):
        # URLs and values may contain private identifiers.
        return

    @property
    def host(self):
        return f"127.0.0.1:{self.server.server_port}"

    def _send(self, status, payload, media_type):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status, value):
        self._send(status, json.dumps(value, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8")

    def _valid_host(self):
        if self.headers.get_all("Host") != [self.host]:
            self._json(403, {"error": "Open the workspace at its 127.0.0.1 address"})
            return False
        return True

    def do_GET(self):
        if not self._valid_host():
            return
        asset = EXPLICIT_ASSETS.get(self.path)
        if not asset and re.fullmatch(r"/assets/[a-z][a-z0-9_-]*\.js", self.path):
            asset = WEB / "dist" / Path(self.path).name, "text/javascript; charset=utf-8"
        if not asset or not asset[0].is_file():
            self._json(404, {"error": "Resource unavailable"})
            return
        self._send(200, asset[0].read_bytes(), asset[1])

    def do_POST(self):
        if not self._valid_host():
            return
        if self.path not in {"/api/native", "/api/assessment"}:
            self._json(404, {"error": "Resource unavailable"})
            return
        if (self.headers.get_all("Origin") != [f"http://{self.host}"]
                or self.headers.get_all("X-Kinweave") != ["1"]):
            self._json(403, {"error": "Request must come from the local workspace"})
            return
        lengths = self.headers.get_all("Content-Length") or []
        if (self.headers.get("Content-Type") != "application/json"
                or self.headers.get("Transfer-Encoding") or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,7}", lengths[0])):
            self._json(400, {"error": "Expected a bounded JSON request"})
            return
        count = int(lengths[0])
        if not 0 < count <= MAX_REQUEST:
            self._json(413, {"error": "Request exceeds the supported size"})
            return
        try:
            value = json.loads(self.rfile.read(count))
            if not isinstance(value, dict):
                raise ValueError("Expected a request object")
            if self.path == "/api/native":
                result = call(value)
            else:
                if set(value) != {"answers", "population"} or not isinstance(value["population"], str):
                    raise ValueError("Invalid assessment request")
                result = assessment(value["answers"], value["population"])
        except NativeError as exc:
            self._json(422, {"error": str(exc)})
            return
        except (ValueError, RecursionError, TimeoutError):
            self._json(422, {"error": "Invalid or incomplete request"})
            return
        self._json(200, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not (WEB / "dist/main.js").is_file():
        parser.exit(2, "Build Kinweave first with make build.\n")
    with LocalServer(("127.0.0.1", args.port), LocalHandler) as server:
        print(f"Kinweave is listening at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever(poll_interval=.3)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
