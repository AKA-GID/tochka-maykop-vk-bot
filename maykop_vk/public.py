"""Read-only loopback endpoint for the resident map."""
import argparse
import json
import sqlite3
from contextlib import closing, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .reports import public_reports


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/api/reports":
            return self.send_error(404)
        try:
            with closing(sqlite3.connect(self.server.uri, uri=True)) as db:
                body = json.dumps(public_reports(db, self.server.group), ensure_ascii=False).encode()
        except sqlite3.Error:
            return self.send_error(503)
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(body)


def server(path, group, port=8765, *, bind="127.0.0.1"):
    http = ThreadingHTTPServer((bind, port), Handler)
    http.uri = Path(path).resolve().as_uri() + "?mode=ro"
    http.group = group
    return http


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument("group", type=int)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bind", default="127.0.0.1", choices=("127.0.0.1", "0.0.0.0"))
    args = parser.parse_args()
    with server(args.database, args.group, args.port, bind=args.bind) as http:
        http.serve_forever()
