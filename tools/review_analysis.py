"""① 리뷰 분석 + ② 세그먼트·페르소나 — 나연 파트를 로컬에서 먼저 돌려 보는 판.

입력: raw_data/reviews_*.csv, raw_data/product_info.csv
      (Kaggle nadyinky/sephora-products-and-skincare-reviews, CC BY 4.0 — HF 미러 eyachawechi/my-sephora-data)
출력: results/reviews_labeled.csv  — 노트북 03 입력 형식 (split, topic_label, sentiment 포함)
      results/personas_auto.json   — 피부 타입별 페르소나 카드 (노트북 03 build_card 와 같은 형식)
      results/topics.json, results/segment_summary.csv, results/segment_topic_share.csv, results/분석요약.md

실행: python -P tools/review_analysis.py
Claude API 는 쓰지 않는다 (토픽 = TF-IDF+NMF, 감성 = VADER).
"""
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

ROOT = Path(__file__).resolve().parent.parent
RAW, OUT = ROOT / "raw_data", ROOT / "results"
OUT.mkdir(exist_ok=True)
SEED = 42
SKINS = ["dry", "oily", "combination", "normal"]
N_TOPICS = 12
TOP_PRODUCTS = 400        # 리뷰가 많은 제품 400개만 (검증 칸을 충분히 만들기 위해)
CAP_PER_CELL = 120        # 제품×피부타입 한 칸당 최대 리뷰 수 (파일 크기·편향 제한)

# ---------- 1. 불러오기·정리 ----------
cols = ["author_id", "rating", "is_recommended", "helpfulness", "submission_time", "review_text",
        "review_title", "skin_type", "product_id", "product_name", "brand_name", "price_usd"]
parts = [pd.read_csv(f, usecols=cols, dtype={"author_id": str}) for f in sorted(RAW.glob("reviews_*.csv"))
         if "masked" not in f.name]
df = pd.concat(parts, ignore_index=True)
n_raw = len(df)
df = df.dropna(subset=["review_text", "skin_type", "rating"])
df["skin_type"] = df.skin_type.str.lower().str.strip()
df = df[df.skin_type.isin(SKINS)]
df = df[df.review_text.str.len() >= 30].drop_duplicates(subset=["author_id", "review_text"])  # 같은 리뷰가 용량·옵션별 제품에 중복 게시된 것 제거
prod = pd.read_csv(RAW / "product_info.csv", usecols=["product_id", "primary_category", "secondary_category", "tertiary_category"])
df = df.merge(prod, on="product_id", how="left")
n_clean = len(df)
# 무료 제공·체험단 리뷰는 평점이 높게 치우친다 → 페르소나·검증에서 뺀다 (1차 실행에서 11.4%, 평균 4.45 vs 4.26)
INCENT = r"(?:received (?:this|it|the product)?.{0,30}(?:free|complimentary)|influenster|in exchange for|gifted|free (?:sample|product) (?:from|for))"
df["incentivized"] = df.review_text.str.contains(INCENT, case=False, regex=True)
inc_share, inc_rating, org_rating = df.incentivized.mean(), df[df.incentivized].rating.mean(), df[~df.incentivized].rating.mean()
df = df[~df.incentivized]
n_organic = len(df)

top = df.product_id.value_counts().head(TOP_PRODUCTS).index
df = df[df.product_id.isin(top)]
df = df.sample(frac=1, random_state=SEED).groupby(["product_id", "skin_type"]).head(CAP_PER_CELL)
df = df.reset_index(drop=True)
print(f"원본 {n_raw:,} → 정리 {n_clean:,} → 분석 표본 {len(df):,} (제품 {df.product_id.nunique()}개)")

# ---------- 2. 80/20 분할 (평점 비율 유지) ----------
tr_idx, ho_idx = train_test_split(df.index, test_size=0.2, stratify=df.rating, random_state=SEED)
df["split"] = "train"
df.loc[ho_idx, "split"] = "holdout"

# ---------- 3. 토픽 (TF-IDF + NMF, 학습은 train 만) ----------
extra_stop = ["product", "skin", "use", "using", "used", "like", "really", "just", "love", "great", "good",
              "face", "time", "day", "days", "im", "ive", "dont", "doesnt", "didnt", "it", "bit", "little",
              "definitely", "highly", "recommend", "tried", "try", "feel", "feels", "make", "makes", "bought"]
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
vec = TfidfVectorizer(stop_words=list(ENGLISH_STOP_WORDS.union(extra_stop)), min_df=20, max_df=0.4,
                      ngram_range=(1, 2), max_features=20000, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]+\b")
train_txt = df.loc[df.split == "train", "review_text"]
fit_txt = train_txt.sample(min(len(train_txt), 60000), random_state=SEED)
X_fit = vec.fit_transform(fit_txt)
nmf = NMF(n_components=N_TOPICS, init="nndsvda", random_state=SEED, max_iter=400)
nmf.fit(X_fit)
terms = np.array(vec.get_feature_names_out())
topics = {}
for k, comp in enumerate(nmf.components_):
    words = terms[comp.argsort()[::-1][:10]].tolist()
    topics[k] = {"label": f"T{k:02d} " + " · ".join(words[:3]), "top_words": words}

# 사람이 확인한 한글 토픽명(13주차: LLM 라벨은 검증 필요 → 여기선 사람이 키워드·대표 리뷰를 보고 붙임)
ko_file = OUT / "topic_labels_ko.json"
ko = json.loads(ko_file.read_text(encoding="utf-8")) if ko_file.exists() else {}
# 토픽 번호는 데이터가 바뀌면 순서가 바뀐다 → 번호가 아니라 '대표 단어'로 한글명을 찾는다
for k in topics:
    hit = next((name for anchor, name in ko.items() if anchor in topics[k]["top_words"][:3]), None)
    if hit:
        topics[k]["label"] = f"T{k:02d} {hit}"
W = nmf.transform(vec.transform(df.review_text))
best = W.argmax(1)
strength = W.max(1)
thr = np.quantile(strength, 0.05)        # 어떤 토픽에도 거의 안 걸리는 하위 5% → Outlier
df["topic_id"] = np.where(strength <= thr, -1, best)
df["topic_label"] = [topics[t]["label"] if t >= 0 else "Outlier" for t in df.topic_id]
df["topic_strength"] = strength
for k in topics:
    g = df[df.topic_id == k].nlargest(3, "topic_strength")
    topics[k]["examples"] = [t[:220] for t in g.review_text]
    topics[k]["share"] = round(float((df.topic_id == k).mean()), 3)

# ---------- 4. 감성 (VADER) + 평점과 맞는지 ----------
sia = SentimentIntensityAnalyzer()
df["sentiment_score"] = [sia.polarity_scores(t)["compound"] for t in df.review_text]
df["sentiment"] = pd.cut(df.sentiment_score, [-1.01, -0.05, 0.05, 1.01], labels=["neg", "neu", "pos"]).astype(str)
rating_pol = np.select([df.rating >= 4, df.rating <= 2], ["pos", "neg"], "neu")
agree = float((df.sentiment == rating_pol)[df.rating != 3].mean())
from sklearn.metrics import f1_score
macro_f1 = float(f1_score(rating_pol, df.sentiment, average="macro", labels=["pos", "neu", "neg"]))
topic_sent = (df[df.topic_id >= 0].groupby("topic_label").sentiment.value_counts(normalize=True)
              .unstack(fill_value=0).reindex(columns=["pos", "neu", "neg"], fill_value=0).round(3))
topic_sent["n"] = df[df.topic_id >= 0].topic_label.value_counts()
topic_sent["avg_rating"] = df[df.topic_id >= 0].groupby("topic_label").rating.mean().round(2)
topic_sent = topic_sent.sort_values("neg", ascending=False)
top_share = float(df[df.topic_id >= 0].topic_id.value_counts(normalize=True).max())
outlier_ratio = float((df.topic_id == -1).mean())
kpi = [("감성 vs 별점 일치율(평점3 제외)", ">= 70%", f"{agree:.1%}", agree >= 0.70),
       ("감성 vs 별점 macro-F1(중립 포함)", "참고", f"{macro_f1:.3f}", None),
       ("토픽 수", "8~20", str(N_TOPICS), 8 <= N_TOPICS <= 20),
       ("최대 토픽 비중", "<= 40%", f"{top_share:.1%}", top_share <= 0.40),
       ("아웃라이어 비율", "<= 15%", f"{outlier_ratio:.1%}", outlier_ratio <= 0.15),
       ("체험단 리뷰 제외", "제외", f"{inc_share:.1%} 제외", True)]

# ---------- 5. 세그먼트 (피부 타입) 요약 ----------
tr = df[df.split == "train"]
seg = tr.groupby("skin_type").agg(
    n_reviews=("rating", "size"), avg_rating=("rating", "mean"), recommend_rate=("is_recommended", "mean"),
    avg_price_usd=("price_usd", "mean"), pos_share=("sentiment", lambda s: (s == "pos").mean()),
    neg_share=("sentiment", lambda s: (s == "neg").mean())).round(3)
share = (tr[tr.topic_id >= 0].groupby("skin_type").topic_label.value_counts(normalize=True)
         .unstack(fill_value=0).round(3))
overall = tr[tr.topic_id >= 0].topic_label.value_counts(normalize=True)
lift = (share / overall).round(2)       # 1보다 크면 그 피부 타입이 유독 많이 말하는 토픽


def js(p, q):
    p, q = np.asarray(p) + 1e-12, np.asarray(q) + 1e-12
    p, q = p / p.sum(), q / q.sum()
    m = (p + q) / 2
    return float(np.sqrt(0.5 * (p * np.log2(p / m)).sum() + 0.5 * (q * np.log2(q / m)).sum()))


js_mat = pd.DataFrame({a: {b: round(js(share.loc[a], share.loc[b]), 3) for b in share.index} for a in share.index})

# ---------- 6. 페르소나 카드 (노트북 03 build_card 와 같은 규칙) ----------
def pick_reviews(g):
    out = []
    for cond in [g.rating >= 5, g.rating.between(3, 4), g.rating <= 2]:
        pool = g[cond & g.review_text.str.len().between(80, 400)]
        if len(pool):
            out.append(pool.sample(1, random_state=SEED).review_text.iloc[0])
    return out


cards = {}
for skin, g in tr.groupby("skin_type"):
    t = g[g.topic_id >= 0].topic_label.value_counts(normalize=True).head(5)
    lk = lift.loc[skin].sort_values(ascending=False).head(3)
    cards[skin] = {
        "segment": skin, "n_reviews": int(len(g)), "avg_rating": round(float(g.rating.mean()), 2),
        "recommend_rate": round(float(g.is_recommended.mean()), 2),
        "avg_price_usd": round(float(g.price_usd.mean()), 1),
        "rating_dist": {int(k): round(float(v), 2) for k, v in g.rating.value_counts(normalize=True).sort_index().items()},
        "top_topics": {k: round(float(v), 2) for k, v in t.items()},
        "distinctive_topics": {k: float(v) for k, v in lk.items()},
        "sentiment": {"pos": round(float((g.sentiment == "pos").mean()), 2), "neg": round(float((g.sentiment == "neg").mean()), 2)},
        "sample_reviews": pick_reviews(g),
    }

# ---------- 7. 저장 ----------
keep = ["product_id", "product_name", "brand_name", "price_usd", "secondary_category", "tertiary_category",
        "rating", "is_recommended", "helpfulness", "submission_time", "review_title", "review_text", "skin_type",
        "split", "topic_id", "topic_label", "sentiment", "sentiment_score"]
df[keep].to_csv(OUT / "reviews_labeled.csv", index=False, encoding="utf-8")
json.dump(cards, open(OUT / "personas_auto.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
topic_sent.to_csv(OUT / "topic_sentiment.csv")
json.dump(topics, open(OUT / "topics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
seg.to_csv(OUT / "segment_summary.csv")
share.T.to_csv(OUT / "segment_topic_share.csv")
lift.T.to_csv(OUT / "segment_topic_lift.csv")
js_mat.to_csv(OUT / "segment_topic_js.csv")

n_cells = (df[df.split == "holdout"].groupby(["product_id", "skin_type"]).size() >= 5).sum()
lines = [
    "# 리뷰 분석·세그먼트 요약 (로컬 실행 — TF-IDF+NMF·VADER 기준선)", "",
    f"- 데이터: 세포라 스킨케어 리뷰 원본 {n_raw:,}건 → 정리 후 {n_clean:,}건 → 분석 표본 {len(df):,}건 "
    f"(리뷰 많은 제품 {df.product_id.nunique()}개, 제품×피부타입 칸당 최대 {CAP_PER_CELL}건)",
    f"- 분할: train {int((df.split == 'train').sum()):,} / holdout {int((df.split == 'holdout').sum()):,} (평점 비율 유지)",
    f"- 검증에 쓸 수 있는 칸(holdout 리뷰 5건 이상인 제품×피부타입): {int(n_cells)}개",
    f"- 토픽: TF-IDF + NMF {N_TOPICS}개 (train에서 학습), 어디에도 약하게 걸린 하위 5%는 Outlier",
    f"- 감성: VADER. 평점(4~5=긍정, 1~2=부정)과 일치율 {agree:.0%} (평점 3 제외)", "",
    f"- 체험단·무료 제공 리뷰 {inc_share:.1%} 제외 (평균 평점 {inc_rating:.2f} vs 일반 {org_rating:.2f} → 그대로 두면 패널이 후하게 학습됨). 제외 후 {n_organic:,}건",
    "", "## 품질 KPI (13주차 방식)", "", "| 지표 | 목표 | 결과 | 판정 |", "|---|---|---|---|",
    *[f"| {a} | {b} | {c} | {'PASS' if d else ('INFO' if d is None else 'FAIL')} |" for a, b, c, d in kpi], "",
    "## 토픽", "", "| 토픽 | 비중 | 대표 단어 |", "|---|---|---|",
    *[f"| {v['label']} | {v['share']:.1%} | {', '.join(v['top_words'])} |" for v in topics.values()], "",
    "## 토픽별 감성 (부정 비율 높은 순)", "", topic_sent.to_markdown(), "",
    "## 피부 타입 세그먼트 (train)", "", seg.to_markdown(), "",
    "## 피부 타입별로 유독 많이 말하는 토픽 (lift 상위 3)", "",
    *[f"- **{s}**: " + ", ".join(f"{k} ({v}배)" for k, v in cards[s]["distinctive_topics"].items()) for s in cards], "",
    "## 세그먼트끼리 토픽 분포 차이 (JS 거리, 0=같음)", "", js_mat.to_markdown(), "",
]
(OUT / "분석요약.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
