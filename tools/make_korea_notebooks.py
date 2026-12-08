"""한국판 노트북 2개 생성기: 01_리뷰분석_세그먼트_한국.ipynb · 03_가상패널_검증_한국.ipynb
세포라판(01·03)과 같은 단계·같은 KPI를 쓰되, 한국어 리뷰·별점 없는 데이터에 맞춰 바꾼 버전.
사용: python -X utf8 tools/make_korea_notebooks.py
"""
import ast
import json


def build(path, parts):
    cells = []
    for kind, s in parts:
        s = s.strip("\n")
        if kind == "code":
            ast.parse("\n".join(l for l in s.splitlines() if not l.lstrip().startswith(("!", "%"))))
            cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s})
        else:
            cells.append({"cell_type": "markdown", "metadata": {}, "source": s})
    nb = {"cells": cells, "metadata": {"accelerator": "GPU", "colab": {"provenance": []},
          "kernelspec": {"display_name": "Python 3", "name": "python3"}, "language_info": {"name": "python"}},
          "nbformat": 4, "nbformat_minor": 0}
    json.dump(nb, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(path, len(cells), "cells")


M = lambda s: ("md", s)
C = lambda s: ("code", s)

COMMON_KEY = '''
import anthropic
try:
    from google.colab import userdata
    os.environ["ANTHROPIC_API_KEY"] = userdata.get("ANTHROPIC_API_KEY")
except Exception:
    pass  # Colab이 아니면 환경변수에 미리 넣어 둔다
client = anthropic.Anthropic()
USAGE = []  # 호출마다 토큰 기록 → 비용 확인
PRICE = {"claude-opus-5-5": (4, 20), "claude-haiku-5-5": (0.10, 0.50)}   # 100만 토큰당 $ (입력, 출력)

def cost_report():
    tot = 0
    for model, u in USAGE:
        pi, po = PRICE.get(model, (4, 20))
        tot += (u.input_tokens * pi + (u.cache_creation_input_tokens or 0) * pi * 1.25
                + (u.cache_read_input_tokens or 0) * pi * 0.05 + u.output_tokens * po) / 1e6
    print(f"API {len(USAGE)}회 → 약 ${tot:.2f}")
'''

SKIN_RULES = '''
SKIN_RULES = [   # 본문에서 피부 타입 찾기 (순서 중요: 복합성·수부지를 먼저)
    ("combination", r"복합성|수부지|복합\\s?피부"),
    ("sensitive",   r"민감성|민감한\\s?피부|예민한\\s?피부|피부가\\s?(?:예민|민감)"),
    ("dry",         r"악건성|건성|건조한\\s?피부|피부가\\s?건조"),
    ("oily",        r"지성|개기름|피지가\\s?많"),
]
HAIR = r"두피|모발|샴푸|린스|트리트먼트|염색|머리카락|헤어|탈모|면도"   # 머리·면도 제품은 피부 타입에서 제외
def skin_from_text(t):
    if re.search(HAIR, t): return "unknown"
    for skin, pat in SKIN_RULES:
        if re.search(pat, t): return skin
    return "unknown"
'''

# ============================== 01 한국판 ==============================
nb01 = [
    M("""
# ① 리뷰 분석 · ② 세그먼트·페르소나 — **한국판** (한국에서 파는 화장품)

세포라판 `01_리뷰분석_세그먼트.ipynb`와 **같은 단계·같은 KPI**를 한국어 리뷰에 맞춘 버전.

| | 세포라판 | **한국판 (이 노트북)** |
|---|---|---|
| 데이터 | 세포라 스킨케어 리뷰 80만 건 (CC BY 4.0) | 한국 화장품 리뷰 4.5만 건 (HF `je1lee/aspect_with_reason_cosmetics_v0.1`) **또는 우리가 모은 CSV** |
| 피부 타입 | 리뷰어가 고른 칸 | **리뷰 본문에서 찾기**("건성인데", "수부지라"…) — 직접 밝힌 리뷰만 잡힘(약 8%) |
| 별점 | 있음 → 감성 정답 | **없음** → **세포라 기준 추정**(비슷한 세포라 리뷰 20개의 별점, §4-1) · 감성은 LLM으로, 품질은 *재실행 일치율*·사람 검토로 (CSV에 별점이 있으면 자동으로 별점 비교) |
| 토픽 | BERTopic(영어 MiniLM) | BERTopic(**다국어 MiniLM**) + 데이터에 붙은 **속성 라벨**(효과·보습·자극…)과 비교 |
| 라벨링 | Claude, 한국어 이름 | 같음 |

**런타임 → T4 GPU**, 왼쪽 🔑에 `ANTHROPIC_API_KEY`. 예상 비용: 토픽 이름 ~$0.3 + 감성(Haiku, 1,500건) ~$0.05.
"""),
    C("!pip -q install bertopic sentence-transformers anthropic huggingface_hub"),
    M("## 0. 설정 — 여기만 바꾸면 된다"),
    C('''
SEED          = 42
OWN_CSV       = ""        # 우리가 모은 CSV가 있으면 파일명 (Colab 📁에 업로드). 비우면 공개 데이터 사용
COLUMN_MAP    = {}        # 예: {"리뷰내용": "review_text", "별점": "rating", "피부타입": "skin_type", "상품명": "product_name"}
MAX_TOPICS    = 20
OUTLIER_LIMIT = 0.15
LABEL_MODEL   = "claude-opus-5-5"    # 토픽 이름 (호출 20회 안팎)
SENT_MODEL    = "claude-haiku-5-5"   # 감성 분류 (싸고 빠른 모델로 대량 처리)
SENT_SAMPLE   = 1500                 # 감성은 이만큼만 표본으로 (비용 절약)
SKINS = ["dry", "oily", "combination", "sensitive"]
SKIN_KO = {"dry": "건성", "oily": "지성", "combination": "복합성", "sensitive": "민감성", "unknown": "미상"}
'''),
    M("## 1. 데이터 받기"),
    C('''
import json, os, random, re, time
import numpy as np, pandas as pd
from huggingface_hub import hf_hub_download
''' + SKIN_RULES + '''
if OWN_CSV:
    raw = pd.read_csv(OWN_CSV).rename(columns=COLUMN_MAP)
    raw["aspects"] = raw.get("aspects", "")
else:
    REPO = "je1lee/aspect_with_reason_cosmetics_v0.1"
    d = pd.concat([pd.read_parquet(hf_hub_download(REPO, f"data/{s}-00000-of-00001.parquet", repo_type="dataset"))
                   for s in ["train", "validation"]], ignore_index=True)
    raw = pd.DataFrame({
        "review_text": d.instruction.str.extract(r"Review : (.*?)\\n\\nAnswer", flags=re.S)[0].str.strip(),
        "aspects": d.output.apply(lambda s: "|".join(sorted(set(re.findall(r"Aspect: ([^,]+),", s))))),
    })
print(f"원본 {len(raw):,}건 · 열: {list(raw.columns)}")
raw.head(3)
'''),
    M("## 2. 정제 + 피부 타입 찾기"),
    C('''
df = raw.dropna(subset=["review_text"]).copy()
df["review_text"] = df.review_text.astype(str).str.replace(r"\\s+", " ", regex=True).str.strip()
df = df[df.review_text.str.len() >= 10].drop_duplicates(subset=["review_text"])
HAS_RATING = "rating" in df and df.rating.notna().mean() > 0.5
if "skin_type" in df and df.skin_type.notna().any():
    df["skin_type"] = df.skin_type.map({"건성": "dry", "지성": "oily", "복합성": "combination", "민감성": "sensitive"}).fillna("unknown")
else:
    df["skin_type"] = df.review_text.map(skin_from_text)
df["aspects"] = df.aspects.fillna("").str.replace("보습력/수분감/쿨링감", "보습력/수분감").str.replace("향/냄새", "향")
df = df.reset_index(drop=True)
print(f"정제 후 {len(df):,}건 · 별점 {'있음' if HAS_RATING else '없음'}")
df.skin_type.map(SKIN_KO).value_counts()
'''),
    M("## 3. 80/20 분할 — 피부 타입별로 고르게, 20%는 패널 검증용으로 떼어 둔다"),
    C('''
from sklearn.model_selection import train_test_split
_, ho = train_test_split(df.index, test_size=0.2, stratify=df.skin_type, random_state=SEED)
df["split"] = "train"; df.loc[ho, "split"] = "holdout"
pd.crosstab(df.skin_type.map(SKIN_KO), df.split)
'''),
    M("""
## 4. 토픽 — BERTopic (13주차 설정 + 한국어)
- 임베딩: `paraphrase-multilingual-MiniLM-L12-v2` (한국어 지원) · UMAP·HDBSCAN은 13주차와 같음
- 키워드: 한글 2글자 이상 단어만, 흔한 말(너무·정말·좋아요·제품…)은 뺀다
"""),
    C('''
from bertopic import BERTopic
from sentence_transformers import SentenceTransformer
from umap import UMAP
from hdbscan import HDBSCAN
from sklearn.feature_extraction.text import CountVectorizer

KO_STOP = ["너무", "정말", "진짜", "그냥", "좋아요", "좋네요", "좋습니다", "좋은", "좋고", "제품", "사용", "사용하고", "구매",
           "구매했어요", "생각", "같아요", "같습니다", "있어요", "있습니다", "없어요", "합니다", "해요", "하고", "이번", "계속",
           "많이", "조금", "아주", "그리고", "근데", "역시", "다른", "이거", "제가", "저는", "아직", "항상", "처음", "써보고"]
t0 = time.time()
emb_model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
docs = df.review_text.tolist()
E = emb_model.encode(docs, batch_size=256, normalize_embeddings=True, show_progress_bar=True)
tr_mask = (df.split == "train").values
tr_docs = [d for d, m in zip(docs, tr_mask) if m]

topic_model = BERTopic(
    embedding_model=emb_model,
    umap_model=UMAP(n_neighbors=15, n_components=5, min_dist=0.0, metric="cosine", random_state=SEED),
    hdbscan_model=HDBSCAN(min_cluster_size=max(10, tr_mask.sum() // 100), min_samples=5,
                          cluster_selection_method="eom", prediction_data=True),
    vectorizer_model=CountVectorizer(token_pattern=r"(?u)[가-힣]{2,}", stop_words=KO_STOP, min_df=3),
    calculate_probabilities=False,
)
topics_tr, _ = topic_model.fit_transform(tr_docs, E[tr_mask])
if len(topic_model.get_topic_info()) - 1 > MAX_TOPICS:
    topic_model.reduce_topics(tr_docs, nr_topics=MAX_TOPICS + 1); topics_tr = topic_model.topics_
topics_tr = np.array(topics_tr)
if (topics_tr == -1).mean() > OUTLIER_LIMIT:          # 13주차: 아웃라이어 재배정
    for th in [0.6, 0.5, 0.4, 0.3, 0.0]:
        new = np.array(topic_model.reduce_outliers(tr_docs, topics_tr, strategy="embeddings", embeddings=E[tr_mask], threshold=th))
        if (new == -1).mean() <= OUTLIER_LIMIT: topics_tr = new; break
    topic_model.update_topics(tr_docs, topics=topics_tr.tolist(), vectorizer_model=topic_model.vectorizer_model)
all_topics = np.full(len(df), -1); all_topics[tr_mask] = topics_tr
all_topics[~tr_mask], _ = topic_model.transform([d for d, m in zip(docs, tr_mask) if not m], E[~tr_mask])
df["topic_id"] = all_topics
PIPELINE_SEC = time.time() - t0
info = topic_model.get_topic_info()
print(f"토픽 {len(info) - 1}개 · 아웃라이어 {(df.topic_id == -1).mean():.1%} · {PIPELINE_SEC:.0f}초")
info.head(25)
'''),
    M("""
## 4-1. ⭐ 세포라 기준 별점 — "비슷한 리뷰를 쓴 세포라 사람은 별점을 몇 점 줬나" (API 비용 0)
- 한국 데이터엔 별점이 없다 → 위 다국어 임베딩은 **같은 뜻이면 언어가 달라도 가깝게** 놓이도록 학습된 모델
- 한국 리뷰마다 가장 비슷한 세포라 리뷰 20개를 찾아 그 별점 평균 = `rating_est`, 이웃 별점 비율 = 별점 분포
- 검증 ① 세포라 안에서 별점을 가리고 같은 방법 → MAE (평균값 찍기와 비교) · ② 한국 리뷰 '인생템·재구매' vs '최악·환불' 점수 차
- ⚠️ 이웃 평균이라 1·5점이 가운데로 당겨진다 → 피부 타입끼리 *비교*용 (실제 별점이 생기면 그걸 쓴다)
"""),
    C('''
K_NN, N_SEP, N_VAL = 20, 20000, 2000
POS_RE = r"인생템|재구매|강추|대만족|최고예요|최고에요|정착"
NEG_RE = r"최악|환불|실망|비추|별로예요|별로에요|버렸|안 맞아|트러블이 났|뒤집"
sep = pd.concat([pd.read_csv(hf_hub_download("eyachawechi/my-sephora-data", f, repo_type="dataset"), usecols=["rating", "review_text"])
                 for f in ["reviews_0-250.csv", "reviews_250-500.csv"]]).dropna()
sep = sep[sep.review_text.str.len().between(30, 600)].drop_duplicates("review_text").sample(N_SEP + N_VAL, random_state=SEED).reset_index(drop=True)
Es = emb_model.encode(sep.review_text.tolist(), batch_size=256, normalize_embeddings=True, show_progress_bar=True)
Rb = sep.rating.values[N_VAL:].astype(int)

def knn_rating(Q, B, ratings, k=K_NN):
    est, dist = [], []
    for i in range(0, len(Q), 1000):
        S = Q[i:i + 1000] @ B.T
        r = ratings[np.argpartition(-S, k, axis=1)[:, :k]]
        est.append(r.mean(1)); dist.append(np.stack([(r == s).mean(1) for s in range(1, 6)], 1))
    return np.concatenate(est), np.concatenate(dist)

pv, _ = knn_rating(Es[:N_VAL], Es[N_VAL:], Rb)
true = sep.rating.values[:N_VAL]
RATE_MAE, RATE_BASE = np.abs(pv - true).mean(), np.abs(Rb.mean() - true).mean()
df["rating_est"], RD = knn_rating(E, Es[N_VAL:], Rb)
for s in range(5): df[f"p{s + 1}"] = RD[:, s]
pos = df.review_text.str.contains(POS_RE) & ~df.review_text.str.contains(NEG_RE)
neg = df.review_text.str.contains(NEG_RE) & ~df.review_text.str.contains(POS_RE)
RATE_GAP = df[pos].rating_est.mean() - df[neg].rating_est.mean()
print(f"① 세포라 검증 MAE {RATE_MAE:.2f} (평균값 찍기 {RATE_BASE:.2f}) · ② 한국: 긍정 표현 {df[pos].rating_est.mean():.2f} vs 부정 표현 {df[neg].rating_est.mean():.2f}")
df[df.skin_type.isin(SKINS)].groupby(df.skin_type.map(SKIN_KO)).rating_est.describe().round(2)
'''),
    M("## 5. 토픽 이름 — LLM 라벨링 + 코드 검증 + 3회 재시도 + 키워드 폴백 (13주차 방식)"),
    C(COMMON_KEY + '''
SCHEMA = {"type": "object", "properties": {"label": {"type": "string"}, "description": {"type": "string"}},
          "required": ["label", "description"], "additionalProperties": False}

def validate(label, used):
    if not 2 <= len(label) <= 16: return False, "길이 2~16자"
    if re.search(r"[0-9]", label): return False, "숫자 금지"
    if re.search(r"[A-Za-z]{3,}", label): return False, "영어 금지"
    if label.endswith("?"): return False, "질문형 금지"
    if label.replace(" ", "") in {u.replace(" ", "") for u in used}: return False, "다른 토픽과 중복"
    return True, ""

def label_topic(tid, used):
    kw = [w for w, _ in topic_model.get_topic(tid)][:10]
    reps = [r[:200] for r in topic_model.get_representative_docs(tid)[:4]]
    base = ("한국 화장품 리뷰 토픽입니다. 키워드: " + ", ".join(kw) + "\\n대표 리뷰:\\n- " + "\\n- ".join(reps) +
            "\\n고객이 무엇을 말하는지 12자 이내 한국어 이름과 한 문장 설명을 주세요. 브랜드·제품명·숫자 금지, 없는 내용 지어내지 말 것.")
    msg = base
    for attempt in range(3):
        r = client.messages.create(model=LABEL_MODEL, max_tokens=2000, messages=[{"role": "user", "content": msg}],
                                   output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}})
        USAGE.append((LABEL_MODEL, r.usage))
        if r.stop_reason == "refusal": break
        out = json.loads("".join(b.text for b in r.content if b.type == "text"))
        ok, why = validate(out["label"].strip(), used)
        if ok: return out["label"].strip(), out["description"].strip(), "llm", attempt + 1
        msg = base + f"\\n이전 이름 '{out['label']}' 실패: {why}. 이미 쓴 이름: {sorted(used)}"
    return "키워드: " + "·".join(kw[:2]), "", "fallback", 3

label_map, desc_map, source, tries = {-1: "미분류(아웃라이어)"}, {}, {}, {}
for tid in sorted(t for t in df.topic_id.unique() if t != -1):
    label_map[tid], desc_map[tid], source[tid], tries[tid] = label_topic(tid, set(label_map.values()))
    print(f"T{tid:02d} {label_map[tid]:<14} ({source[tid]}, {tries[tid]}회) — {desc_map[tid]}")
df["topic_label"] = df.topic_id.map(label_map)
cost_report()
'''),
    M("""
## 6. 감성 — LLM 분류 (별점이 없으므로)
- 13주차처럼 *LLM 결과는 코드로 검사*: 형식이 틀린 답은 버리고 비율을 KPI로
- **재실행 일치율**(13주차 KPI): 같은 100건을 한 번 더 분류해 몇 %가 같은지
- CSV에 별점이 있으면 세포라판처럼 **별점 대비 정확도·macro-F1**도 자동 계산
"""),
    C('''
SENT_SCHEMA = {"type": "object", "properties": {"labels": {"type": "array", "items": {"type": "string", "enum": ["pos", "neu", "neg"]}}},
               "required": ["labels"], "additionalProperties": False}

def classify(texts):
    body = "\\n".join(f"{i+1}. {t[:300]}" for i, t in enumerate(texts))
    r = client.messages.create(model=SENT_MODEL, max_tokens=3000,
        messages=[{"role": "user", "content": f"다음 화장품 리뷰 {len(texts)}개의 감성을 순서대로 pos/neu/neg로 분류하세요. "
                   f"칭찬과 불만이 섞이면 neu.\\n{body}"}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SENT_SCHEMA}})
    USAGE.append((SENT_MODEL, r.usage))
    out = json.loads("".join(b.text for b in r.content if b.type == "text"))["labels"]
    return out if len(out) == len(texts) else [None] * len(texts)   # 개수가 다르면 버린다(코드 검증)

samp = df.sample(min(SENT_SAMPLE, len(df)), random_state=SEED).copy()
lab = []
for i in range(0, len(samp), 25):
    lab += classify(samp.review_text.iloc[i:i + 25].tolist())
samp["sentiment"] = lab
FORMAT_FAIL = samp.sentiment.isna().mean()
again = []
for i in range(0, 100, 25):
    again += classify(samp.review_text.iloc[i:i + 25].tolist())
a, b = samp.sentiment.iloc[:100].tolist(), again
AGREE = np.mean([x == y for x, y in zip(a, b) if x and y])
df = df.merge(samp[["sentiment"]], left_index=True, right_index=True, how="left")
print(f"형식 실패 {FORMAT_FAIL:.1%} · 재실행 일치율 {AGREE:.1%}")
if HAS_RATING:
    from sklearn.metrics import accuracy_score, f1_score
    m = df.sentiment.notna() & df.rating.notna()
    truth = np.select([df[m].rating >= 4, df[m].rating <= 2], ["pos", "neg"], "neu")
    ACC = accuracy_score(truth, df[m].sentiment); F1 = f1_score(truth, df[m].sentiment, average="macro")
    print(f"별점 대비 정확도 {ACC:.1%} · macro-F1 {F1:.3f}")
cost_report()
df.sentiment.value_counts(normalize=True).round(3)
'''),
    M("## 7. 토픽별 감성 — 어디서 만족하고 어디서 불만인가 (표본 기준)"),
    C('''
s = df[(df.topic_id >= 0) & df.sentiment.notna()]
ts = s.groupby("topic_label").sentiment.value_counts(normalize=True).unstack(fill_value=0).reindex(columns=["pos", "neu", "neg"], fill_value=0)
ts["리뷰수"] = s.topic_label.value_counts()
ts = ts.sort_values("neg", ascending=False).round(3)
ts.loc[ts.리뷰수 < 20, "주의"] = "20건 미만 — 방향만 참고"
ts
'''),
    M("## 8. 세그먼트(피부 타입) · 페르소나 카드 — 토픽과 속성 라벨 둘 다"),
    C('''
tr = df[(df.split == "train") & df.skin_type.isin(SKINS)]
share = tr[tr.topic_id >= 0].groupby("skin_type").topic_label.value_counts(normalize=True).unstack(fill_value=0)
lift = share / df[(df.split == "train") & (df.topic_id >= 0)].topic_label.value_counts(normalize=True)
asp = df[df.split == "train"].assign(a=df.aspects.str.split("|")).explode("a")
asp = asp[asp.a.astype(bool) & (asp.a != "피부타입")]           # '피부타입' 속성은 찾는 방식 때문에 당연히 높음 → 제외
a_lift = (asp[asp.skin_type.isin(SKINS)].groupby("skin_type").a.value_counts(normalize=True).unstack(fill_value=0)
          / asp.a.value_counts(normalize=True))
for sk in share.index:
    print(f"{SKIN_KO[sk]:4s} 토픽:", ", ".join(f"{k} {v:.2f}배" for k, v in lift.loc[sk].sort_values(ascending=False).head(3).items()))
    if len(a_lift): print("     속성:", ", ".join(f"{k} {v:.2f}배" for k, v in a_lift.loc[sk].sort_values(ascending=False).head(3).items()))

def pick(g, n=3):
    out = []
    for lab in ["pos", "neu", "neg"]:   # 감성이 고르게 — 한쪽으로 치우친 카드 방지
        pool = g[(g.sentiment == lab) & g.review_text.str.len().between(40, 250)]
        if len(pool): out.append(pool.sample(1, random_state=SEED).review_text.iloc[0])
    if len(out) < n:
        out += g[g.review_text.str.len().between(40, 250)].sample(n - len(out), random_state=SEED).review_text.tolist()
    return out[:n]

PERSONAS = {}
for sk, g in tr.groupby("skin_type"):
    PERSONAS[sk] = {
        "segment": sk, "segment_ko": SKIN_KO[sk], "n_reviews": int(len(g)),
        "avg_rating": round(float(g.rating.mean() if HAS_RATING else g.rating_est.mean()), 2),
        "rating_dist": {str(s): round(float(g[f"p{s}"].mean()), 2) for s in range(1, 6)},
        "rating_source": "실제 별점" if HAS_RATING else f"세포라 유사 리뷰 {K_NN}개의 별점 평균(추정)",
        "sentiment": {k: round(float(v), 2) for k, v in g.sentiment.value_counts(normalize=True).items()},
        "top_topics": {k: round(float(v), 2) for k, v in g[g.topic_id >= 0].topic_label.value_counts(normalize=True).head(5).items()},
        "distinctive_topics": {k: round(float(v), 2) for k, v in lift.loc[sk].sort_values(ascending=False).head(3).items()},
        "distinctive_aspects": {k: round(float(v), 2) for k, v in a_lift.loc[sk].sort_values(ascending=False).head(3).items()} if len(a_lift) else {},
        "sample_reviews": pick(g),
    }
pd.DataFrame(PERSONAS).T[["segment_ko", "n_reviews", "top_topics", "distinctive_aspects"]]
'''),
    M("## 9. 품질 KPI 리포트 (13주차 형식 — 별점이 없어서 바뀐 항목 표시)"),
    C('''
n_topics = int((info.Topic >= 0).sum())
top_share = df[df.topic_id >= 0].topic_id.value_counts(normalize=True).max()
outlier = (df.topic_id == -1).mean()
llm_ok = sum(1 for t in source if source[t] == "llm") / max(1, len(source))
mark = lambda ok: "PASS" if ok else "FAIL"
rows = [
    ("감성 형식 실패율(코드 검증)", "<= 5%", f"{FORMAT_FAIL:.1%}", mark(FORMAT_FAIL <= 0.05)),
    ("감성 재실행 일치율", ">= 90%", f"{AGREE:.1%}", mark(AGREE >= 0.90)),
    ("세포라 기준 별점 추정 MAE(세포라 검증)", f"< {RATE_BASE:.2f}", f"{RATE_MAE:.2f}", mark(RATE_MAE < RATE_BASE)),
    ("추정 별점: 긍정 표현 − 부정 표현", "> 0.3점", f"{RATE_GAP:.2f}", mark(RATE_GAP > 0.3)),
    ("별점 대비 감성 정확도", ">= 70%", f"{ACC:.1%}" if HAS_RATING else "별점 없음", mark(ACC >= 0.70) if HAS_RATING else "N/A"),
    ("토픽 수", f"5~{MAX_TOPICS}", str(n_topics), mark(5 <= n_topics <= MAX_TOPICS)),
    ("최대 토픽 비중", "<= 40%", f"{top_share:.1%}", mark(top_share <= 0.40)),
    ("아웃라이어 비율", f"<= {OUTLIER_LIMIT:.0%}", f"{outlier:.1%}", mark(outlier <= OUTLIER_LIMIT)),
    ("토픽 라벨 LLM 통과율", "참고", f"{llm_ok:.0%}", "INFO"),
    ("피부 타입 찾은 리뷰", "참고", f"{(df.skin_type != 'unknown').mean():.1%}", "INFO"),
    ("감성 사람 검토 50건 일치", ">= 80%", "팀원이 직접", "TODO"),
    ("라벨 가독성 (사람 1~5점)", ">= 4.0", "팀원이 직접", "TODO"),
]
print("=" * 78)
for r in rows: print(f"{r[0]:26s}{r[1]:>10s}{r[2]:>14s}   {r[3]}")
print("=" * 78)
'''),
    M("## 10. 저장 → 노트북 03 한국판의 입력"),
    C('''
keep = [c for c in ["review_text", "skin_type", "aspects", "rating", "rating_est", "product_name", "brand_name", "price_krw",
                    "split", "topic_id", "topic_label", "sentiment"] if c in df]
df[keep].to_csv("reviews_labeled_ko.csv", index=False, encoding="utf-8-sig")
json.dump(PERSONAS, open("personas_ko.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
json.dump({str(k): {"label": label_map[k], "description": desc_map.get(k, ""), "source": source.get(k, "outlier"),
                    "keywords": [w for w, _ in topic_model.get_topic(k)][:10] if k != -1 else []} for k in label_map},
          open("topics_ko.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
ts.to_csv("topic_sentiment_ko.csv", encoding="utf-8-sig")
print("저장: reviews_labeled_ko.csv · personas_ko.json · topics_ko.json · topic_sentiment_ko.csv → 정은에게")
try:
    from google.colab import files
    for f in ["reviews_labeled_ko.csv", "personas_ko.json", "topics_ko.json", "topic_sentiment_ko.csv"]: files.download(f)
except Exception:
    pass
'''),
]

# ============================== 03 한국판 ==============================
nb03 = [
    M("""
# ③ AI 소비자 패널 — **한국판** (가상 패널 만들기 + 검증)

세포라판 `03_가상패널_검증.ipynb`와 같은 구조. 다른 점:
- 데이터에 **제품명·별점이 없어서** '제품 × 피부 타입' 칸 대신 **'카테고리 × 피부 타입'** 칸으로 검증한다
  (패널에게 "최근 쓴 수분크림 리뷰를 써 달라" → 같은 피부 타입의 **숨겨 둔 실제 리뷰**와 비교)
- 검증 지표: **무엇을 말하나**(토픽 분포 JS 거리) + **어떻게 말하나**(말투 유사도, 14주차 Ch11 방식). 별점이 있는 CSV면 평점 MAE도 자동
- 패널은 **한국어로, 원화로** 답한다 → 라이브 시연에 한국 제품 컨셉을 그대로 넣을 수 있다

> 💰 기본 설정: 피부 타입 4 × 카테고리 5 × (페르소나 + 대조군) = **40회 호출, 약 $1**. 키는 Colab 🔑 Secrets에만.
"""),
    C("!pip -q install anthropic sentence-transformers scipy"),
    M("## 0. 설정"),
    C('''
DATA_PATH   = "reviews_labeled_ko.csv"   # 노트북 01 한국판 결과 (또는 GitHub results_ko/korea_reviews_split.csv)
PERSONA_PATH= "personas_ko.json"         # 없으면 아래에서 자동 생성
MODEL       = "claude-opus-5-5"
CATEGORIES  = ["수분크림", "토너", "클렌저", "선크림", "세럼"]
K_PER_CALL  = 5
SEED        = 42
SKIN_KO = {"dry": "건성", "oily": "지성", "combination": "복합성", "sensitive": "민감성"}
'''),
    M("## 1. 데이터 · 페르소나 카드"),
    C('''
import os, json, random, re
import numpy as np, pandas as pd
df = pd.read_csv(DATA_PATH)
df = df[df.skin_type.isin(SKIN_KO)]
TOPIC_COL = "topic_label" if "topic_label" in df and df.topic_label.notna().any() else "aspects"
if TOPIC_COL == "aspects":   # 01을 아직 안 돌렸으면 속성 라벨을 토픽 대신 사용
    df = df.assign(aspects=df.aspects.fillna("").str.split("|").str[0].replace("", np.nan))
train, hold = df[df.split == "train"], df[df.split == "holdout"]
HAS_RATING = "rating" in df and df.rating.notna().mean() > 0.5
print(f"train {len(train):,} / holdout {len(hold):,} · 토픽 기준 열: {TOPIC_COL} · 별점 {'있음' if HAS_RATING else '없음'}")

if os.path.exists(PERSONA_PATH):
    PERSONAS = json.load(open(PERSONA_PATH, encoding="utf-8"))
else:
    PERSONAS = {}
    for sk, g in train.groupby("skin_type"):
        PERSONAS[sk] = {"segment": sk, "segment_ko": SKIN_KO[sk], "n_reviews": int(len(g)),
                        "top_topics": {k: round(float(v), 2) for k, v in g[TOPIC_COL].value_counts(normalize=True).head(5).items()},
                        "sample_reviews": g[g.review_text.str.len().between(40, 250)].sample(3, random_state=SEED).review_text.tolist()}
pd.DataFrame(PERSONAS).T[["segment_ko", "n_reviews", "top_topics"]]
'''),
    M("## 2. 패널 호출 함수 — 페르소나(카드 있음) vs 대조군(카드 없음)"),
    C(COMMON_KEY + '''
SCHEMA = {"type": "object", "properties": {"reviews": {"type": "array", "items": {
    "type": "object", "properties": {"rating": {"type": "integer"}, "recommend": {"type": "boolean"}, "review": {"type": "string"}},
    "required": ["rating", "recommend", "review"], "additionalProperties": False}}},
    "required": ["reviews"], "additionalProperties": False}

def persona_system(card):
    lines = [f"당신은 한국 온라인몰에서 화장품을 사는 {card['segment_ko']} 피부 소비자 패널입니다.",
             f"실제 {card['segment_ko']} 피부 리뷰 {card['n_reviews']:,}건에서 나온 특징을 따르세요.",
             f"- 자주 말하는 주제(비중): {card['top_topics']}"]
    dist = card.get("distinctive_aspects") or card.get("distinctive_topics")
    if dist: lines.append(f"- 다른 피부 타입보다 유독 많이 말하는 것(배수): {dist}")
    if card.get("sentiment"): lines.append(f"- 감성 비율: {card['sentiment']}")
    if card.get("avg_rating"):
        src = " (비슷한 리뷰를 쓴 세포라 소비자의 별점으로 추정)" if "추정" in card.get("rating_source", "") else ""
        lines.append(f"- 평균 별점{src}: {card['avg_rating']} / 5, 별점 분포: {card.get('rating_dist', '-')}")
    lines += ["- 실제 리뷰 예시:", *[f"  * {r}" for r in card["sample_reviews"]],
              "이 사람들처럼 같은 관심사·같은 말투(구어체, 짧은 문장)로 쓰세요. 패널끼리 의견이 달라도 됩니다."]
    return "\\n".join(lines)

CONTROL_SYSTEM = "당신은 한국 온라인몰에서 화장품을 사는 소비자 패널입니다."

def ask_panel(user, card=None):
    r = client.messages.create(
        model=MODEL, max_tokens=4000,
        system=persona_system(card) if card else CONTROL_SYSTEM,
        messages=[{"role": "user", "content": user}],
        cache_control={"type": "ephemeral"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}})
    USAGE.append((MODEL, r.usage))
    if r.stop_reason == "refusal": return []
    out = json.loads("".join(b.text for b in r.content if b.type == "text"))["reviews"]
    for x in out: x["rating"] = int(min(5, max(1, x["rating"])))
    return out

def category_prompt(cat, k=K_PER_CALL):
    return (f"최근 몇 주 동안 {cat}를 써 본 패널 {k}명이 각자 온라인몰에 리뷰를 남깁니다. "
            f"각자 별점(1~5), 추천 여부, 1~3문장 한국어 리뷰를 주세요. 브랜드명은 쓰지 마세요.")
'''),
    M("## 3. 전체 실행 (결과는 `panel_raw_ko.json`에 저장 — 다시 돌려도 이미 한 칸은 건너뛴다)"),
    C('''
from tqdm.auto import tqdm
CACHE = "panel_raw_ko.json"
raw = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
for sk in tqdm(PERSONAS):
    for cat in CATEGORIES:
        for mode in ["persona", "control"]:
            key = f"{sk}|{cat}|{mode}"
            if key in raw: continue
            raw[key] = ask_panel(category_prompt(cat), PERSONAS[sk] if mode == "persona" else None)
            json.dump(raw, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
syn = pd.DataFrame([{"skin_type": k.split("|")[0], "category": k.split("|")[1], "mode": k.split("|")[2], **r}
                    for k, revs in raw.items() for r in revs])
print(syn.groupby("mode").size()); cost_report()
syn.head()
'''),
    M("""
## 4. 검증 ① — 무엇을 말하는가 (토픽 분포 JS 거리)
가상 리뷰와 실제 holdout 리뷰를 **같은 방법**으로 토픽에 배정(train 토픽별 임베딩 중심점 중 가장 가까운 곳) → 피부 타입별 분포 비교. **0에 가까울수록 실제와 같다.**
"""),
    C('''
from sentence_transformers import SentenceTransformer
from scipy.spatial.distance import jensenshannon
emb = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
tr = train.dropna(subset=[TOPIC_COL])
tr = tr[~tr[TOPIC_COL].astype(str).str.contains("미분류|아웃라이어")].groupby(TOPIC_COL).head(300)
E = emb.encode(tr.review_text.tolist(), normalize_embeddings=True, show_progress_bar=False)
labels = sorted(tr[TOPIC_COL].unique())
cent = np.stack([E[(tr[TOPIC_COL] == l).values].mean(0) for l in labels]); cent /= np.linalg.norm(cent, axis=1, keepdims=True)
assign = lambda texts: [labels[i] for i in (emb.encode(list(texts), normalize_embeddings=True, show_progress_bar=False) @ cent.T).argmax(1)]
real = hold.assign(topic=assign(hold.review_text))
syn["topic"] = assign(syn.review)
dist = lambda d: d.topic.value_counts(normalize=True).reindex(labels, fill_value=0).values
js = pd.DataFrame([{"skin_type": SKIN_KO[sk], "mode": m,
                    "JS": jensenshannon(dist(real[real.skin_type == sk]), dist(syn[(syn.skin_type == sk) & (syn["mode"] == m)]), base=2)}
                   for sk in PERSONAS for m in ["persona", "control"]]).pivot(index="skin_type", columns="mode", values="JS").round(3)
js.loc["평균"] = js.mean()
js
'''),
    M("## 5. 검증 ② — 그 피부 타입 사람처럼 말하는가 (말투 유사도, 14주차 Ch11 브랜드 보이스 임베딩 응용)"),
    C('''
rng = np.random.default_rng(SEED)
rows = []
for sk in PERSONAS:
    rt = real[real.skin_type == sk].review_text.tolist(); idx = rng.permutation(len(rt)); h = len(rt) // 2
    c = emb.encode([rt[i] for i in idx[:h]], normalize_embeddings=True, show_progress_bar=False).mean(0); c /= np.linalg.norm(c)
    row = {"skin_type": SKIN_KO[sk], "사람(나머지 절반)": (emb.encode([rt[i] for i in idx[h:]], normalize_embeddings=True, show_progress_bar=False) @ c).mean()}
    for m in ["persona", "control"]:
        row[m] = (emb.encode(syn[(syn.skin_type == sk) & (syn["mode"] == m)].review.tolist(), normalize_embeddings=True, show_progress_bar=False) @ c).mean()
    rows.append(row)
voice = pd.DataFrame(rows).set_index("skin_type").round(3); voice.loc["평균"] = voice.mean()
voice   # persona가 control보다 크고 '사람' 값에 가까울수록 좋다
'''),
    M("## 6. 검증 ③ — 피부 타입별 '유독 많이 말하는 것'을 패널도 말하는가"),
    C('''
KEYS = {"dry": r"보습|촉촉|건조|당김", "oily": r"유분|번들|산뜻|피지|개운|쿨링", "combination": r"건조|유분|번들|흡수",
        "sensitive": r"자극|따가|순하|트러블|성분|진정"}
rows = []
for sk, pat in KEYS.items():
    if sk not in PERSONAS: continue
    r = {"skin_type": SKIN_KO[sk], "실제": real[real.skin_type == sk].review_text.str.contains(pat).mean()}
    for m in ["persona", "control"]:
        r[m] = syn[(syn.skin_type == sk) & (syn["mode"] == m)].review.str.contains(pat).mean()
    rows.append(r)
kw = pd.DataFrame(rows).set_index("skin_type").round(3)
kw   # 실제 비율에 persona가 더 가까우면 → 세그먼트 특성이 살아 있다
'''),
    M("## 7. 저장 + 그래프"),
    C('''
import matplotlib.pyplot as plt
fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
js.drop("평균")[["persona", "control"]].plot.bar(ax=ax[0], color=["#2b6cb0", "#a0aec0"]); ax[0].set_title("Topic JS (lower = closer)")
voice.drop("평균")[["사람(나머지 절반)", "persona", "control"]].plot.bar(ax=ax[1], color=["#2f855a", "#2b6cb0", "#a0aec0"]); ax[1].set_title("Voice similarity")
for a in ax: a.set_xlabel(""); a.tick_params(axis="x", rotation=0)
plt.tight_layout(); plt.savefig("validation_ko.png", dpi=200); plt.show()
js.to_csv("panel_topic_js_ko.csv", encoding="utf-8-sig"); voice.to_csv("panel_voice_ko.csv", encoding="utf-8-sig")
kw.to_csv("panel_keyword_ko.csv", encoding="utf-8-sig"); syn.to_csv("panel_synthetic_reviews_ko.csv", index=False, encoding="utf-8-sig")
print("저장: panel_topic_js_ko.csv · panel_voice_ko.csv · panel_keyword_ko.csv · panel_synthetic_reviews_ko.csv · validation_ko.png")
'''),
    M("## 8. 🎬 라이브 시연 — 한국 제품 컨셉 넣기 (호출 4회)"),
    C('''
def panel_test(concept, price_krw, k=3):
    out = []
    for sk, card in PERSONAS.items():
        user = (f"신제품 컨셉: {concept} / 가격 {price_krw:,}원.\\n"
                f"패널 {k}명이 출시 후 몇 주 써 봤다고 상상하고, 각자 별점(1~5)·추천 여부·1~3문장 한국어 리뷰를 주세요.")
        for r in ask_panel(user, card): out.append({"피부": SKIN_KO[sk], **r})
    res = pd.DataFrame(out)
    display(res.groupby("피부").agg(평균별점=("rating", "mean"), 추천률=("recommend", "mean")).round(2))
    cost_report()
    return res

panel_test("지성·트러블 피부를 위한 가벼운 세라마이드 수분 젤", 28000)
'''),
    M("""
## 결과 읽는 법 (발표용)
- **JS 거리**: 페르소나 < 대조군 이면 → 리뷰 데이터를 준 패널이 *실제 그 피부 타입이 말하는 주제*에 더 가깝다
- **말투 유사도**: 페르소나가 대조군보다 '사람' 값에 가까우면 → *그 사람들처럼 말한다*
- **키워드 비율**: 건성은 보습, 지성은 유분·쿨링, 민감성은 자극·성분 — 실제 비율을 패널이 따라가는지
- 한계: 피부 타입은 본문에 직접 쓴 사람만 잡힘(약 8%) · 별점·제품명 없음 → 평점 정확도는 세포라판에서 검증
"""),
]

build("01_리뷰분석_세그먼트_한국.ipynb", nb01)
build("03_가상패널_검증_한국.ipynb", nb03)
