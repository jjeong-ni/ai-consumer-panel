"""GET /api/runs  — GitHub runs/ 폴더에 쌓인 테스트 기록 목록."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
from _panel import list_runs, storage_on  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        data = json.dumps({"storage": storage_on(), "runs": list_runs()}, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "s-maxage=30")
        self.end_headers()
        self.wfile.write(data)
