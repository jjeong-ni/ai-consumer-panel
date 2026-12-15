"""대시보드 '작동 원리 · 코드' 탭에 보여 줄 단계별 코드 → sync.py 가 code_steps.json 으로 만든다.

④·⑤·⑥은 실제 파일(panel_core.py, 노트북 03)에서 그대로 읽어 온다 → 코드를 고치면 화면도 바뀐다.
①~③은 나연 노트북(01·02) 확정본이 오면 같은 방식으로 바꿀 것 (NB_REVIEW 경로에 두면 자동으로 읽음).
"""
import inspect
import json
from pathlib import Path

import importlib.util

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("panel_src", ROOT / "web" / "panel_core.py")
panel_core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(panel_core)  # 공통 로직 원본에서 함수 소스를 그대로 읽는다
NB_PANEL = ROOT / "03_가상패널_검증.ipynb"
NB_REVIEW = ROOT / "01_리뷰분석_세그먼트.ipynb"  # 나연 노트북 (있으면 우선)


def nb_cell(path: Path, marker: str, fallback: str = "") -> str:
    """노트북에서 marker 문자열이 들어 있는 첫 코드 셀을 돌려준다."""
    if not path.exists():
        return fallback
    nb = json.loads(path.read_text(encoding="utf-8"))
    for c in nb["cells"]:
        src = "".join(c["source"])
        if c["cell_type"] == "code" and marker in src:
            return src
    return fallback


SPLIT = """from sklearn.model_selection import train_test_split

# 세포라 리뷰에서 평점 비율을 유지한 채 80/20으로 나눈다
train_idx, hold_idx = train_test_split(
    df.index, test_size=0.2, random_state=42, stratify=df["rating"])
df["split"] = "train"
df.loc[hold_idx, "split"] = "holdout"   # 검증 전까지 절대 보지 않는 20%"""

TOPIC = """from bertopic import BERTopic
from sentence_transformers import SentenceTransformer

embedder = SentenceTransformer("all-MiniLM-L6-v2")        # 문장 → 384차원 벡터
embeddings = embedder.encode(df["review_text"].tolist())

topic_model = BERTopic(embedding_model=embedder,            # UMAP → HDBSCAN 으로 묶기
                       min_topic_size=30)
df["topic_id"], _ = topic_model.fit_transform(df["review_text"], embeddings)

# Gemma-2b-it 가 토픽 이름을 짓고(topic_label), 리뷰마다 긍·부정을 판정(gemma_sentiment)
# 지시문: "skincare product review" / 불용어: product, skin, skincare, sephora ..."""

SEGMENT = """tr = df[df["split"] == "train"]

seg = tr.groupby("skin_type").agg(
    리뷰수=("review_text", "size"),
    평균평점=("rating", "mean"),
    추천률=("is_recommended", "mean"),
    평균가격=("price_usd", "mean"),
    긍정비율=("gemma_sentiment", lambda s: (s == "positive").mean()),
)
seg["자주_말하는_토픽"] = tr.groupby("skin_type")["topic_label"].agg(
    lambda s: ", ".join(s.value_counts().index[:3]))"""

STEPS = {
    "① 리뷰 수집·분할": {
        "easy": '시험 문제 20%는 봉투에 넣어 봉인해 두고, 나머지 80%로만 공부시킨다.',
        "example": [('리뷰 원문', '평점', '피부타입', '→ split'), ('"Love this cream, so hydrating…"', '5', 'dry', 'train'), ('"Broke me out after 3 days."', '1', 'oily', 'holdout 🔒')],
        "what": "Kaggle 세포라 스킨케어 리뷰를 불러와 학습용 80%, 검증용 20%로 나눈다.",
        "why": "AI가 이미 본 리뷰로 채점하면 정답을 보고 푸는 셈이다. 20%는 끝까지 숨겨 두었다가 채점에만 쓴다.",
        "where": "01_리뷰분석_세그먼트.ipynb",
        "ref": "우리 팀 추가 (검증 설계)",
        "code": nb_cell(NB_REVIEW, "train_test_split", SPLIT),
    },
    "② 토픽·감성": {
        "easy": '수천 장의 포스트잇을 비슷한 말끼리 벽에 붙이고, 무더기마다 이름표를 다는 일.',
        "example": [('리뷰 원문', '→ 토픽', '→ 감성'), ('"So hydrating, no flakes"', '보습', 'positive'), ('"Smells like chemicals"', '향', 'negative')],
        "what": "리뷰를 벡터로 바꾸고 비슷한 것끼리 묶어 토픽(보습·트러블·향 …)을 찾고, 긍·부정을 붙인다.",
        "why": "사람이 수천 건을 읽지 않아도 '무엇을 말하는지'를 숫자로 셀 수 있다. 교수님 아이폰 리뷰 노트북을 화장품용으로 바꾼 코드다. 발표 숫자는 같은 흐름의 빠른 기준선(TF-IDF·NMF, VADER)으로 냈다.",
        "where": "01_리뷰분석_세그먼트.ipynb",
        "ref": "13주차 BERTopic + Gemma",
        "code": nb_cell(NB_REVIEW, "BERTopic", TOPIC),
    },
    "③ 세그먼트": {
        "easy": '같은 피부 타입끼리 한 반으로 모아 반 평균 성적표를 만든다.',
        "example": [('피부타입', '리뷰수', '평균평점', '추천률', '유독 많이 말하는 토픽'), ('건성', '35,504', '4.24', '82%', '건조·민감 1.79배'), ('지성', '31,200', '4.24', '82%', '여드름·트러블 1.69배')],
        "what": "피부 타입(건성·지성·복합성·중성)별로 평점·추천률·가격·자주 말하는 토픽을 모은다.",
        "why": "피부 타입은 리뷰어가 직접 고른 값이라 설명이 쉽고, 마케팅 타깃 구분과 그대로 맞닿는다.",
        "where": "01_리뷰분석_세그먼트.ipynb",
        "ref": "12주차 고객 세그먼트",
        "code": nb_cell(NB_REVIEW, "groupby(\"skin_type\")", SEGMENT),
    },
    "④ 페르소나 만들기": {
        "easy": "반 성적표 + 그 반 학생 일기 3편을 배우에게 주고 '이 사람처럼 연기해' 라고 하는 것.",
        "example": [('카드 항목', '예시 (건성)'), ('평균 평점 · 추천률', '4.24 · 82%'), ('자주 말하는 토픽', '효과 체감 21%, 건조·민감 14%'), ('실제 리뷰 3개', '긍정 1 · 중립 1 · 부정 1')],
        "what": "세그먼트 통계 + 실제 리뷰 3개(긍정·중립·부정)를 카드로 만들고, 그 카드를 AI의 시스템 프롬프트로 넣는다.",
        "why": "'건성 소비자처럼 말해줘'만으로는 AI의 상상일 뿐이다. 실제 숫자와 실제 문장을 근거로 주어 행동을 데이터에 묶는다.",
        "where": "03_가상패널_검증.ipynb · panel_core.py",
        "ref": "11주차 페르소나 에이전트",
        "code": nb_cell(NB_PANEL, "def build_card") + "\n\n# ── 카드 → 시스템 프롬프트 (panel_core.py) ──\n" + inspect.getsource(panel_core.persona_system),
    },
    "⑤ 패널에게 묻기": {
        "easy": '배우들에게 처음 보는 신제품을 건네고, 각자 별점과 한 줄 평을 받아 온다.',
        "example": [('입력', '→ 출력 (JSON)'), ('기획안 (제품명·타깃·성분·제형·효능·차별점)', '{rating: 4, recommend: true, review: "…"} × k명')],
        "what": "기획안만 주고, 가상 소비자 k명이 쓴 별점·추천·리뷰와 마케팅 질문의 답을 JSON으로 받는다.",
        "why": "제품의 실제 리뷰는 하나도 주지 않는다 → 출시 전 신제품 상황과 같다. JSON 스키마를 걸어 답 형식이 깨지지 않게 했다.",
        "where": "panel_core.py",
        "ref": "Claude API (구조화 출력)",
        "code": inspect.getsource(panel_core.ask_panel),
    },
    "⑥ 검증": {
        "easy": '봉인해 둔 20% 시험지를 열어, 배우들의 답이 실제 사람 답과 얼마나 비슷한지 채점한다.',
        "example": [('방식', '평점 오차', '의미'), ('페르소나 패널', '0.62', '리뷰 근거를 준 AI'), ('대조군 AI', '0.65', '근거 없이 답한 AI'), ('기준선', '0.29', 'AI 없이 평균값만 찍기')],
        "what": "숨겨 둔 실제 리뷰와 비교: 평점 오차(MAE), 추천률 오차, 토픽 분포 거리(JS). 근거 없는 AI(대조군)와 평균값 찍기(기준선)도 같이 잰다.",
        "why": "'그럴듯하다'가 아니라 '실제와 얼마나 맞는가'를 숫자로 보여 주기 위해서. 대조군과의 차이가 리뷰 데이터를 준 효과다. 별점은 평균값이 가장 정확했고, 그래서 패널은 걱정을 듣는 데 쓴다.",
        "where": "03_가상패널_검증.ipynb",
        "ref": "우리 팀 추가 (검증 설계)",
        "code": nb_cell(NB_PANEL, "rating_err") + "\n\n# ── 토픽 분포 비교 ──\n" + nb_cell(NB_PANEL, "jensenshannon"),
    },
}
