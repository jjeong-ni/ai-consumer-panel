"""POST /api/panel  — 제품 컨셉을 받아 패널 4개 + 대조군을 부르고, GitHub에 기록한다."""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # web/ 폴더의 panel_core.py
from panel_core import PERSONAS_KO, compare_panel, passcode_ok, run_panel, save_run  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if not passcode_ok(str(body.get("passcode", ""))):
            return self._send(401, {"error": "시연 비밀번호가 맞지 않아요"})
        market = "ko" if body.get("market") == "ko" else "us"   # 한국판(원화) / 세포라판(달러)
        if market == "ko" and not PERSONAS_KO:
            return self._send(400, {"error": "한국판 페르소나(data/personas_ko.json)가 아직 없어요"})
        if body.get("mode") == "compare":   # 선택형 비교: 기획안 2~4개
            plans = []
            for pl in (body.get("plans") or [])[:4]:
                if not isinstance(pl, dict) or not str(pl.get("product_name", "")).strip():
                    continue
                bf = pl.get("brief") if isinstance(pl.get("brief"), dict) else {}
                plans.append({"product_name": str(pl["product_name"])[:200],
                              "brief": {k: str(bf.get(k, "")).strip()[:150] for k in ("target", "ingredients", "texture", "claim", "diff") if str(bf.get(k, "")).strip()}})
            if len(plans) < 2:
                return self._send(400, {"error": "비교하려면 기획안이 2개 이상 필요해요"})
            k = max(1, min(10, int(body.get("k", 8))))
            t0 = time.time()
            try:
                votes = compare_panel(plans, k, bool(body.get("with_control", True)), market)
            except Exception as e:
                return self._send(502, {"error": f"AI 호출 실패: {type(e).__name__}"})
            return self._send(200, {"mode": "compare", "plans": plans, "votes": votes, "seconds": round(time.time() - t0, 1)})
        product = {
            "market": market,
            "product_name": str(body.get("product_name", ""))[:400],
            "brand_name": str(body.get("brand_name", ""))[:60],
        }
        # 기획안: 타깃·핵심 성분·제형·핵심 효능·차별점 (각 150자까지)
        bf = body.get("brief") if isinstance(body.get("brief"), dict) else {}
        brief = {k: str(bf.get(k, "")).strip()[:150] for k in ("target", "ingredients", "texture", "claim", "diff")}
        brief = {k: v for k, v in brief.items() if v}
        if brief:
            product["brief"] = brief
        q = str(body.get("question", "")).strip()[:200]
        if q:
            product["question"] = q
        if market == "ko":
            product["price_krw"] = int(float(body.get("price_krw", 0) or 0))
        else:
            product["price_usd"] = float(body.get("price_usd", 0) or 0)
        if not product["product_name"]:
            return self._send(400, {"error": "제품 컨셉을 입력하세요"})
        k = max(1, min(10, int(body.get("k", 8))))
        t0 = time.time()
        try:
            results = run_panel(product, k, bool(body.get("with_control", True)), market)
        except Exception as e:
            return self._send(502, {"error": f"AI 호출 실패: {type(e).__name__}"})
        saved = None
        try:
            saved = save_run(product, results, str(body.get("tester", "")))
        except Exception as e:
            saved = f"error:{type(e).__name__}"
        self._send(200, {"product": product, "results": results, "seconds": round(time.time() - t0, 1), "saved": saved})

    def _send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
