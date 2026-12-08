"""한국판 기준선 분석 (API·GPU 없이 이 PC에서 도는 버전).

입력: raw_data/korea/korea_reviews.csv  (tools/korea_prepare.py 결과)
하는 일
  1) 80/20 분할 (피부 타입 층화) — 20%는 패널 검증용으로 떼어 둔다
  2) 속성(aspect) = 사람이 붙인 라벨(효과·보습·자극…)을 '토픽'으로 사용  ← 세포라판의 NMF 토픽 자리
     + 비교용으로 글자 n-gram TF-IDF + NMF 토픽도 만든다(라벨 없는 데이터를 넣을 때 쓰는 경로)
  3) 피부 타입별 속성 비중·배수(lift)·JS 거리
  4) 페르소나 카드(personas_ko.json) — 별점이 없으면 평점 칸은 비운다
결과: results_ko/
"""
import json
import os
import re

import numpy as np
import pandas as pd
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from scipy.spatial.distance import jensenshannon

SEED = 42
IN = "raw_data/korea/korea_reviews.csv"
OUT = "results_ko"
SKINS = ["dry", "oily", "combination", "sensitive"]
SKIN_KO = {"dry": "건성", "oily": "지성", "combination": "복합성", "sensitive": "민감성"}
# 비슷한 속성 이름 합치기 (데이터 카테고리마다 이름이 조금씩 다름)
ASPECT_MERGE = {"보습력/수분감/쿨링감": "보습력/수분감", "향/냄새": "향", "지속력/유지력": "지속력"}
# '피부타입' 속성은 피부 타입을 본문에서 찾은 방식 때문에 당연히 높게 나온다(선택 편향) → 제외
DROP_ASPECTS = {"피부타입"}
os.makedirs(OUT, exist_ok=True)

df = pd.read_csv(IN)
df["aspect_list"] = df.aspects.fillna("").str.split("|").apply(
    lambda xs: sorted({ASPECT_MERGE.get(x, x) for x in xs if x and x not in DROP_ASPECTS}))
seg = df[df.skin_type.isin(SKINS)].copy()
_, ho = train_test_split(seg.index, test_size=0.2, stratify=seg.skin_type, random_state=SEED)
df["split"] = "train"
df.loc[ho, "split"] = "holdout"
seg = df[df.skin_type.isin(SKINS)]
tr = seg[seg.split == "train"]

# --- 속성 비중·배수 ---
ex = df[df.split == "train"].explode("aspect_list").dropna(subset=["aspect_list"])
base = ex.aspect_list.value_counts(normalize=True)
exs = tr.explode("aspect_list").dropna(subset=["aspect_list"])
share = exs.groupby("skin_type").aspect_list.value_counts(normalize=True).unstack(fill_value=0)
lift = (share / base.reindex(share.columns)).round(2)
n_by = exs.groupby("skin_type").aspect_list.value_counts().unstack(fill_value=0)
lift = lift.where(n_by >= 15)  # 15건 미만 칸은 배수를 믿기 어려워 비움
share.round(3).to_csv(f"{OUT}/segment_aspect_share.csv", encoding="utf-8-sig")
lift.to_csv(f"{OUT}/segment_aspect_lift.csv", encoding="utf-8-sig")

labels = sorted(share.columns)
js = pd.DataFrame({a: {b: jensenshannon(share.loc[a, labels], share.loc[b, labels], base=2) for b in share.index}
                   for a in share.index}).round(3)
js.to_csv(f"{OUT}/segment_aspect_js.csv", encoding="utf-8-sig")

# --- 라벨 없는 데이터용 경로: 글자 n-gram TF-IDF + NMF ---
vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3), min_df=20, max_features=20000, sublinear_tf=True)
Xtr = vec.fit_transform(df[df.split == "train"].review_text)
nmf = NMF(n_components=10, random_state=SEED, init="nndsvda", max_iter=400)
nmf.fit(Xtr)
terms = np.array(vec.get_feature_names_out())
nmf_topics = {f"T{k}": [t.strip() for t in terms[nmf.components_[k].argsort()[::-1][:12]]] for k in range(10)}
json.dump(nmf_topics, open(f"{OUT}/nmf_topics_ko.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)


# --- 페르소나 카드 ---
def pick(g, n=3):
    g = g[g.review_text.str.len().between(40, 250)]
    return g.sample(min(n, len(g)), random_state=SEED).review_text.tolist()


# 세포라 기준 추정 별점(tools/rating_from_sephora.py)이 있으면 카드에 넣는다
RE = f"{OUT}/rating_est_ko.csv"
rest = pd.read_csv(RE).set_index("review_id") if os.path.exists(RE) else None

personas = {}
for s, g in tr.groupby("skin_type"):
    top = share.loc[s].sort_values(ascending=False).head(5)
    dist = lift.loc[s].dropna().sort_values(ascending=False).head(3)
    personas[s] = {
        "segment": s, "segment_ko": SKIN_KO[s], "n_reviews": int(len(g)),
        "avg_rating": round(float(g.rating.mean()), 2) if g.rating.notna().any() else None,
        "top_topics": {k: round(float(v), 2) for k, v in top.items()},
        "distinctive_topics": {k: float(v) for k, v in dist.items()},
        "sample_reviews": pick(g),
    }
    if rest is not None and g.rating.isna().all():
        r = rest.reindex(g.review_id).dropna(subset=["rating_est"])
        if len(r):
            personas[s]["avg_rating"] = round(float(r.rating_est.mean()), 2)
            personas[s]["rating_dist"] = {str(k): round(float(r[f"p{k}"].mean()), 2) for k in range(1, 6)}
            personas[s]["rating_source"] = "세포라 유사 리뷰 20개의 별점 평균(추정)"
json.dump(personas, open(f"{OUT}/personas_ko.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
df.drop(columns=["aspect_list"]).to_csv(f"{OUT}/korea_reviews_split.csv", index=False, encoding="utf-8-sig")

# --- 요약 ---
L = ["# 한국판 기준선 분석 요약 (자동 생성)", "",
     f"- 데이터: {df.source.iloc[0]} · {len(df):,}건 (별점 {int(df.rating.notna().sum())}건)",
     f"- 피부 타입이 본문에 나온 리뷰: {len(seg):,}건 → 학습 {len(tr):,} / 검증용 {len(seg) - len(tr):,}",
     "  " + " · ".join(f"{SKIN_KO[k]} {int(v):,}" for k, v in seg.skin_type.value_counts().items()),
     "- ⚠️ 피부 타입은 리뷰 본문의 단어(건성·수부지·예민한 피부 등)로 찾은 것 — 본인이 밝힌 경우만 잡힘", "",
     "## 피부 타입별로 유독 많이 말하는 속성 (전체 대비 배수, 15건 이상만)"]
for s in personas:
    L.append(f"- **{SKIN_KO[s]}**: " + ", ".join(f"{k} {v:.2f}배" for k, v in personas[s]["distinctive_topics"].items()))
L += ["", "## 전체 속성 비중 상위", *[f"- {k} {v:.1%}" for k, v in base.head(8).items()],
      "", "## 피부 타입 간 속성 분포 거리 (JS, 0=같음)", js.to_markdown(), "",
      "## 라벨 없는 데이터용 NMF 토픽(글자 n-gram) 상위어", *[f"- {k}: {' · '.join(v[:8])}" for k, v in nmf_topics.items()]]
open(f"{OUT}/분석요약_한국.md", "w", encoding="utf-8").write("\n".join(L))
print("\n".join(L[:20]))
