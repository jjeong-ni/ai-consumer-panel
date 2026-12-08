"""한국 리뷰에 '세포라 기준 별점'을 붙인다 — 비슷한 세포라 리뷰를 쓴 사람은 별점을 몇 점 줬나?

한국 공개 데이터(je1lee)에는 별점이 없다. 그래서:
  1) 한국어 리뷰와 세포라 영어 리뷰를 같은 '다국어 문장 임베딩' 공간에 넣는다
     (paraphrase-multilingual-MiniLM-L12-v2 — 같은 뜻이면 언어가 달라도 가깝게 놓이도록 학습된 모델, 노트북 01 한국판과 같은 모델)
  2) 한국 리뷰마다 가장 비슷한 세포라 리뷰 K개(기본 20개)를 찾고
  3) 그 사람들이 준 별점의 평균 = rating_est, 별점 분포 = 이웃 별점 비율
검증 (API 비용 0)
  ① 세포라 안에서: 별점을 가린 세포라 리뷰 2,000건에 같은 방법을 쓰면 실제 별점과 얼마나 가까운가 (MAE, 평균값 찍기와 비교)
  ② 한국 리뷰에서: '최악·환불·실망' 같은 말이 든 리뷰가 '인생템·재구매·강추' 리뷰보다 추정 별점이 낮게 나오는가
  ※ 이웃 평균이라 극단값(1점·5점)이 가운데로 당겨진다 → 개별 리뷰 점수보다 '피부 타입별 평균 비교'에 쓴다

입력: results_ko/korea_reviews_split.csv (tools/review_analysis_ko.py 결과), raw_data/reviews_*.csv (세포라)
결과: results_ko/rating_est_ko.csv, results_ko/별점추정_요약.md, personas_ko.json 에 avg_rating·rating_dist 추가
사용: python -X utf8 tools/rating_from_sephora.py      (이 PC: fastembed=onnx, torch 없이 돈다)
"""
import glob
import json
import os
import re

import numpy as np
import pandas as pd

SEED, K, N_SEPHORA, N_VAL = 42, 20, 20000, 2000
SKINS = ["dry", "oily", "combination", "sensitive"]
OUT = "results_ko"
CACHE = "raw_data/emb_cache"
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
POS = r"인생템|재구매|강추|대만족|최고예요|최고에요|정착"
NEG = r"최악|환불|실망|비추|별로예요|별로에요|버렸|안 맞아|트러블이 났|뒤집"
os.makedirs(CACHE, exist_ok=True)


def embed(texts, name):
    """임베딩은 캐시해 둔다 (raw_data/ 는 git에 안 올라감)."""
    f = f"{CACHE}/{name}.npy"
    if os.path.exists(f) and len(np.load(f)) == len(texts):
        return np.load(f)
    from fastembed import TextEmbedding
    m = TextEmbedding(MODEL)
    E = np.array(list(m.embed(texts, batch_size=128)), dtype=np.float32)
    E /= np.linalg.norm(E, axis=1, keepdims=True)
    np.save(f, E)
    return E


def knn_rating(Q, B, ratings, k=K):
    """Q(질문 리뷰) 마다 B(세포라)에서 코사인 유사도 상위 k개 → 이웃 별점 평균·분포·평균 유사도."""
    est, dist, sim = [], [], []
    for i in range(0, len(Q), 1000):
        S = Q[i:i + 1000] @ B.T
        idx = np.argpartition(-S, k, axis=1)[:, :k]
        r = ratings[idx]
        est.append(r.mean(1))
        dist.append(np.stack([(r == s).mean(1) for s in range(1, 6)], 1))
        sim.append(np.take_along_axis(S, idx, 1).mean(1))
    return np.concatenate(est), np.concatenate(dist), np.concatenate(sim)


# --- 세포라 기준 리뷰 ---
sep = pd.concat([pd.read_csv(f, usecols=["rating", "review_text"]) for f in sorted(glob.glob("raw_data/reviews_*.csv"))])
sep = sep.dropna()
sep = sep[sep.review_text.str.len().between(30, 600)].drop_duplicates("review_text")
sep = sep.sample(N_SEPHORA + N_VAL, random_state=SEED).reset_index(drop=True)
print(f"세포라 리뷰 {len(sep):,}건 임베딩…")
Es = embed(sep.review_text.tolist(), f"sephora_{len(sep)}")
base, val = slice(N_VAL, None), slice(0, N_VAL)
Rb = sep.rating.values[base].astype(int)

# ① 세포라 안에서 검증
pv, _, _ = knn_rating(Es[val], Es[base], Rb)
true = sep.rating.values[val]
mae_knn = float(np.abs(pv - true).mean())
mae_mean = float(np.abs(Rb.mean() - true).mean())
corr = float(np.corrcoef(pv, true)[0, 1])
print(f"① 세포라 검증: 이웃 별점 MAE {mae_knn:.2f} vs 평균값 찍기 {mae_mean:.2f} · 상관 {corr:.2f}")

# --- 한국 리뷰 ---
ko = pd.read_csv(f"{OUT}/korea_reviews_split.csv")
ko = ko[ko.skin_type.isin(SKINS) | ko.review_text.str.contains(POS + "|" + NEG)].reset_index(drop=True)
print(f"한국 리뷰 {len(ko):,}건 임베딩… (피부 타입 있는 리뷰 + 검증용 긍정/부정 표현 리뷰)")
Ek = embed(ko.review_text.tolist(), f"korea_{len(ko)}")
ko["rating_est"], D, ko["neighbor_sim"] = knn_rating(Ek, Es[base], Rb)
for s in range(5):
    ko[f"p{s + 1}"] = D[:, s]

# ② 한국 리뷰 검증: 긍정 표현 vs 부정 표현
pos = ko.review_text.str.contains(POS) & ~ko.review_text.str.contains(NEG)
neg = ko.review_text.str.contains(NEG) & ~ko.review_text.str.contains(POS)
gap = float(ko[pos].rating_est.mean() - ko[neg].rating_est.mean())
print(f"② 한국 검증: 긍정 표현 {ko[pos].rating_est.mean():.2f} ({pos.sum()}건) vs 부정 표현 {ko[neg].rating_est.mean():.2f} ({neg.sum()}건)")

ko[["review_id", "skin_type", "split", "rating_est", "neighbor_sim", "p1", "p2", "p3", "p4", "p5"]].round(3).to_csv(
    f"{OUT}/rating_est_ko.csv", index=False, encoding="utf-8-sig")

# --- 페르소나 카드에 넣기 (학습 80%만) ---
tr = ko[(ko.split == "train") & ko.skin_type.isin(SKINS)]
pf = f"{OUT}/personas_ko.json"
P = json.load(open(pf, encoding="utf-8"))
for sk, g in tr.groupby("skin_type"):
    if sk in P:
        P[sk]["avg_rating"] = round(float(g.rating_est.mean()), 2)
        P[sk]["rating_dist"] = {str(s): round(float(g[f"p{s}"].mean()), 2) for s in range(1, 6)}
        P[sk]["rating_source"] = f"세포라 유사 리뷰 {K}개의 별점 평균(추정)"
json.dump(P, open(pf, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

seg = tr.groupby("skin_type").agg(n=("rating_est", "size"), 추정별점=("rating_est", "mean"), 이웃유사도=("neighbor_sim", "mean")).round(2)
KO = {"dry": "건성", "oily": "지성", "combination": "복합성", "sensitive": "민감성"}
seg.index = seg.index.map(KO)
L = ["# 한국 리뷰 별점 추정 — 세포라 기준 (자동 생성)", "",
     f"- 방법: 한국 리뷰마다 의미가 가장 비슷한 세포라 리뷰 {K}개(다국어 임베딩, 세포라 {N_SEPHORA:,}건 중)의 별점 평균",
     f"- ① 세포라 안 검증(별점 가린 {N_VAL:,}건): **MAE {mae_knn:.2f}** (평균값 찍기 {mae_mean:.2f}) · 실제 별점과 상관 {corr:.2f}",
     f"- ② 한국 리뷰 검증: 긍정 표현(인생템·재구매·강추…) **{ko[pos].rating_est.mean():.2f}점** ({int(pos.sum())}건) vs "
     f"부정 표현(최악·환불·실망…) **{ko[neg].rating_est.mean():.2f}점** ({int(neg.sum())}건) → 차이 {gap:.2f}점",
     "- ⚠️ 이웃 평균이라 1점·5점이 가운데로 당겨진다 → 피부 타입끼리 *비교*용. 실제 한국 별점이 생기면(설문·AI Hub) 그걸 쓴다", "",
     "## 피부 타입별 추정 별점 (학습 80%)", seg.to_markdown()]
open(f"{OUT}/별점추정_요약.md", "w", encoding="utf-8").write("\n".join(L))
# 대시보드(한국판 검증 탭)용 요약
json.dump({"k": K, "n_sephora": N_SEPHORA, "n_val": N_VAL, "mae_knn": round(mae_knn, 3), "mae_mean": round(mae_mean, 3),
           "corr": round(corr, 3), "pos": round(float(ko[pos].rating_est.mean()), 2), "neg": round(float(ko[neg].rating_est.mean()), 2),
           "n_pos": int(pos.sum()), "n_neg": int(neg.sum())},
          open(f"{OUT}/rating_check_ko.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n".join(L))
