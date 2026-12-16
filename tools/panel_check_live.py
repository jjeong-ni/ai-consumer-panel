"""지금 대시보드가 쓰는 패널(리뷰 합친 패널·나이대 패널)을 실제 리뷰로 채점한다. Claude 구독으로만 부른다(API 키 없음).

  python -P -X utf8 tools/panel_check_live.py --plan        # 몇 번 부를지만 보기 (AI 0회)
  python -P -X utf8 tools/panel_check_live.py --fake DIR    # 가짜 답으로 흐름 점검 (AI 0회)
  python -P -X utf8 tools/panel_check_live.py               # 실제 채점. 끊겨도 이어서 실행

- 프롬프트·형식은 web/panel_core.py 의 ask_panel 을 그대로 부른다(한국어·원화). 팀당 5명, 이름·브랜드·가격만 입력(앞선 채점과 같은 조건).
- 합친 패널: 앞선 채점의 20칸 중 중성을 뺀 칸(합친 패널에 중성이 없다). 정답 = 세포라 holdout 20%.
- 나이대 패널: 나이를 밝힌 리뷰가 네 나이대 모두 많은 제품 6개. 이 제품들의 리뷰를 뺀 나머지로 카드를 새로 만들어 쓴다(정답을 미리 보지 않게).
- 별점: 평균 오차(MAE). 관심사: 주제 언급 비중이 실제와 얼마나 다른지(JS 거리, 0이면 같음). 답은 한국어, 정답은 영어라 낱말 규칙을 따로 둔다.
  말투 유사도는 언어가 달라 재지 않는다.
"""
import argparse, json, os, random, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np, pandas as pd
from scipy.spatial.distance import jensenshannon

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--plan", action="store_true"); ap.add_argument("--fake"); ap.add_argument("--limit", type=int)
args = ap.parse_args()
OUT = Path(args.fake).resolve() if args.fake else ROOT / "results"
OUT.mkdir(parents=True, exist_ok=True)
if args.fake and OUT == ROOT / "results":
    sys.exit("가짜 답은 results/ 에 저장할 수 없음")
K, N_AGE, KRW = 5, 6, 1400   # 원화는 1달러 = 1,400원으로 어림

sys.path[:0] = [str(ROOT / "web"), str(ROOT / "tools")]
sys.modules.setdefault("anthropic", NS(Anthropic=object))
import panel_core as pc   # noqa: E402
import age_personas as ages   # noqa: E402

ASPECTS_KO = {
    "주름·탄력": r"주름|탄력|탱탱|처짐|처지|팽팽|노화|안티에이징",
    "여드름·트러블": r"여드름|트러블|뾰루지|뒤집|블랙헤드|화이트헤드|좁쌀",
    "보습·건조": r"보습|촉촉|건조|수분|당기|당김|땅기|땅김|각질|속건",
    "유분·번들거림": r"유분|번들|기름|피지|개기름",
    "자극·민감": r"자극|민감|예민|따가|따갑|화끈|붉|빨개|가려|간지",
    "잡티·피부 톤": r"잡티|기미|색소|미백|피부 ?톤|톤이|톤도|광채|윤기|윤광|칙칙|환해|맑아|안색",
    "모공·피부 결": r"모공|피부 ?결|결이|결도|매끈|매끄|부드러|보들",
    "눈가": r"눈가|눈 ?밑|눈두덩|아이크림|다크서클|눈에",
    "향": r"향이|향은|향도|향기|냄새|무향|향료|향 ",
    "흡수·가벼움": r"흡수|가벼|가볍|산뜻|끈적|스며",
}
assert list(ASPECTS_KO) == list(ages.ASPECTS)


def share(texts, rules):
    t = pd.Series(list(texts)); v = np.array([t.str.contains(r, case=False, regex=True).sum() for r in rules.values()], float)
    return v / v.sum()


# ---------- 채점할 칸 ----------
jobs, real, base_of = {}, {}, {}   # 키 = "판|제품|팀"
L = pd.read_csv(ROOT / "results" / "reviews_labeled.csv", low_memory=False).dropna(subset=["review_text", "skin_type", "rating"])
hold = L[L.split == "holdout"]
old = pd.read_csv(ROOT / "results" / "panel_eval_by_cell.csv"); old = old[old["mode"] == "persona"]
for pid, seg in old[["product_id", "skin_type"]].values:
    if seg not in pc.PERSONAS_KO: continue
    g = hold[(hold.product_id == pid) & (hold.skin_type == seg)]
    p = g.iloc[0]; prod = {"product_name": p.product_name, "brand_name": p.brand_name, "price_krw": round(p.price_usd * KRW, -2), "axis": "skin"}
    k = f"skin|{pid}|{seg}"; jobs[k] = (prod, pc.PERSONAS_KO[seg]); jobs[f"skin|{pid}|control"] = (prod, None)
    real[k], base_of[k] = g, pc.PERSONAS[seg]["avg_rating"]

d = ages.load(); hit = d.review_text.map(ages.age_of); d = d[hit.notna()].copy(); d["seg"] = hit.dropna().map(lambda x: ages.group(x[0]))
n = d.groupby(["product_id", "seg"]).size().unstack(fill_value=0)
test = n.assign(m=n.min(axis=1), s=n.sum(axis=1)).sort_values(["m", "s"], ascending=False).head(N_AGE).index
cards = ages.build_cards(d[~d.product_id.isin(test)].copy())
for pid in test:
    for seg in ages.GROUPS:
        g = d[(d.product_id == pid) & (d.seg == seg)]
        p = g.iloc[0]; prod = {"product_name": p.product_name, "brand_name": p.brand_name, "price_krw": round(p.price_usd * KRW, -2), "axis": "age"}
        k = f"age|{pid}|{seg}"; jobs[k] = (prod, cards[seg]); jobs[f"age|{pid}|control"] = (prod, None)
        real[k], base_of[k] = g, cards[seg]["avg_rating"]

CACHE = OUT / "panel_live_raw.json"
raw = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
todo = [k for k in jobs if k not in raw]
for ax in ("skin", "age"):
    ks = [k for k in real if k.startswith(ax)]
    print(ax, "채점 칸", len(ks), "· 정답 리뷰", sum(len(real[k]) for k in ks), "건 · 호출", sum(k.startswith(ax) for k in jobs))
print(f"모두 {len(jobs)}회 중 남은 호출 {len(todo)}회")
if args.plan: sys.exit()

# ---------- AI 부르기 (구독) ----------
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}   # API 키를 물려받지 않게 지운다
CLAUDE, EMPTY, USD = shutil.which("claude"), tempfile.mkdtemp(prefix="panel_"), []
if not args.fake and todo:
    st = json.loads(subprocess.run([CLAUDE, "auth", "status"], env=ENV, capture_output=True, text=True, encoding="utf-8").stdout)
    if st.get("authMethod") != "claude.ai": sys.exit("구독 로그인이 아님 → `claude auth login --claudeai` 먼저")


def create(*, model, system, messages, output_config, **_):
    if args.fake:
        out = {"reviews": [{"rating": random.randint(3, 5), "recommend": True, "review": "가짜 답: 촉촉하고 자극 없어요"} for _ in range(K)]}
    else:
        p = subprocess.run([CLAUDE, "-p", "--model", model, "--effort", output_config["effort"], "--safe-mode", "--tools", "",
                            "--no-session-persistence", "--output-format", "json", "--system-prompt", system,
                            "--json-schema", json.dumps(output_config["format"]["schema"])],
                           input=messages[0]["content"], cwd=EMPTY, env=ENV, capture_output=True, text=True, encoding="utf-8", timeout=300)
        r = json.loads(p.stdout); out = r.get("structured_output"); USD.append(r.get("total_cost_usd") or 0)
        if r.get("is_error") or not out or len(out["reviews"]) != K: raise RuntimeError(str(r.get("result"))[:300])
    return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(out))])


client = NS(beta=NS(messages=NS(create=create)))
def one(k):
    try: return k, pc.ask_panel(client, *jobs[k], K, "ko")
    except Exception as e: print("실패", k, e); return k, None
with ThreadPoolExecutor(4) as ex:
    for k, revs in ex.map(one, todo[:args.limit]):
        if revs: raw[k] = revs; CACHE.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"이번 호출 {len(USD)}회, API로 냈다면 ${sum(USD):.2f} (구독이라 청구 없음)")
left = [k for k in jobs if k not in raw]
if left: sys.exit(f"{len(left)}칸이 남음 → 다시 실행하면 이어서 합니다")

# ---------- 채점 ----------
rows, res = [], {}
for k, g in real.items():
    ax, pid, seg = k.split("|"); r = g.rating.mean()
    syn, ctl = (np.mean([x["rating"] for x in raw[q]]) for q in (k, f"{ax}|{pid}|control"))
    rows.append({"axis": ax, "product_id": pid, "product_name": g.product_name.iloc[0], "segment": seg, "n_real": len(g), "real": round(r, 3), "panel": syn, "control": ctl, "average": base_of[k],
                 "err_panel": abs(syn - r), "err_control": abs(ctl - r), "err_average": abs(base_of[k] - r)})
ev = pd.DataFrame(rows)
for ax, e in ev.groupby("axis"):
    segs = {}
    for seg in e.segment.unique():
        ks = [k for k in real if k.startswith(ax + "|") and k.endswith("|" + seg)]
        tr = share(pd.concat([real[k] for k in ks]).review_text, ages.ASPECTS)
        sp = share([x["review"] for k in ks for x in raw[k]], ASPECTS_KO)
        sc = share([x["review"] for k in ks for x in raw[k.rsplit("|", 1)[0] + "|control"]], ASPECTS_KO)
        segs[seg] = {"panel": round(float(jensenshannon(tr, sp, base=2)), 3), "control": round(float(jensenshannon(tr, sc, base=2)), 3),
                     "real_top": [list(ASPECTS_KO)[i] for i in tr.argsort()[::-1][:3]], "panel_top": [list(ASPECTS_KO)[i] for i in sp.argsort()[::-1][:3]]}
    diff = e.err_panel - e.err_control; b = np.random.default_rng(42).choice(diff, (5000, len(diff))).mean(1)
    res[ax] = {"cells": len(e), "n_real": int(e.n_real.sum()), "mae": {m: round(float(e["err_" + m].mean()), 3) for m in ("panel", "control", "average")},
               "panel_minus_control_95": [round(float(x), 3) for x in np.percentile(b, [2.5, 97.5])],
               "topic_js": {m: round(float(np.mean([s[m] for s in segs.values()])), 3) for m in ("panel", "control")}, "segments": segs}
o = old[old.skin_type.isin(pc.PERSONAS_KO)]
res["skin"]["old_panel_same_cells_mae"] = round(float(o.rating_err.mean()), 3)
ev.round(3).to_csv(OUT / "panel_live_eval.csv", index=False, encoding="utf-8-sig")
(OUT / "panel_live_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
if not args.fake: shutil.copy(OUT / "panel_live_summary.json", ROOT / "web" / "data")   # 대시보드 5번 화면이 읽는다
print(json.dumps(res, ensure_ascii=False, indent=1))
