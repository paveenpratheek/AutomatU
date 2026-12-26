import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from .config import data_dir, desk

NAMES = {"knowledge-desk": "Knowledge Desk", "resume-maker": "Resume Maker"}
slug = sys.argv[2]
token = json.loads((data_dir() / "secrets" / "tokens.json").read_text())["automatu"]
SAYS = {"/.well-known/agent-card.json": {"name": NAMES[slug]}, "/knowledge/desks": {"desks": []}, "/knowledge/tracking": {"tracked": []},
        "/knowledge/canvases": {"canvases": [{"canvas": "One"}, {"canvas": "Two"}]}}


class Desk(BaseHTTPRequestHandler):
    def do_GET(self):
        may = self.path.startswith("/.well-known") or self.headers.get("authorization") == f"Bearer {token}"
        self.send_response(200 if may and self.path in SAYS else 401 if not may else 404)
        self.end_headers()
        self.wfile.write(json.dumps(SAYS.get(self.path, {}) if may else {}).encode())

    def log_message(self, *a):
        pass


server = HTTPServer(("127.0.0.1", desk(slug).port), Desk)
print(f"the stand-in for {NAMES[slug]} is up")
server.serve_forever()
