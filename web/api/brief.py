"""POST /api/brief — 기획안 파일에서 뽑은 글자를 받아 기획안 항목과 마케팅 질문 3개를 돌려준다."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # web/ 폴더의 panel_core.py
from panel_core import live_on, passcode_ok, read_brief  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if not live_on():
            return self._send(503, {"error": "이 주소에서는 AI로 읽지 않아요"})
        if not passcode_ok(str(body.get("passcode", ""))):
            return self._send(401, {"error": "시연 비밀번호가 맞지 않아요"})
        text = str(body.get("text", "")).strip()
        if len(text) < 20:
            return self._send(400, {"error": "기획안 글자를 읽지 못했어요"})
        try:
            out = read_brief(text, "ko" if body.get("market") == "ko" else "us")
        except Exception as e:
            return self._send(502, {"error": f"AI 호출 실패: {type(e).__name__}"})
        self._send(200, out)

    def _send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
