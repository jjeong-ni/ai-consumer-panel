"""AI 소비자 패널 — 핵심 로직 (Vercel 함수들이 공유).

- persona_system(): 페르소나 카드 → 시스템 프롬프트
- ask_panel():      제품 정보만 주고 가상 소비자 k명의 평점·추천·리뷰를 JSON으로 받는다
- run_panel():      피부 타입 4개 + 대조군을 동시에 부른다
- save_run():       결과를 GitHub 저장소 runs/ 폴더에 커밋한다 → 테스트 기록이 쌓인다
노트북 03의 4번 셀과 같은 프롬프트. 한쪽을 고치면 다른 쪽도 같이 고칠 것.
"""
import base64
import json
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
        *[f"  * {r}" for r in card["sample_reviews"]],
        "Write like these people: same concerns, same tone, same strictness. Different panel members may disagree.",
    ]
    return "\n".join(lines)


def ask_panel(client: anthropic.Anthropic, product: dict, card: dict | None = None, k: int = 3) -> list[dict]:
    """product: {product_name, brand_name, price_usd}. card=None 이면 대조군(근거 없는 AI)."""
    system = persona_system(card) if card else CONTROL_SYSTEM
    user = (
        f"Product: {product['product_name']} by {product['brand_name']}, ${product['price_usd']}.\n"
        f"Imagine {k} different panel members each bought and used it for a few weeks. "
        "For each, give a star rating (1-5), whether they recommend it, and a 2-4 sentence review in English."
    )
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # 안전 필터에 걸리면 대체 모델이 이어서 답한다
        system=system,
        messages=[{"role": "user", "content": user}],
        cache_control={"type": "ephemeral"},  # 같은 페르소나 설명 반복 → 캐시 단가
        output_config={"effort": "low",  # 비용 절약
                       "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    if resp.stop_reason == "refusal":
        return []
    text = "".join(b.text for b in resp.content if b.type == "text")
    reviews = json.loads(text)["reviews"]
    for r in reviews:
        r["rating"] = int(min(5, max(1, r["rating"])))
    return reviews


def run_panel(product: dict, k: int = 3, with_control: bool = True) -> dict:
    client = anthropic.Anthropic()  # 키는 Vercel 환경변수 ANTHROPIC_API_KEY
    jobs = dict(PERSONAS)
    if with_control:
        jobs["control"] = None
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:  # 5개를 동시에 → 시연 대기 시간 단축
        futs = {seg: ex.submit(ask_panel, client, product, card, k) for seg, card in jobs.items()}
        return {seg: f.result() for seg, f in futs.items()}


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
    record = {"time": ts, "tester": tester[:40], "product": product, "summary": summarize(results), "results": results}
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
        runs.append({k: rec[k] for k in ("time", "tester", "product", "summary")} | {"url": f["html_url"]})
    return runs


def passcode_ok(code: str) -> bool:
    """공개 주소에서 아무나 API 요금을 쓰지 못하게: DEMO_PASSCODE 가 설정돼 있으면 맞아야 실행."""
    expected = os.environ.get("DEMO_PASSCODE", "")
    return not expected or code == expected
