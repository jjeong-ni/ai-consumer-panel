"""노트북 03(가상 패널 + 검증)을 API 키 없이 Claude 구독으로 실행한다.

노트북 03의 셀을 그대로 실행하고, AI를 부르는 ask_panel 하나만 `claude -p`(Claude Code) 호출로 바꾼다.
먼저 본인이 터미널에서 `claude auth login --claudeai` 로 구독 계정에 로그인해야 한다.

  python -P -X utf8 tools/panel_subscription.py --limit 1   # 1회만 시험
  python -P -X utf8 tools/panel_subscription.py             # 전체(40회). 끊겨도 이어서 실행
  python -P -X utf8 tools/panel_subscription.py --fake DIR  # AI 없이 흐름만 점검(가짜 답, DIR에 저장)
"""
import argparse, json, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--limit", type=int, help="새 호출을 이 횟수만 하고 멈춘다")
ap.add_argument("--fake", help="가짜 답으로 점검할 때의 저장 폴더")
args = ap.parse_args()
OUT = Path(args.fake).resolve() if args.fake else ROOT / "results"
OUT.mkdir(parents=True, exist_ok=True)
if args.fake and OUT == ROOT / "results":
    sys.exit("가짜 답은 results/ 에 저장할 수 없음")

# API 키·다른 세션의 설정을 물려받지 않게 지운다 → API 요금이 나갈 길을 막는다
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}
_DEMO_DIR = os.path.join(os.path.expanduser("~"), ".claude-demo")   # 시연 전용 계정(jjeongni1241) 로그인 폴더
if os.path.isdir(_DEMO_DIR):
    ENV["CLAUDE_CONFIG_DIR"] = _DEMO_DIR
CLAUDE = shutil.which("claude")
EMPTY = tempfile.mkdtemp(prefix="panel_")   # 프로젝트 파일·CLAUDE.md가 섞이지 않게 빈 폴더에서 실행

if not args.fake:
    st = json.loads(subprocess.run([CLAUDE, "auth", "status"], env=ENV, capture_output=True, text=True, encoding="utf-8").stdout)
    if st.get("authMethod") != "claude.ai":
        sys.exit(f"구독 로그인이 아님(authMethod={st.get('authMethod')}) → `claude auth login --claudeai` 먼저")

cells = ["".join(c["source"]) for c in json.load(open(ROOT / "03_가상패널_검증.ipynb", encoding="utf-8"))["cells"] if c["cell_type"] == "code"]
def cell(mark):
    hit = [c for c in cells if mark in c]
    assert len(hit) == 1, (mark, len(hit))
    return hit[0]

try:
    import sentence_transformers  # noqa: F401
except ImportError:                          # 설치가 깨진 PC: 같은 all-MiniLM-L6-v2 모델의 ONNX판(fastembed)으로 대신한다
    import types
    import numpy as np
    from fastembed import TextEmbedding
    class SentenceTransformer:
        def __init__(self, name): self.m = TextEmbedding(f"sentence-transformers/{name}")
        def encode(self, texts, **_):
            v = np.stack(list(self.m.embed(list(texts))))
            return v / np.linalg.norm(v, axis=1, keepdims=True)
    sys.modules["sentence_transformers"] = types.SimpleNamespace(SentenceTransformer=SentenceTransformer)

os.chdir(OUT)
ns = {"display": print}
exec(cell("DATA_PATH     ="), ns)
ns["DATA_PATH"] = str(ROOT / "results" / "reviews_labeled.csv")
exec(cell("df = pd.read_csv(DATA_PATH)"), ns)
card_file = OUT / "personas_auto.json"      # 대시보드가 쓰는 카드(항목이 더 많음)를 노트북 셀이 덮어쓰지 않게 되돌린다
old = card_file.read_bytes() if card_file.exists() else None
exec(cell("def build_card"), ns)
if old is not None: card_file.write_bytes(old)
exec(cell("cells = (hold.groupby"), ns)
c4 = cell("def persona_system")
exec("SCHEMA = {" + c4.split("SCHEMA = {", 1)[1].split("USAGE = []", 1)[0], ns)   # 스키마·페르소나·대조군 프롬프트만

LOG = OUT / "panel_run_log.jsonl"
n_calls = 0
class Stop(Exception): pass

def ask_panel(product, card=None, k=ns["K_PER_CALL"]):
    global n_calls
    if args.limit is not None and n_calls >= args.limit:
        raise Stop
    n_calls += 1
    if args.fake:
        return [{"rating": random.randint(3, 5), "recommend": True, "review": f"FAKE {random.random()} my dry skin felt soft"} for _ in range(k)]
    system = ns["persona_system"](card) if card else ns["CONTROL_SYSTEM"]
    user = (f"Product: {product['product_name']} by {product['brand_name']}, ${product['price_usd']}.\n"
            f"Imagine {k} different panel members each bought and used it for a few weeks. "
            f"For each, give a star rating (1-5), whether they recommend it, and a 2-4 sentence review in English.")
    p = subprocess.run([CLAUDE, "-p", "--model", ns["MODEL"], "--effort", "low", "--safe-mode", "--tools", "",
                        "--no-session-persistence", "--output-format", "json", "--system-prompt", system,
                        "--json-schema", json.dumps(ns["SCHEMA"])],
                       input=user, cwd=EMPTY, env=ENV, capture_output=True, text=True, encoding="utf-8", timeout=300)
    try:
        r = json.loads(p.stdout)
    except json.JSONDecodeError:
        sys.exit(f"호출 실패: {p.stdout[:500]} {p.stderr[:500]}")
    out = (r.get("structured_output") or {}).get("reviews")
    if r.get("is_error") or not out or len(out) != k:
        sys.exit(f"호출 실패(여기까지는 저장됨): {json.dumps(r, ensure_ascii=False)[:800]}")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"product_id": str(product["product_id"]), "mode": "persona" if card else "control",
                            "models": list(r.get("modelUsage", {})), "api_equiv_usd": r.get("total_cost_usd")}) + "\n")
    for x in out: x["rating"] = int(min(5, max(1, x["rating"])))
    return out

ns["ask_panel"] = ask_panel
ns["cost_report"] = lambda: print(f"이번 실행 호출 {n_calls}회 (구독 사용, API 키 없음)")
try:
    exec(cell('CACHE = "panel_raw.json"'), ns)
except Stop:
    print(f"{n_calls}회 호출하고 멈춤 → {OUT / 'panel_raw.json'}")
    sys.exit()
for mark, show in [("summary = pd.DataFrame", "summary"), ("jensenshannon(r", "js"), ("def centroid", "voice")]:
    exec(cell(mark), ns)
    print(ns[show], "\n")
exec(cell('ev.to_csv("panel_eval_by_cell.csv"').rsplit("print(", 1)[0], ns)
print("저장:", OUT)
