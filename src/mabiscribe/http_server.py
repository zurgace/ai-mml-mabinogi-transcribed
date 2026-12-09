"""Local HTTP endpoint: POST a JSON request to /convert, get the JSON report back.

Run it as `mabiscribe-http`. Standard library only. Every request goes through mabiscribe.tool.run.
It reads and writes local files, so web pages in a browser must not be able to drive it:
- it binds to 127.0.0.1 by default;
- it accepts only Content-Type: application/json, which a page can send cross-origin only after a
  CORS preflight, and it never approves one;
- it rejects any Host header but localhost or 127.0.0.1, which blocks DNS rebinding.
"""
import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .tool import run

HOSTS = ("localhost", "127.0.0.1")
MAX_BODY = 1 << 20


class Handler(BaseHTTPRequestHandler):
    server_version = "mabiscribe"

    def do_POST(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        if host not in HOSTS:
            return self.reply(403, {"error": "the Host header must be localhost or 127.0.0.1"})
        if self.path != "/convert":
            return self.reply(404, {"error": "POST the request to /convert"})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Content-Type must be application/json"})
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.reply(411, {"error": "Content-Length is required"})
        if not 0 <= size <= MAX_BODY:
            return self.reply(413, {"error": f"the request must be at most {MAX_BODY} bytes"})
        try:
            request = json.loads(self.rfile.read(size))
        except ValueError as e:
            return self.reply(400, {"error": f"the body is not JSON: {e}"})
        result = run(request)
        self.reply(400 if "error" in result else 200, result)

    def do_GET(self):
        self.reply(405, {"error": "POST a JSON request to /convert"})

    do_OPTIONS = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_GET  # no CORS preflight is ever approved

    def reply(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def log_message(self, format, *args):
        sys.stderr.write(f"mabiscribe-http: {format % args}\n")


def make_server(host="127.0.0.1", port=8765):
    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    p = argparse.ArgumentParser(prog="mabiscribe-http",
                                description="Serve mabiscribe's JSON contract at http://127.0.0.1:PORT/convert.")
    p.add_argument("--host", default="127.0.0.1", help="address to bind (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=8765, help="port (default 8765)")
    a = p.parse_args(argv)
    httpd = make_server(a.host, a.port)
    print(f"mabiscribe-http: POST JSON to http://{a.host}:{httpd.server_port}/convert", file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
