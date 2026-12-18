"""AI 소비자 패널 — 핵심 로직 (Vercel 함수들이 공유).

- persona_system(): 페르소나 카드 → 시스템 프롬프트
- ask_panel():      제품 정보만 주고 가상 소비자 k명의 평점·추천·리뷰를 JSON으로 받는다
- run_panel():      피부 타입 4개 + 대조군을 동시에 부른다
- save_run():       결과를 GitHub 저장소 runs/ 폴더에 커밋한다 → 테스트 기록이 쌓인다
노트북 03의 4번 셀과 같은 프롬프트. 한쪽을 고치면 다른 쪽도 같이 고칠 것.
"""
import base64
import json
import re
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import anthropic

MODEL = "claude-opus-5-5"
HERE = Path(__file__).resolve().parent
# Vercel: web/data/ · Hugging Face: src/data/ · 로컬 확인: 환경변수 PANEL_DATA
DATA = Path(os.environ.get("PANEL_DATA") or next(p for p in (HERE / "data", HERE.parent / "data") if p.exists()))
PERSONAS = json.loads((DATA / "personas.json").read_text(encoding="utf-8"))
# 한국판(원화) 페르소나: results_ko/personas_ko.json 을 복사해 둔 것. 없으면 한국 모드는 꺼진다
_KO = DATA / "personas_ko.json"
PERSONAS_KO = json.loads(_KO.read_text(encoding="utf-8")) if _KO.exists() else {}
# 발표 노트북에만 있는 원문(private/, git 제외)이 있으면 프롬프트는 원문 리뷰로 — 공개판 json 에는 요약만 둔다
_KO_RAW = HERE.parent / "private" / "personas_ko_원문.json"
if _KO_RAW.exists() and PERSONAS_KO:
    for _k, _v in json.loads(_KO_RAW.read_text(encoding="utf-8")).items():
        if _k in PERSONAS_KO:
            PERSONAS_KO[_k]["sample_reviews"] = _v["sample_reviews"]
# 나이대 패널(12/15): 세포라 리뷰 본문에서 글쓴이가 스스로 밝힌 나이로 묶은 것 — tools/age_personas.py
_AGE = DATA / "personas_age.json"
PERSONAS_AGE = json.loads(_AGE.read_text(encoding="utf-8")) if _AGE.exists() else {}
# 12/15 합치기: 한 패널이 세포라 리뷰(별점·관심사)와 한국 리뷰(말투·관심사)를 함께 근거로 쓴다. 민감성은 세포라에 분류가 없어 한국 리뷰만
for _k, _v in PERSONAS_KO.items():
    if _k in PERSONAS:
        _v["sephora"] = {x: PERSONAS[_k][x] for x in ("n_reviews", "avg_rating", "rating_dist", "recommend_rate", "top_topics")}

SCHEMA = {
    "type": "object",
    "properties": {"reviews": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "rating": {"type": "integer"},
            "recommend": {"type": "boolean"},
            "review": {"type": "string"},
        },
        "required": ["rating", "recommend", "review"],
        "additionalProperties": False,
    }}},
    "required": ["reviews"],
    "additionalProperties": False,
}

# 질문을 함께 받으면 리뷰에 더해 그 질문에 대한 답(answer)도 받는다. 질문이 없으면 검증 때와 같은 SCHEMA 그대로.
SCHEMA_Q = json.loads(json.dumps(SCHEMA))
SCHEMA_Q["properties"]["reviews"]["items"]["properties"]["answer"] = {"type": "string"}
SCHEMA_Q["properties"]["reviews"]["items"]["required"].append("answer")

CONTROL_SYSTEM = "You are a simulated panel of Sephora shoppers."


def persona_system(card: dict) -> str:
    lines = [
        f"You are a simulated panel of Sephora shoppers with {card['segment']} skin.",
        f"Your behaviour must follow this data from {card['n_reviews']:,} real reviews written by people with {card['segment']} skin:",
        f"- average rating they give: {card['avg_rating']} / 5, rating distribution: {card['rating_dist']}",
        f"- share who recommend the product they reviewed: {card['recommend_rate']:.0%}",
        f"- average price of products they review: ${card['avg_price_usd']}",
        f"- what they talk about most (topic: share): {card['top_topics']}",
        "- real example reviews:",
        *[f"  * {r}" for r in samples(card)],
        "Write like these people: same concerns, same tone, same strictness. Different panel members may disagree.",
    ]
    return "\n".join(lines)


# 팀 결정(12/12): 리뷰에서 가격 이야기는 뺀다 — 피부에 맞는지·효과·사용감으로만 평가하게
PRICE_WORDS = re.compile(r"쿠폰|저렴|비싸|가격|가성비|할인|세일|\d[\d,]*\s*원|price|cheap|expensive|pricey|\$\d|sale|coupon|value for", re.I)
NO_PRICE_KO = "리뷰에는 가격·할인·가성비 이야기를 쓰지 말고, 내 피부에 맞는지·효과·사용감만 쓰세요."
# 나이대 패널(대조군 포함)에 붙이는 별점 기준: 살 만한 사람만 상상하지 않게 한다
AGE_SCALE_KO = ("패널은 이 제품에 관심 있는 사람만 모은 게 아니라 무작위로 뽑은 사람들입니다. 별점은 제품이 본인의 실제 고민과 피부에 얼마나 맞는지로만 정하세요"
                "(5 고민에 딱 맞고 만족, 4 대체로 만족, 3 무난하거나 나와 별 상관없음, 2 맞지 않음, 1 문제가 생김). 별점 비율을 일부러 맞추지 마세요. ")
NO_PRICE_US = "Do not discuss price, discounts or value for money in the reviews; focus on skin fit, results and texture."


def samples(card: dict) -> list[str]:
    return [r for r in card["sample_reviews"] if not PRICE_WORDS.search(r)] or card["sample_reviews"][:1]


# ---------- 한국판 (노트북 03_가상패널_검증_한국 과 같은 프롬프트 — tools/make_korea_notebooks.py) ----------
CONTROL_SYSTEM_KO = "당신은 한국 온라인몰에서 화장품을 사는 소비자 패널입니다."


def persona_system_age(card: dict) -> str:
    return "\n".join([
        f"당신은 한국 온라인몰에서 화장품을 사는 {card['segment_ko']} 소비자 패널입니다. 피부 타입은 패널마다 다릅니다.",
        f"세포라 리뷰에서 자기 나이가 {card['segment_ko']}라고 밝힌 실제 리뷰 {card['n_reviews']:,}건의 특징을 따르세요.",
        # 별점 분포·추천 비율은 주지 않는다: 주면 제품과 상관없이 분포를 그대로 베껴 모든 제품이 4.12점이 됐다(12/15 확인)
        f"- 자주 말하는 주제(리뷰 중 언급 비율): {card['top_topics']}",
        f"- 다른 나이대보다 더 많이 말하는 것(배수): {card['distinctive_topics']}",
        "- 실제 리뷰 예시(영어):", *[f"  * {r}" for r in card["sample_reviews_en"]],
        "이 사람들과 같은 관심사로, 한국어 구어체 짧은 문장으로 쓰세요. 나이를 일부러 내세우지 말고, 패널끼리 의견이 달라도 됩니다."])


def jobs_of(market: str, axis: str) -> dict:
    if axis == "age" and PERSONAS_AGE:
        return dict(PERSONAS_AGE)
    return dict(PERSONAS_KO if market == "ko" else PERSONAS)


def persona_system_ko(card: dict) -> str:
    if card["segment"].startswith("age"):
        return persona_system_age(card)
    lines = [f"당신은 한국 온라인몰에서 화장품을 사는 {card['segment_ko']} 피부 소비자 패널입니다.",
             f"실제 {card['segment_ko']} 피부 리뷰에서 나온 특징을 따르세요.",
             f"[한국 리뷰 {card['n_reviews']:,}건]",
             f"- 자주 말하는 주제(비중): {card['top_topics']}"]
    dist = card.get("distinctive_aspects") or card.get("distinctive_topics")
    if dist:
        lines.append(f"- 다른 피부 타입보다 유독 많이 말하는 것(배수): {dist}")
    if card.get("sentiment"):
        lines.append(f"- 감성 비율: {card['sentiment']}")
    us = card.get("sephora")
    if card.get("avg_rating") and not us:   # 세포라의 실제 별점이 있으면 추정값 대신 그걸 쓴다
        src = " (비슷한 리뷰를 쓴 세포라 소비자의 별점으로 추정)" if "추정" in card.get("rating_source", "") else ""
        lines.append(f"- 평균 별점{src}: {card['avg_rating']} / 5, 별점 분포: {card.get('rating_dist', '-')}")
    lines += ["- 실제 리뷰 예시:", *[f"  * {r}" for r in samples(card)]]
    if us:
        lines += [f"[세포라 리뷰 {us['n_reviews']:,}건, 같은 피부 타입]",
                  f"- 실제 평균 별점: {us['avg_rating']} / 5, 별점 분포: {us['rating_dist']}, 추천 비율: {us['recommend_rate']:.0%}",
                  f"- 자주 말하는 주제(비중): {us['top_topics']}"]
    lines += [
              "이 사람들처럼 같은 관심사·같은 말투(구어체, 짧은 문장)로 쓰세요. 패널끼리 의견이 달라도 됩니다."]
    return "\n".join(lines)


def ask_panel(client: anthropic.Anthropic, product: dict, card: dict | None = None, k: int = 3, market: str = "us") -> list[dict]:
    q = str(product.get("question") or "").strip()
    """product: {product_name, brand_name, price_usd 또는 price_krw}. card=None 이면 대조군(근거 없는 AI).
    market="ko" 면 한국어 프롬프트 + 원화 (대시보드가 쓰는 합친 패널). "us" 는 검증 노트북과 같은 영어 프롬프트."""
    bf = product.get("brief") or {}
    if market == "ko":
        system = persona_system_ko(card) if card else CONTROL_SYSTEM_KO
        brand = f" ({product['brand_name']})" if product.get("brand_name") else ""
        user = (f"신제품 컨셉: {product['product_name']}{brand}" + (f" / 가격 {int(product['price_krw']):,}원" if product.get('price_krw') else "") + ".\n"
                + "".join(f"{lab}: {bf[key]}\n" for key, lab in (("target", "타깃"), ("ingredients", "핵심 성분"), ("texture", "제형·사용감"), ("claim", "핵심 효능(소구점)"), ("diff", "차별점")) if bf.get(key))
                + f"패널 {k}명이 출시 후 몇 주 써 봤다고 상상하고, 각자 별점(1~5)·추천 여부·1~3문장 한국어 리뷰를 주세요. " + (AGE_SCALE_KO if product.get("axis") == "age" else "") + NO_PRICE_KO)
        if q:
            user += f"\n그리고 각자 이 질문에 자기 입장에서 1~2문장으로 답하세요(answer): {q}"
    else:
        system = persona_system(card) if card else CONTROL_SYSTEM
        user = (
            f"Product: {product['product_name']} by {product['brand_name']}, ${product['price_usd']}.\n"
            + "".join(f"{lab}: {bf[key]}\n" for key, lab in (("target", "Target"), ("ingredients", "Key ingredients"), ("texture", "Texture"), ("claim", "Key claim"), ("diff", "Differentiator")) if bf.get(key))
            + f"Imagine {k} different panel members each bought and used it for a few weeks. "
            "For each, give a star rating (1-5), whether they recommend it, and a 2-4 sentence review in English. " + NO_PRICE_US
        )
        if q:
            user += f"\nAlso have each answer this question in 1-2 sentences from their own point of view (answer): {q}"
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=6000,  # 팀당 최대 10명 + 질문 답
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # 안전 필터에 걸리면 대체 모델이 이어서 답한다
        system=system,
        messages=[{"role": "user", "content": user}],
        cache_control={"type": "ephemeral"},  # 같은 페르소나 설명 반복 → 캐시 단가
        output_config={"effort": "low",  # 비용 절약
                       "format": {"type": "json_schema", "schema": SCHEMA_Q if q else SCHEMA}},
    )
    if resp.stop_reason == "refusal":
        return []
    text = "".join(b.text for b in resp.content if b.type == "text")
    reviews = json.loads(text)["reviews"]
    for r in reviews:
        r["rating"] = int(min(5, max(1, r["rating"])))
    return reviews


def run_panel(product: dict, k: int = 8, with_control: bool = True, market: str = "us", axis: str = "skin") -> dict:
    client = anthropic.Anthropic()  # 키는 Vercel 환경변수 ANTHROPIC_API_KEY
    jobs = jobs_of(market, axis)
    if with_control:
        jobs["control"] = None
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:  # 5개를 동시에 → 시연 대기 시간 단축
        futs = {seg: ex.submit(ask_panel, client, product, card, k, market) for seg, card in jobs.items()}
        return {seg: f.result() for seg, f in futs.items()}




# ---------- 선택형 비교: 기획안 2~4개 중 "하나만 산다면?" → 피부 타입별 선호 점유율 ----------
# 별점은 컨셉끼리 우열이 잘 안 갈린다(저장 결과 75팀 전부 8명 중 5~6명 추천) → 실제 컨셉 테스트처럼 고르게 한다
def _plan_text(pl: dict, label: str, market: str) -> str:
    bf = pl.get("brief") or {}
    if market == "ko":
        rows = [f"[{label}] {pl['product_name']}"] + [f"  {lab}: {bf[k]}" for k, lab in (("target", "타깃"), ("ingredients", "핵심 성분"), ("texture", "제형·사용감"), ("claim", "핵심 효능"), ("diff", "차별점")) if bf.get(k)]
    else:
        rows = [f"[{label}] {pl['product_name']}"] + [f"  {lab}: {bf[k]}" for k, lab in (("target", "Target"), ("ingredients", "Key ingredients"), ("texture", "Texture"), ("claim", "Key claim"), ("diff", "Differentiator")) if bf.get(k)]
    return "\n".join(rows)


def ask_choice(client, plans: list, card: dict | None, k: int, market: str) -> list[dict]:
    labels = [chr(65 + i) for i in range(len(plans))]
    schema = {"type": "object", "properties": {"votes": {"type": "array", "items": {
        "type": "object", "properties": {"choice": {"type": "string", "enum": labels + ["none"]}, "reason": {"type": "string"}},
        "required": ["choice", "reason"], "additionalProperties": False}}}, "required": ["votes"], "additionalProperties": False}
    body = "\n\n".join(_plan_text(p, l, market) for p, l in zip(plans, labels))
    if market == "ko":
        system = persona_system_ko(card) if card else CONTROL_SYSTEM_KO
        user = (f"출시 전 신제품 기획안 {len(plans)}개입니다.\n\n{body}\n\n"
                f"패널 {k}명이 각자 이 중 **하나만 산다면** 무엇을 고를지 정하세요(끌리는 게 없으면 none). "
                "가격은 비슷하다고 보고, 내 피부에 맞는지·효과·사용감으로만 고르세요. 각자 고른 이유를 1~2문장 한국어로.")
    else:
        system = persona_system(card) if card else CONTROL_SYSTEM
        user = (f"Here are {len(plans)} unreleased product concepts.\n\n{body}\n\n"
                f"Have {k} panel members each pick the ONE they would buy (or none). Assume similar prices; decide on skin fit, results and texture only. Give each reason in 1-2 sentences.")
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=4000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        system=system, messages=[{"role": "user", "content": user}], cache_control={"type": "ephemeral"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}})
    if resp.stop_reason == "refusal":
        return []
    return json.loads("".join(b.text for b in resp.content if b.type == "text"))["votes"]


def compare_panel(plans: list, k: int = 8, with_control: bool = True, market: str = "ko", axis: str = "skin") -> dict:
    client = anthropic.Anthropic()
    jobs = jobs_of(market, axis)
    if with_control:
        jobs["control"] = None
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        futs = {seg: ex.submit(ask_choice, client, plans, card, k, market) for seg, card in jobs.items()}
        return {seg: f.result() for seg, f in futs.items()}

# ---------- 기획안 파일 읽기: 문서 글자 → 기획안 항목 + 마케팅 질문 ----------
BRIEF_KEYS = ["product_name", "category", "volume", "price", "target", "ingredients", "texture", "claim", "diff"]
BRIEF_SCHEMA = {
    "type": "object",
    "properties": {**{k: {"type": "string"} for k in BRIEF_KEYS},
                   "questions": {"type": "array", "items": {"type": "string"}}},
    "required": BRIEF_KEYS + ["questions"],
    "additionalProperties": False,
}
BRIEF_SYSTEM = ("너는 화장품 회사의 마케팅 기획자다. 신제품 기획안 문서를 읽고 항목을 뽑는다. "
                "문서에 없는 내용은 지어내지 말고 빈 문자열로 둔다. 모든 값은 짧게(각 60자 이내), 문서의 말을 살린다.")


def read_brief(text: str, market: str = "ko") -> dict:
    """기획안 문서 글자를 받아 항목과 '출시 전에 소비자에게 확인할 마케팅 질문' 3개를 돌려준다."""
    client = anthropic.Anthropic()
    lang = "한국어" if market == "ko" else "English"
    user = (f"아래 기획안에서 항목을 뽑아라. 값은 {lang}로.\n"
            "product_name = 제품명과 한 줄 컨셉, category = 제품 유형(토너·세럼·크림 등), volume = 용량, "
            "price = 판매가 숫자만(원 또는 달러, 없으면 빈 값), target = 타깃 고객, ingredients = 핵심 성분, "
            "texture = 제형·사용감, claim = 핵심 효능(소구점), diff = 경쟁 제품 대비 차별점.\n"
            "questions = 이 기획안을 출시 전에 소비자 패널에게 확인해야 할 마케팅 질문 3개. "
            "핵심 효능(USP)의 설득력, 메커니즘·성분이 믿음이 가는지, 피부 타입별로 맞을지·걱정될 점처럼 기획안의 약한 곳을 찌르고(가격 질문은 하지 않는다), 소비자가 1~2문장으로 답할 수 있게, 각 40자 이내.\n\n"
            f"--- 기획안 ---\n{text[:12000]}")
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=1500, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        system=BRIEF_SYSTEM, messages=[{"role": "user", "content": user}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": BRIEF_SCHEMA}},
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("refusal")
    out = json.loads("".join(b.text for b in resp.content if b.type == "text"))
    out["questions"] = [q.strip() for q in out.get("questions", []) if q.strip()][:3]
    return out

# ---------- GitHub에 기록 쌓기 ----------
def _gh(method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPO']}/{path}",
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "ai-consumer-panel",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


RUNS_BRANCH = "runs"  # 기록은 별도 브랜치에 쌓는다 → main 배포가 매번 다시 돌지 않음 (vercel.json git.deploymentEnabled)


def _ensure_branch():
    try:
        _gh("GET", f"branches/{RUNS_BRANCH}")
    except Exception:
        sha = _gh("GET", "git/ref/heads/main")["object"]["sha"]
        _gh("POST", "git/refs", {"ref": f"refs/heads/{RUNS_BRANCH}", "sha": sha})


def storage_on() -> bool:
    return bool(os.environ.get("GITHUB_TOKEN") and os.environ.get("GITHUB_REPO"))


def live_on() -> bool:
    """이 서버에서 AI를 부를 수 있나 (키 값은 내보내지 않는다)."""
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def summarize(results: dict) -> dict:
    out = {}
    for seg, revs in results.items():
        if revs:
            out[seg] = {
                "avg_rating": round(sum(r["rating"] for r in revs) / len(revs), 2),
                "recommend_rate": round(sum(r["recommend"] for r in revs) / len(revs), 2),
                "n": len(revs),
            }
    return out


def save_run(product: dict, results: dict, tester: str = "") -> str | None:
    """runs 브랜치의 runs/2026-12-19T13-05-12Z.json 으로 커밋. 저장소가 설정 안 됐으면 건너뜀."""
    if not storage_on():
        return None
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    record = {"time": ts, "model": MODEL, "tester": tester[:40], "market": product.get("market", "us"), "product": product, "summary": summarize(results), "results": results}
    content = base64.b64encode(json.dumps(record, ensure_ascii=False, indent=1).encode()).decode()
    _ensure_branch()
    _gh("PUT", f"contents/runs/{ts}.json", {"message": f"panel test: {product['product_name'][:60]}", "content": content, "branch": RUNS_BRANCH})
    return ts


def list_runs(limit: int = 30) -> list[dict]:
    if not storage_on():
        return []
    try:
        files = _gh("GET", f"contents/runs?ref={RUNS_BRANCH}")
    except Exception:
        return []  # 아직 기록이 없으면 폴더가 없다
    files = sorted((f for f in files if f["name"].endswith(".json")), key=lambda f: f["name"], reverse=True)[:limit]
    runs = []
    for f in files:
        rec = json.loads(base64.b64decode(_gh("GET", f"contents/{f['path']}?ref={RUNS_BRANCH}")["content"]))
        runs.append({k: rec[k] for k in ("time", "tester", "product", "summary")} | {"market": rec.get("market", "us"), "url": f["html_url"]})
    return runs


def passcode_ok(code: str) -> bool:
    """공개 주소에서 아무나 API 요금을 쓰지 못하게: DEMO_PASSCODE 가 설정돼 있으면 맞아야 실행."""
    expected = os.environ.get("DEMO_PASSCODE", "")
    return not expected or code == expected
