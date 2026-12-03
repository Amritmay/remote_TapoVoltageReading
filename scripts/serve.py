"""Serve docs/ at http://127.0.0.1:8000 (works even when the launcher's cwd is unreadable)."""
import functools
import http.server
import os
import sys

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # always serve fresh files while developing
        super().end_headers()


handler = functools.partial(NoCacheHandler, directory=os.path.normpath(DOCS))
print(f"Serving {os.path.normpath(DOCS)} at http://127.0.0.1:{port}", flush=True)
http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
