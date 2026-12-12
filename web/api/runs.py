"""GET /api/runs  — GitHub runs/ 폴더에 쌓인 테스트 기록 목록."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # web/ 폴더의 panel_core.py
from panel_core import list_runs, live_on, storage_on  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        quick = "only=live" in self.path   # 화면이 처음 열릴 때: AI를 부를 수 있는지만 빨리(기록 목록은 느리다)
        data = json.dumps({"live": live_on(), "storage": storage_on(), "runs": [] if quick else list_runs()}, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "s-maxage=30")
        self.end_headers()
        self.wfile.write(data)
