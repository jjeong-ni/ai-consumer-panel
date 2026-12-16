"""나이대 페르소나 만들기 (API 안 씀): 세포라 리뷰 본문에서 글쓴이가 스스로 밝힌 나이를 찾아 나이대로 묶는다.

  python -P -X utf8 tools/age_personas.py          → results/personas_age.json, web/data/personas_age.json
  python -P -X utf8 tools/age_personas.py --show   → 나이를 어떻게 잡았는지 무작위로 찍어 본다(사람이 눈으로 확인)

- 세포라 데이터에는 나이 칸이 없다. "I'm 34 years old", "in my 40s"처럼 본인이 쓴 것만 센다(딸·엄마 나이, 기간·횟수는 뺀다).
- 배수(lift)는 '나이를 밝힌 리뷰 전체' 대비. 나이를 밝히는 사람은 노화 이야기를 많이 하므로 전체 리뷰와 비교하면 부풀려진다.
- 나이대마다 글 길이가 달라(50대가 짧음) 배수는 '언급한 주제 중 그 주제의 비중'끼리 비교한다.
- 주제는 낱말 규칙(ASPECTS). 피부 타입판의 토픽 분석(NMF)과는 다른 방법이다.
"""
import json, re, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
GROUPS = {"age20": ("10·20대", 13, 29), "age30": ("30대", 30, 39), "age40": ("40대", 40, 49), "age50": ("50대 이상", 50, 89)}
Y = r"(?:\s*-?\s*(?:years?|yrs?)\s*-?\s*(?:old|young)|\s*(?:yo|y/o|y\.o\.?)\b)"
PATS = [re.compile(p, re.I) for p in (
    rf"\b(?:i\s*am|i'm|i’m|im)\s+(?:a\s+|an\s+|now\s+|almost\s+|nearly\s+|currently\s+|only\s+)*(\d\d){Y}",
    r"\b(?:i\s*am|i'm|i’m|im)\s+(?:now\s+|almost\s+|nearly\s+|only\s+)?(\d\d)\s*(?=[,.!;)]|and\b|with\b|but\b|now\b)(?!\s*[,.]\d)",
    rf"\bas\s+an?\s+(\d\d){Y}",
    rf"\bmy\s+(\d\d){Y}\s+(?:skin|face|self)",
    r"\bi(?:'ve|’ve| have)?\s+(?:just\s+|recently\s+)?turned\s+(\d\d)\b",
    r"\b(?:i\s*am|i'm|i’m|im)\s+(?:now\s+|also\s+|currently\s+)?in\s+my\s+(?:very\s+)?(?:early|mid|late|upper)?(?:\s*(?:to|-|/)\s*(?:early|mid|late))?\s*-?\s*(\d0)\s*['’]?\s*s\b",
)]
OTHER = re.compile(r"\b(daughter|son|mom|mum|mother|husband|boyfriend|sister|brother|friend|niece|nephew|grand\w+|wife|aunt|kid|teen(?:age)?r?)\b[^.!?]{0,40}$", re.I)
PAST = re.compile(r"\b(when|since|back|was|were|until|before)\b[^.!?]{0,25}$", re.I)
ASPECTS = {
    "주름·탄력": r"wrinkl|fine line|firm|sagg|plump|elastic|anti.?ag(?:e|ing)|crow'?s feet",
    "여드름·트러블": r"acne|breakout|break out|broke (?:me )?out|pimple|blemish|zit|clogg|blackhead|whitehead",
    "보습·건조": r"hydrat|moistur|\bdry|dehydrat|flak",
    "유분·번들거림": r"\boily|greasy|shiny|\bsebum",
    "자극·민감": r"irritat|sensitiv|sting|burn|redness|\brash|itch",
    "잡티·피부 톤": r"dark spot|pigment|brighten|even(?:ed|s)? (?:out )?(?:my )?(?:skin )?tone|sun ?spot|melasma|discolor|glow|dull",
    "모공·피부 결": r"\bpore|texture|smooth|bump",
    "눈가": r"\beye|under.?eye|dark circle|puff",
    "향": r"scent|smell|fragranc",
    "흡수·가벼움": r"absorb|lightweight|light weight|sinks in|sticky|tacky",
}
PRICE = re.compile(r"price|cheap|expensive|pricey|\$\d|\bsale\b|coupon|worth|money|cost|afford", re.I)


def age_of(t: str):
    """글쓴이 나이(정수) 또는 None. 서로 다른 나이대가 같이 잡히면 버린다."""
    got = []
    for p in PATS:
        for m in p.finditer(t):
            if OTHER.search(t[:m.start(1)][-60:]) or PAST.search(t[max(0, m.start() - 30):m.start()]) or " was " in m.group(0).lower():
                continue
            n = int(m.group(1))
            if 13 <= n <= 89:
                got.append((n, t[max(0, m.start() - 25):m.end() + 25]))
    gs = {group(n) for n, _ in got}
    return got[0] if len(gs) == 1 else None


def group(n):
    return next(k for k, (_, a, b) in GROUPS.items() if a <= n <= b)


def load():
    cols = ["rating", "is_recommended", "review_text", "product_name", "brand_name", "price_usd", "author_id", "product_id"]
    d = pd.concat([pd.read_csv(ROOT / "raw_data" / f, usecols=cols, low_memory=False) for f in ("reviews_0-250.csv", "reviews_250-500.csv")], ignore_index=True)
    d = d.dropna(subset=["review_text"]).drop_duplicates(subset=["author_id", "product_id"]).drop_duplicates(subset=["review_text"])
    inc = d.review_text.str.contains(r"complimentary|gifted|influenster|free (?:sample|product)|received (?:this|it) (?:for )?free|in exchange for", case=False, regex=True)
    print(f"전체 {len(d):,}건, 체험단 표시 {inc.sum():,}건 제외")
    return d[~inc]


def build_cards(d):
    """나이를 밝힌 리뷰(seg 열 포함) → 나이대 카드. tools/panel_check_live.py 가 시험 제품을 뺀 카드를 만들 때도 쓴다."""
    A = pd.DataFrame({k: d.review_text.str.contains(v, case=False, regex=True) for k, v in ASPECTS.items()})
    base, out = A.mean(), {}
    for s, (ko, _, _) in GROUPS.items():
        m = d.seg == s; g, a = d[m], A[m]; share, n_by = a.mean(), a.sum()
        lift = ((share / share.sum()) / (base / base.sum()))[n_by >= 15].sort_values(ascending=False)
        pick = g[g.review_text.str.len().between(90, 260) & ~g.review_text.str.contains(PRICE)]
        want = [pick[pick.rating >= 5], pick[pick.rating == 4], pick[pick.rating <= 2]]   # 좋음·보통·나쁨 하나씩, 그 나이대가 유독 많이 말하는 주제가 든 것
        top = ASPECTS[lift.index[0]]; ex = []
        for w in want:
            c = w[w.review_text.str.contains(top, case=False, regex=True)]; ex.append((c if len(c) else w).sample(1, random_state=7).review_text.iloc[0].strip())
        rd = g.rating.value_counts(normalize=True).sort_index()
        out[s] = {"segment": s, "segment_ko": ko, "n_reviews": int(m.sum()), "avg_rating": round(float(g.rating.mean()), 2),
                  "rating_dist": {str(int(k)): round(float(v), 2) for k, v in rd.items()}, "recommend_rate": round(float(g.is_recommended.mean()), 3),
                  "top_topics": {k: round(float(v), 2) for k, v in share.sort_values(ascending=False).head(5).items()},
                  "distinctive_topics": {k: round(float(v), 2) for k, v in lift.head(3).items()},
                  "sample_reviews_en": ex}
    return out


if __name__ == "__main__":
    d = load()
    hit = d.review_text.map(age_of); d = d[hit.notna()].copy()
    d["age"] = hit.dropna().map(lambda x: x[0]); d["ctx"] = hit.dropna().map(lambda x: x[1]); d["seg"] = d.age.map(group)
    print("나이를 밝힌 리뷰", len(d), d.seg.value_counts().to_dict())
    if "--show" in sys.argv:
        for s in GROUPS:
            print("==", s); [print("  ", a, "|", c.replace("\n", " ")) for a, c in d[d.seg == s].sample(22, random_state=3)[["age", "ctx"]].values]
        sys.exit()
    out = build_cards(d)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    for p in ("results", "web/data"):
        f = ROOT / p / "personas_age.json"; old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        for s in out:   # 사람이 쓴 한국어 요약은 원문이 그대로일 때만 이어 쓴다
            if old.get(s, {}).get("sample_reviews_en") == out[s]["sample_reviews_en"] and "sample_reviews" in old[s]:
                out[s]["sample_reviews"], out[s]["sample_reviews_kind"] = old[s]["sample_reviews"], old[s]["sample_reviews_kind"]
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
