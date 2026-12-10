"""노트북 01(BERTopic + LLM 라벨링 + 감성 모델 + KPI)을 이 PC에서, API 요금 없이 실행한다.

노트북 01의 셀을 그대로 실행하되 네 가지만 바꾼다.
 1) 데이터: 발표 숫자를 낸 results/reviews_labeled.csv(체험단·중복 제외, 봉인 20% 그대로)에서
    노트북과 같은 규칙(리뷰 많은 제품 150개, 제품×피부 타입 칸당 80건)으로 뽑는다 → 기준선과 같은 리뷰로 비교
 2) HDBSCAN: hdbscan 패키지가 이 PC에서 막혀 scikit-learn의 HDBSCAN을 쓴다(같은 알고리즘, 다른 구현)
 3) 봉인 리뷰의 토픽: 토픽 중심 벡터에 가장 가까운 곳으로 배정(scikit-learn판은 predict가 없음)
 4) 토픽 이름: API 대신 Claude 구독(claude -p)

  python -X utf8 tools/bertopic_local.py topics | labels | sentiment | report
"""
import json, os, pickle, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
if os.environ.get("NLPLIB"): sys.path.insert(0, os.environ["NLPLIB"])
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results_bertopic"; OUT.mkdir(exist_ok=True)
CELLS = ["".join(c["source"]) for c in json.load(open(ROOT / "01_리뷰분석_세그먼트.ipynb", encoding="utf-8"))["cells"] if c["cell_type"] == "code"]
def cell(mark):
    hit = [c for c in CELLS if mark in c]; assert len(hit) == 1, (mark, len(hit)); return hit[0]
ns = {"json": json, "os": os, "re": re, "time": time, "np": np, "pd": pd, "display": print}
exec(cell("TOP_PRODUCTS  ="), ns)
SEED = ns["SEED"]
STATE = OUT / "state.pkl"

def topics():
    df = pd.read_csv(ROOT / "results/reviews_labeled.csv").rename(
        columns={"topic_id": "base_topic", "topic_label": "base_label", "sentiment": "base_sentiment"})
    df["_row"] = df.index
    top = df.product_id.value_counts().head(ns["TOP_PRODUCTS"]).index
    df = df[df.product_id.isin(top)].sample(frac=1, random_state=SEED).groupby(["product_id", "skin_type"]).head(ns["CAP_PER_CELL"]).reset_index(drop=True)
    print(f"표본 {len(df):,}건 · 제품 {df.product_id.nunique()}개 · {df.split.value_counts().to_dict()}", flush=True)
    from sklearn.cluster import HDBSCAN as SK
    class HDBSCAN(SK):
        def __init__(self, min_cluster_size=5, min_samples=None, cluster_selection_method="eom", prediction_data=None):
            super().__init__(min_cluster_size=min_cluster_size, min_samples=min_samples, cluster_selection_method=cluster_selection_method, n_jobs=-1)
            self.prediction_data = prediction_data
    src = cell("topic_model = BERTopic(").replace("from hdbscan import HDBSCAN\n", "")
    a = "all_topics[~tr_mask], _ = topic_model.transform([d for d, m in zip(docs, tr_mask) if not m], E[~tr_mask])"
    assert src.count(a) == 1
    src = src.replace(a, "all_topics[~tr_mask] = nearest(topic_model, E, tr_mask, topics_tr)")
    def nearest(_, E, tr, t):
        ids = np.array(sorted(set(t) - {-1})); C = np.stack([E[tr][t == i].mean(0) for i in ids]); C /= np.linalg.norm(C, axis=1, keepdims=True)
        return ids[(E[~tr] @ C.T).argmax(1)]
    ns.update(df=df, HDBSCAN=HDBSCAN, nearest=nearest)
    exec(src, ns)
    tm, t = ns["topic_model"], ns["df"].topic_id
    raw_out = float((np.array(tm.hdbscan_model.labels_) == -1).mean()) if hasattr(tm.hdbscan_model, "labels_") else None
    pickle.dump({"df": ns["df"], "kw": {int(i): [w for w, _ in tm.get_topic(i)][:10] for i in sorted(set(t)) if i != -1},
                 "reps": {int(i): [r[:280] for r in (tm.get_representative_docs(i) or [])[:4]] for i in sorted(set(t)) if i != -1},
                 "sec": ns["PIPELINE_SEC"], "raw_outlier": raw_out}, open(STATE, "wb"))
    print("처음 아웃라이어(재배정 전):", raw_out)
    for i, w in pickle.load(open(STATE, "rb"))["kw"].items(): print(i, int((t == i).sum()), w)

def labels():
    s = pickle.load(open(STATE, "rb")); ns["df"] = s["df"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}   # API 요금이 나갈 길을 막는다
    claude = shutil.which("claude"); empty = tempfile.mkdtemp(prefix="label_")
    st = json.loads(subprocess.run([claude, "auth", "status"], env=env, capture_output=True, text=True, encoding="utf-8").stdout)
    assert st.get("authMethod") == "claude.ai", "구독 로그인이 아님"
    class R: pass
    class Messages:
        def create(self, model, messages, output_config, **_):
            p = subprocess.run([claude, "-p", "--model", model, "--effort", "low", "--safe-mode", "--tools", "", "--no-session-persistence",
                                "--output-format", "json", "--system-prompt", "You name topics found in customer reviews.",
                                "--json-schema", json.dumps(output_config["format"]["schema"])],
                               input=messages[0]["content"], cwd=empty, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
            r = json.loads(p.stdout)
            if r.get("is_error") or not r.get("structured_output"): sys.exit("호출 실패: " + p.stdout[:500])
            o, b, u = R(), R(), R(); b.type, b.text = "text", json.dumps(r["structured_output"], ensure_ascii=False)
            u.input_tokens = r["usage"].get("input_tokens", 0); u.output_tokens = r["usage"].get("output_tokens", 0)
            o.content, o.usage, o.stop_reason = [b], u, "end_turn"; return o
    class Client: messages = Messages()
    class TM:
        get_topic = staticmethod(lambda i: [(w, 0) for w in s["kw"][i]]); get_representative_docs = staticmethod(lambda i: s["reps"][i])
    ns.update(client=Client(), topic_model=TM())
    src = cell("def label_topic"); src = "SCHEMA = {" + src.split("SCHEMA = {", 1)[1]
    exec(src.split("# Opus 5.5 단가")[0], ns)
    s.update(df=ns["df"], label_map=ns["label_map"], desc=ns["desc_map"], source=ns["source"], tries=ns["tries"], n_calls=len(ns["USAGE"]))
    pickle.dump(s, open(STATE, "wb")); print("라벨링 호출", len(ns["USAGE"]), "회 (구독, API 요금 0원)")

def sentiment():
    import torch
    from transformers import pipeline
    df = pickle.load(open(STATE, "rb"))["df"]; f = OUT / "sentiment_cache.json"
    done = json.load(open(f)) if f.exists() else {}
    clf = pipeline("sentiment-analysis", model="cardiffnlp/twitter-roberta-base-sentiment-latest", device=-1, truncation=True, max_length=256)
    todo = df[~df._row.astype(str).isin(done)].assign(n=lambda d: d.review_text.str.len()).sort_values("n")
    t0 = time.time()
    for k in range(0, len(todo), 1024):
        b = todo.iloc[k:k + 1024]
        with torch.inference_mode():
            for r, p in zip(b._row, clf(b.review_text.tolist(), batch_size=32)): done[str(r)] = [p["label"].lower()[:3], round(p["score"], 3)]
        json.dump(done, open(f, "w")); print(f"{len(done):,}/{len(df):,} {time.time()-t0:.0f}초", flush=True)

def report():
    from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
    s = pickle.load(open(STATE, "rb")); df = s["df"]; done = json.load(open(OUT / "sentiment_cache.json"))
    df["sentiment"] = df._row.map(lambda r: done[str(r)][0])
    L = ["pos", "neu", "neg"]; truth = np.select([df.rating >= 4, df.rating <= 2], ["pos", "neg"], "neu")
    base = df.base_sentiment.astype(str).str.lower().str[:3]; no3 = df.rating != 3
    def q(p): return {"3분류 정확도": accuracy_score(truth, p), "3점 제외 정확도": accuracy_score(truth[no3], p[no3]), "macro-F1": f1_score(truth, p, average="macro", labels=L),
                      **{f"F1 {k}": v for k, v in zip(L, f1_score(truth, p, average=None, labels=L))}}
    def tq(t, out): v = t[~out]; return {"토픽 수": int(v.nunique()), "최대 토픽 비중": v.value_counts(normalize=True).max(), "아웃라이어": out.mean()}
    bo = df.base_label.astype(str).str.contains("Outlier|아웃라이어|미분류") | (pd.to_numeric(df.base_topic, errors="coerce") == -1)
    res = {"표본": len(df), "기준선(TF-IDF·NMF+VADER)": {**q(base), **tq(df.base_label, bo)},
           "BERTopic+LLM라벨+RoBERTa": {**q(df.sentiment), **tq(df.topic_label, df.topic_id == -1)},
           "재배정 전 아웃라이어": s["raw_outlier"], "토픽 계산 초": s["sec"], "라벨 호출": s["n_calls"],
           "라벨 1회 통과": sum(v == 1 for v in s["tries"].values()), "라벨 폴백": sum(v != "llm" for v in s["source"].values())}
    v = df[df.topic_id >= 0]
    ts = v.groupby("topic_label").sentiment.value_counts(normalize=True).unstack(fill_value=0).reindex(columns=L, fill_value=0)
    ts["리뷰수"] = v.topic_label.value_counts(); ts["평균별점"] = v.groupby("topic_label").rating.mean(); ts = ts.sort_values("neg", ascending=False).round(3)
    tr = v[v.split == "train"]; share = tr.groupby("skin_type").topic_label.value_counts(normalize=True).unstack(fill_value=0)
    lift = (share / tr.topic_label.value_counts(normalize=True)).round(2)
    json.dump(res, open(OUT / "kpi_compare.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    json.dump({str(k): {"label": s["label_map"][k], "description": s["desc"].get(k, ""), "source": s["source"][k], "keywords": s["kw"][k]} for k in s["kw"]},
              open(OUT / "topics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ts.to_csv(OUT / "topic_sentiment.csv", encoding="utf-8-sig"); lift.T.to_csv(OUT / "segment_topic_lift.csv", encoding="utf-8-sig")
    print(json.dumps(res, ensure_ascii=False, indent=1, default=float)); print(ts.to_string()); print(lift.T.to_string())
    print(tr.groupby("skin_type").size()); print(confusion_matrix(truth, df.sentiment, labels=L)); print(confusion_matrix(truth, base, labels=L))

if __name__ == "__main__":
    for step in sys.argv[1:]: {"topics": topics, "labels": labels, "sentiment": sentiment, "report": report}[step]()
