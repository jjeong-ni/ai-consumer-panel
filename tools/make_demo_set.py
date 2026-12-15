"""QR로 들어온 사람들이 공개 주소에서 눌러 볼 '미리 돌려 둔 결과'를 만든다 (Claude 구독, API 요금 없음).

panel_core.run_panel 을 그대로 쓰고, AI 호출만 `claude -p`(구독 로그인)로 바꾼다. 결과는 web/data/demo_results.json 에 덧붙인다.
이미 있는 컨셉(시장+이름+질문이 같은 것)은 건너뛰므로 끊겨도 다시 실행하면 이어서 한다.

  python -P -X utf8 tools/make_demo_set.py --limit 1   # 1개만 시험
  python -P -X utf8 tools/make_demo_set.py             # 전부
"""
import argparse, json, os, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "data" / "demo_results.json"
ap = argparse.ArgumentParser()
ap.add_argument("--limit", type=int)
ap.add_argument("--k", type=int, default=8, help="팀당 가상 소비자 수")
ap.add_argument("--plans", action="store_true", help="web/samples 가상 기획안 6개(타깃·성분·효능 포함)를 저장 결과에 더한다")
ap.add_argument("--redo", action="store_true", help="팀당 k명보다 적은 저장 결과를 k명으로 다시 돌려 그 자리에 바꿔 넣는다")
ap.add_argument("--age", action="store_true", help="가상 기획안 6개를 나이대별 패널로 돌려 저장한다(이미 있는 제품은 건너뜀)")
args = ap.parse_args()

ENV = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}   # API 키로 새지 않게
CLAUDE = shutil.which("claude")
EMPTY = tempfile.mkdtemp(prefix="panel_")
st = json.loads(subprocess.run([CLAUDE, "auth", "status"], env=ENV, capture_output=True, text=True, encoding="utf-8").stdout)
if st.get("authMethod") != "claude.ai":
    sys.exit("구독 로그인이 아님 → claude auth login --claudeai")


class LocalClaude:
    def __init__(self):
        self.beta = NS(messages=NS(create=self.create))

    def create(self, *, model, system, messages, output_config, **_):
        for attempt in range(2):
            p = subprocess.run([CLAUDE, "-p", "--model", model, "--effort", output_config["effort"], "--safe-mode", "--tools", "",
                                "--no-session-persistence", "--output-format", "json", "--system-prompt", system,
                                "--json-schema", json.dumps(output_config["format"]["schema"])],
                               env=ENV, capture_output=True, text=True, encoding="utf-8", timeout=180,
                               input=messages[0]["content"], cwd=EMPTY)
            try:
                r = json.loads(p.stdout)
                if not r.get("is_error") and r.get("structured_output"):
                    return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(r["structured_output"]))])
            except json.JSONDecodeError:
                pass
            print("   ! 재시도", (p.stdout or p.stderr)[:200])
        raise RuntimeError("claude 호출 실패")


sys.modules.setdefault("anthropic", NS(Anthropic=LocalClaude))
sys.path.insert(0, str(ROOT / "web"))
import panel_core  # noqa: E402
panel_core.anthropic = NS(Anthropic=LocalClaude)

KO, US = "ko", "us"
CONCEPTS = [   # (시장, 컨셉, 카테고리, 용량, 가격, 질문)
    (KO, "홈케어 디바이스 사용 후 피부 진정을 위한 아줄렌 앰플", "앰플", "30ml", 35000, "이 제품을 구매하지 않는다면 그 이유는 무엇인가요?"),
    (KO, "백탁 없는 무기자차 톤업 선크림", "선케어", "50ml", 24000, "선크림을 고를 때 이 제품에서 가장 걱정되는 점은 무엇인가요?"),
    (KO, "약산성 저자극 젤 클렌저", "클렌저", "200ml", 16000, "지금 쓰는 클렌저 대신 이 제품으로 바꿀 의향이 있나요?"),
    (KO, "레티놀 처음 쓰는 사람을 위한 0.1% 나이트 세럼", "세럼", "30ml", 42000, "레티놀을 처음 쓸 때 가장 걱정되는 점은 무엇인가요?"),
    (KO, "비건 어성초 진정 토너패드", "토너패드", "70매", 22000, "토너패드 한 장에 가장 기대하는 것은 무엇인가요?"),
    (KO, "시어버터 고보습 장벽 크림", "크림", "80ml", 38000, "여름에도 이 크림을 쓸 수 있을 것 같나요?"),
    (KO, "비타민C 15% 브라이트닝 앰플", "앰플", "20ml", 29000, "이 가격과 용량이 적당하다고 느끼나요?"),
    (KO, "향 없는 민감성 전용 수분 미스트", "미스트", "100ml", 18000, "미스트를 잘 안 쓰게 된다면 그 이유는 무엇인가요?"),
    (KO, "펩타이드 프리미엄 아이크림", "아이크림", "15ml", 68000, "이 가격이라면 어떤 효과를 기대하나요?"),
    (KO, "시카 진정 시트 마스크", "마스크팩", "10매", 15000, "이 마스크팩을 언제 쓰고 싶나요?"),
    (KO, "바르는 순간 쿨링되는 모공 수렴 토너", "토너", "250ml", 21000, "이 제품의 광고 문구로 가장 끌리는 표현은 무엇인가요?"),
    (US, "Mineral SPF 50 tinted sunscreen, no white cast", "sunscreen", "50ml", 32, "What would stop you from buying it?"),
    (US, "Niacinamide 10% pore-refining serum", "serum", "30ml", 24, "Does the price feel fair for what it promises?"),
    (US, "Gentle oat milk cream cleanser for sensitive skin", "cleanser", "150ml", 18, "Would you switch from your current cleanser? Why or why not?"),
    (US, "Retinal night cream for first-time retinoid users", "moisturizer", "50ml", 68, "What worries you most about trying it?"),
    (US, "Hyaluronic acid hydrating toner", "toner", "200ml", 26, "Is this a must-have or something you would skip?"),
]

data = json.load(open(OUT, encoding="utf-8")) if OUT.exists() else []
key = lambda p: (p.get("market", "us"), p["product_name"], p.get("question", ""), p.get("axis") or "skin")
have = {key(d["product"]) for d in data}
done = 0
if args.redo:   # 기존 저장 결과(12/10 것 포함)를 같은 제품·질문으로 다시 돌린다
    for i, d in enumerate(data):
        if min(len(v) for v in d["results"].values()) >= args.k: continue
        if args.limit is not None and done >= args.limit: break
        t = time.time(); print(f"- (다시) {d['product']['product_name'][:40]} …", flush=True)
        results = panel_core.run_panel(d["product"], args.k, True, d["product"].get("market", "us"))
        if not all(results.values()): print("   ! 빈 답이 있어 그대로 둠"); continue
        data[i] = {"product": d["product"], "results": results, "time": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "model": panel_core.MODEL}
        json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        done += 1; print(f"   바꿈 ({time.time() - t:.0f}초, 팀당 {min(len(v) for v in results.values())}명)", flush=True)
if args.plans or args.age:   # 가상 기획안 6개: 화면에서 파일을 넣었을 때와 같은 모양(제품명 (카테고리 용량) + brief)
    sys.path.insert(0, str(ROOT / "tools")); from make_sample_briefs import PLANS
    for pl in PLANS:
        product = {"market": KO, "product_name": f"{pl['name']} ({pl['cat']} {pl['vol']})", "brand_name": "뉴브랜드", "question": pl["hyp"][0], "price_krw": pl["price"],
                   "brief": {"target": pl["target"], "ingredients": pl["ingredients"], "texture": pl["texture"], "claim": pl["claim"], "diff": pl["diff"]}}
        product["axis"] = "age" if args.age else "skin"   # axis 가 있으면 합친 패널(12/15 이후) 결과 → 근거 리뷰 수를 합친 수로 보여 준다
        if args.age:
            if any(d["product"].get("axis") == "age" and d["product"]["product_name"].startswith(pl["name"]) for d in data): continue
        elif key(product) in have: continue
        t = time.time(); print(f"- (기획안) {pl['theme']} {pl['name']} …", flush=True)
        results = panel_core.run_panel(product, args.k, True, KO, product.get("axis", "skin"))
        if not all(results.values()): print("   ! 빈 답이 있어 저장 안 함"); continue
        data.append({"product": product, "results": results, "time": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "model": panel_core.MODEL})
        json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        have.add(key(product)); print(f"   저장 ({time.time() - t:.0f}초)", flush=True)
if args.age or args.plans: print("끝:", len(data), "개"); sys.exit()
for m, idea, cat, vol, price, q in CONCEPTS:
    product = {"market": m, "product_name": f"{idea} ({cat} {vol})", "brand_name": "뉴브랜드" if m == KO else "NewBrand", "question": q,
               **({"price_krw": price} if m == KO else {"price_usd": price})}
    if key(product) in have:
        continue
    if args.limit is not None and done >= args.limit:
        break
    t = time.time(); print(f"- {idea} …", flush=True)
    results = panel_core.run_panel(product, args.k, True, m)
    if not all(results.values()):
        print("   ! 빈 답이 있어 저장 안 함"); continue
    data.append({"product": product, "results": results, "time": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "model": panel_core.MODEL})
    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    done += 1; print(f"   저장 ({time.time() - t:.0f}초, 지금 {len(data)}개)", flush=True)
print("끝:", len(data), "개")
