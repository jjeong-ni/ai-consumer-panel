"""AI 소비자 패널 — 발표 시연용 대시보드.

실행:  streamlit run streamlit_app.py
필요 파일(data/): 노트북 03 결과물 — personas.json(또는 personas_auto.json),
                 panel_summary.csv, panel_topic_js.csv, panel_eval_by_cell.csv
API 키: 환경변수 ANTHROPIC_API_KEY 또는 .streamlit/secrets.toml (깃·문서에 올리지 말 것)
"""
import json
import time

import altair as alt
import pandas as pd
import streamlit as st

import panel  # 공통 로직 (web/api/_panel.py 와 같은 파일 — sync.py 가 복사)
from panel import DATA, list_runs, run_panel, save_run, storage_on
CACHE = DATA / "demo_cache.json"

SKIN = {  # 표시 이름 · 색
    "dry": ("건성", "#c0846a"),
    "oily": ("지성", "#5b8a72"),
    "combination": ("복합성", "#7d6ca8"),
    "normal": ("중성", "#4f7cac"),
}
ACCENT = "#b5543c"          # 🎨 팀 메인 컬러가 정해지면 여기 한 줄만 바꾼다
CONTROL_COLOR = "#9a9a9a"

st.set_page_config(page_title="AI 소비자 패널", page_icon="🧴", layout="wide")
st.markdown(
    """
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');
html, body, [class*="css"], .stMarkdown, button, input, textarea { font-family: Pretendard, sans-serif !important; }
.block-container { padding-top: 2rem; max-width: 1240px; }
h1 { font-weight: 700; letter-spacing: -0.02em; }
.sub { color: #6b6460; margin-top: -0.6rem; margin-bottom: 1.2rem; }
.card { border: 1px solid #ebe6e1; border-radius: 14px; padding: 18px 18px 14px; background: #fff; height: 100%; }
.card .tag { display:inline-block; font-size: 13px; font-weight: 600; color:#fff; padding: 3px 10px; border-radius: 999px; }
.card .big { font-size: 34px; font-weight: 700; letter-spacing: -0.02em; margin: 8px 0 0; }
.card .muted { color:#857d77; font-size: 13px; }
.chip { display:inline-block; background:#f5f1ed; border-radius: 6px; padding: 2px 8px; margin: 2px 4px 2px 0; font-size: 12.5px; color:#4a4440; }
.quote { border-left: 3px solid #e3dcd5; padding: 4px 0 4px 10px; margin: 8px 0; font-size: 13.5px; color:#3d3834; line-height: 1.5; }
.stars { color: #d4a24c; letter-spacing: 1px; }
.kpi { font-size: 13px; color:#857d77; }
.kpi b { display:block; font-size: 26px; color:#2a2522; font-weight:700; }
.step { border:1px solid #ebe6e1; border-radius: 12px; padding: 12px 14px; background:#fbf9f7; font-size: 13.5px; height:100%; }
.step b { display:block; font-size: 15px; margin-bottom: 4px; }
.easy { background:#fff6ef; border:1px solid #f3dccb; border-radius:12px; padding:12px 14px; font-size:15px; line-height:1.55; margin-bottom:8px; }
.flowrow { display:flex; align-items:center; gap:6px; margin: 6px 0 18px; flex-wrap: wrap; }
.flow { padding:8px 12px; border-radius:10px; background:#f5f1ed; color:#857d77; font-size:13.5px; font-weight:600; }
.flow.on { background:{ACCENT}; color:#fff; }
.arrow { color:#c9c1ba; }
</style>
""".replace("{ACCENT}", ACCENT),
    unsafe_allow_html=True,
)


# ---------- 데이터 ----------
@st.cache_data
def load():
    personas = panel.PERSONAS
    def csv(name, **kw):
        f = DATA / name
        return pd.read_csv(f, **kw) if f.exists() else None
    return personas, csv("panel_summary.csv", index_col=0), csv("panel_topic_js.csv", index_col=0), csv("panel_eval_by_cell.csv")


PERSONAS, SUMMARY, JS, EVAL = load()


def stars(x: float) -> str:
    full = int(round(x))
    return "★" * full + "☆" * (5 - full)


def skin_label(s):
    return SKIN.get(s, (s, "#666"))[0]


def skin_color(s):
    return SKIN.get(s, (s, "#666"))[1]


# ---------- 머리말 ----------
st.markdown("# 🧴 AI 소비자 패널")
st.markdown(
    '<div class="sub">실제 세포라 스킨케어 리뷰로 만든 피부 타입별 가상 소비자에게, 출시 전 제품 반응을 미리 묻는다</div>',
    unsafe_allow_html=True,
)

if (DATA / "MOCK").exists():
    st.warning("⚠️ 화면 확인용 가짜 데이터입니다. 실제 분석 결과가 아닙니다 — 노트북 결과물로 교체하세요.")

if not PERSONAS:
    st.warning("`data/` 폴더에 노트북 결과물(personas_auto.json 등)을 넣어 주세요. 노트북 03을 먼저 돌리면 생깁니다.")
    st.stop()

k1, k2, k3, k4 = st.columns(4)
n_reviews = sum(p["n_reviews"] for p in PERSONAS.values())
k1.markdown(f'<div class="kpi">학습에 쓴 실제 리뷰<b>{n_reviews:,}건</b></div>', unsafe_allow_html=True)
k2.markdown(f'<div class="kpi">가상 패널<b>{len(PERSONAS)}개 피부 타입</b></div>', unsafe_allow_html=True)
if SUMMARY is not None:
    p, c = SUMMARY.iloc[0]["평점 MAE"], SUMMARY.iloc[1]["평점 MAE"]
    k3.markdown(f'<div class="kpi">평점 오차 (패널 / 대조군)<b>{p:.2f} / {c:.2f}</b></div>', unsafe_allow_html=True)
if EVAL is not None:
    k4.markdown(f'<div class="kpi">검증한 제품×피부타입<b>{EVAL[["product_id","skin_type"]].drop_duplicates().shape[0]}칸</b></div>', unsafe_allow_html=True)

tab0, tab1, tab2, tab3, tab4, tab5 = st.tabs(["⚙️ 작동 원리 · 코드", "👥 패널 소개", "📏 얼마나 맞나 (검증)", "🎬 라이브 테스트", "📚 테스트 기록", "🏢 회사에서 쓰는 법"])

# ---------- 탭 0: 단계를 누르면 그 단계의 실제 코드 ----------
with tab0:
    STEPS = json.loads((DATA / "code_steps.json").read_text(encoding="utf-8"))
    st.markdown("#### 단계를 누르면, 그 단계에서 실제로 돌린 코드가 나옵니다")
    names = list(STEPS)
    choice = st.radio("단계", names, horizontal=True, label_visibility="collapsed")
    step = STEPS[choice]
    # 흐름 띠: 지금 단계만 진하게
    flow = "".join(
        f'<div class="flow {"on" if n == choice else ""}">{n}</div>' + ('<div class="arrow">→</div>' if i < len(names) - 1 else "")
        for i, n in enumerate(names)
    )
    st.markdown(f'<div class="flowrow">{flow}</div>', unsafe_allow_html=True)

    left, right = st.columns([1, 1.6])
    with left:
        st.markdown(f'<div class="easy">💡 <b>쉽게 말하면</b><br>{step["easy"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="step"><b>하는 일</b>{step["what"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="step" style="margin-top:8px"><b>왜 이렇게?</b>{step["why"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div style="margin-top:8px"><span class="chip">📂 {step["where"]}</span> <span class="chip">🎓 {step["ref"]}</span></div>',
                    unsafe_allow_html=True)
        ex = step["example"]
        st.caption("데이터가 이렇게 바뀐다 (모양 예시 — 실제 값 아님)")
        st.dataframe(pd.DataFrame(ex[1:], columns=ex[0]), hide_index=True, use_container_width=True)
    with right:
        st.markdown("**실제 코드**")
        st.code(step["code"], language="python", line_numbers=True)

# ---------- 탭 1: 페르소나 카드 ----------
with tab1:
    cols = st.columns(len(PERSONAS))
    for col, (seg, card) in zip(cols, PERSONAS.items()):
        chips = "".join(f'<span class="chip">{t} {v:.0%}</span>' for t, v in list(card["top_topics"].items())[:4])
        quote = card["sample_reviews"][0] if card["sample_reviews"] else ""
        col.markdown(
            f"""<div class="card">
<span class="tag" style="background:{skin_color(seg)}">{skin_label(seg)} · {seg}</span>
<div class="big">{card['avg_rating']:.2f}<span class="stars" style="font-size:18px"> {stars(card['avg_rating'])}</span></div>
<div class="muted">추천률 {card['recommend_rate']:.0%} · 평균가 ${card['avg_price_usd']:.0f} · 리뷰 {card['n_reviews']:,}건</div>
<div style="margin-top:10px">{chips}</div>
<div class="quote">“{quote[:220]}{'…' if len(quote) > 220 else ''}”</div>
</div>""",
            unsafe_allow_html=True,
        )

# ---------- 탭 2: 검증 ----------
with tab2:
    if SUMMARY is None:
        st.info("노트북 03의 검증 결과(panel_summary.csv 등)를 data/에 넣으면 여기에 나옵니다.")
    else:
        st.markdown("#### 처음 보는 제품에 대해, 가상 패널의 평점은 실제 소비자와 얼마나 가까웠나")
        s = SUMMARY.reset_index().rename(columns={"index": "방식"})
        s["방식"] = ["페르소나 패널", "대조군 AI (근거 없음)", "기준선 (평균값 찍기)"][: len(s)]
        c1, c2 = st.columns(2)
        bar = lambda col, title: (
            alt.Chart(s).mark_bar(cornerRadiusEnd=4, height=28)
            .encode(x=alt.X(f"{col}:Q", title=title), y=alt.Y("방식:N", sort=None, title=None),
                    color=alt.Color("방식:N", scale=alt.Scale(range=[ACCENT, CONTROL_COLOR, "#d8d2cc"]), legend=None),
                    tooltip=["방식", alt.Tooltip(f"{col}:Q", format=".3f")])
            .properties(height=170)
        )
        c1.altair_chart(bar("평점 MAE", "평점 오차 MAE (낮을수록 실제와 가까움)"), use_container_width=True)
        c2.altair_chart(bar("추천률 오차", "추천률 오차 (낮을수록 좋음)"), use_container_width=True)

        if JS is not None:
            st.markdown("#### 무엇을 말하는가 — 토픽 분포 거리 (Jensen-Shannon, 0 = 실제와 같음)")
            j = JS.drop(index="평균", errors="ignore").reset_index().melt(id_vars=JS.index.name or "index", var_name="mode", value_name="JS")
            j.columns = ["skin_type", "mode", "JS"]
            j["피부타입"] = j.skin_type.map(skin_label)
            j["방식"] = j["mode"].map({"persona": "페르소나 패널", "control": "대조군 AI"})
            st.altair_chart(
                alt.Chart(j).mark_bar(cornerRadiusEnd=3)
                .encode(x=alt.X("피부타입:N", title=None), xOffset="방식:N", y=alt.Y("JS:Q", title="JS 거리"),
                        color=alt.Color("방식:N", scale=alt.Scale(range=[ACCENT, CONTROL_COLOR]), legend=alt.Legend(orient="top", title=None)),
                        tooltip=["피부타입", "방식", alt.Tooltip("JS:Q", format=".3f")])
                .properties(height=260),
                use_container_width=True,
            )
        if EVAL is not None:
            with st.expander("칸별 상세 (제품 × 피부 타입)"):
                show = EVAL.pivot_table(index=["product_name", "skin_type"], columns="mode", values="syn_rating").join(
                    EVAL.groupby(["product_name", "skin_type"]).real_rating.first())
                st.dataframe(show.round(2).rename(columns={"persona": "패널 평점", "control": "대조군 평점", "real_rating": "실제 평점"}),
                             use_container_width=True)

# ---------- 탭 3: 라이브 ----------
def show_results(product, res):
    st.markdown(f"#### {product['product_name']} · {product['brand_name']} · ${product['price_usd']}")
    segs = [s for s in res if s != "control"] + (["control"] if "control" in res else [])
    cols = st.columns(len(segs))
    rows = []
    for col, seg in zip(cols, segs):
        revs = res[seg]
        if not revs:
            col.warning("응답 없음")
            continue
        avg = sum(r["rating"] for r in revs) / len(revs)
        rec = sum(r["recommend"] for r in revs) / len(revs)
        name, color = ("대조군 AI", CONTROL_COLOR) if seg == "control" else (skin_label(seg), skin_color(seg))
        quotes = "".join(f'<div class="quote"><span class="stars">{stars(r["rating"])}</span><br>{r["review"]}</div>' for r in revs)
        col.markdown(
            f"""<div class="card"><span class="tag" style="background:{color}">{name}</span>
<div class="big">{avg:.1f}<span class="stars" style="font-size:18px"> {stars(avg)}</span></div>
<div class="muted">추천 {rec:.0%} · {len(revs)}명 응답</div>{quotes}</div>""",
            unsafe_allow_html=True,
        )
        rows.append({"패널": name, "평균 평점": avg, "color": color})
    if rows:
        d = pd.DataFrame(rows)
        st.altair_chart(
            alt.Chart(d).mark_bar(cornerRadiusEnd=4, height=26)
            .encode(x=alt.X("평균 평점:Q", scale=alt.Scale(domain=[1, 5])), y=alt.Y("패널:N", sort=None, title=None),
                    color=alt.Color("color:N", scale=None))
            .properties(height=40 * len(d)),
            use_container_width=True,
        )


with tab3:
    st.markdown("#### 새 제품 컨셉을 넣으면, 피부 타입별 가상 소비자가 바로 반응합니다")
    with st.form("concept"):
        c1, c2, c3 = st.columns([3, 1.2, 0.8])
        name = c1.text_input("제품 컨셉 (영어 권장 — 리뷰 데이터가 영어)",
                             "Ceramide Barrier Gel Cream – lightweight, fragrance-free, 50ml")
        brand = c2.text_input("브랜드", "NewBrand")
        price = c3.number_input("가격($)", 5, 300, 38)
        c4, c5 = st.columns([1, 3])
        k = c4.slider("타입당 응답 수", 1, 5, 3)
        with_control = c5.checkbox("대조군 AI(리뷰 근거 없음)도 같이 보기", value=True)
        tester = c4.text_input("테스터 이름(기록용)", "")
        go = st.form_submit_button("패널에게 묻기 ▶", type="primary")

    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else []
    if go:
        product = {"product_name": name, "brand_name": brand, "price_usd": price}
        t0 = time.time()
        try:
            with st.spinner("가상 소비자들이 제품을 써 보는 중…"):
                res = run_panel(product, k, with_control)
            st.caption(f"응답 {time.time() - t0:.1f}초")
            show_results(product, res)
            if storage_on():
                try:
                    ts = save_run(product, res, tester)
                    st.success(f"📚 GitHub에 기록했어요 (runs/{ts}.json) — '테스트 기록' 탭에서 볼 수 있어요")
                    st.cache_data.clear()
                except Exception as e:
                    st.warning(f"기록 저장 실패({type(e).__name__}) — 결과 화면은 그대로 쓸 수 있어요")
            cache.append({"product": product, "results": res})
            CACHE.write_text(json.dumps(cache[-20:], ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:  # 현장 네트워크가 끊겨도 발표가 멈추지 않게
            st.error(f"API 호출 실패: {type(e).__name__}. 아래 '미리 돌려 둔 결과'로 이어서 보여 주세요.")

    if cache:
        with st.expander("📦 미리 돌려 둔 결과 (네트워크가 안 될 때)"):
            pick = st.selectbox("결과 선택", range(len(cache)), format_func=lambda i: cache[i]["product"]["product_name"])
            show_results(cache[pick]["product"], cache[pick]["results"])


# ---------- 탭 4: 테스트 기록 (GitHub에 쌓인 것) ----------
@st.cache_data(ttl=60)
def runs_cached():
    return list_runs()


with tab4:
    if not storage_on():
        st.info("GitHub 저장소가 연결되면(환경변수 GITHUB_TOKEN · GITHUB_REPO) 테스트할 때마다 여기에 기록이 쌓입니다.")
    else:
        runs = runs_cached()
        st.markdown(f"#### 지금까지 테스트한 컨셉 {len(runs)}개 — 한 번 돌릴 때마다 GitHub에 커밋 1개")
        if runs:
            rows = []
            for r in runs:
                for seg, v in r["summary"].items():
                    rows.append({"컨셉": r["product"]["product_name"][:40], "패널": "대조군 AI" if seg == "control" else skin_label(seg),
                                 "평균 평점": v["avg_rating"], "추천률": v["recommend_rate"], "시간": r["time"], "테스터": r["tester"]})
            d = pd.DataFrame(rows)
            st.altair_chart(
                alt.Chart(d[d["패널"] != "대조군 AI"]).mark_circle(size=140)
                .encode(x=alt.X("평균 평점:Q", scale=alt.Scale(domain=[1, 5])), y=alt.Y("컨셉:N", title=None),
                        color=alt.Color("패널:N", scale=alt.Scale(domain=[v[0] for v in SKIN.values()], range=[v[1] for v in SKIN.values()])),
                        tooltip=["컨셉", "패널", "평균 평점", "추천률", "시간"])
                .properties(height=max(160, 34 * d["컨셉"].nunique())),
                use_container_width=True,
            )
            st.dataframe(pd.DataFrame([{"시간": r["time"], "컨셉": r["product"]["product_name"], "가격": r["product"]["price_usd"],
                                        "테스터": r["tester"], "GitHub": r["url"]} for r in runs]),
                         hide_index=True, use_container_width=True, column_config={"GitHub": st.column_config.LinkColumn()})

# ---------- 탭 5: 회사에서 쓰는 법 ----------
with tab5:
    st.markdown("#### 브랜드 팀은 이렇게 씁니다 — 설문·FGI 전에 '거를 컨셉'을 먼저 거른다")
    flow = [
        ("① 컨셉 작성", "기획자가 신제품 컨셉 문구·가격을 적는다", "브랜드 기획"),
        ("② 패널 테스트", "피부 타입 4개 패널이 30초 안에 반응", "이 대시보드"),
        ("③ 자동 기록", "누가·언제·무엇을 돌렸는지 GitHub에 커밋", "테스트 기록 탭"),
        ("④ 컨셉 비교", "여러 안을 한 화면에서 비교, 약한 안 탈락", "회의"),
        ("⑤ 실제 조사", "살아남은 1~2안만 설문·FGI (비용·시간 절감)", "리서치"),
        ("⑥ 재학습", "출시 후 실제 리뷰로 다시 검증·페르소나 갱신 (월 1회)", "12주차 월간 자동화"),
    ]
    cols = st.columns(len(flow))
    for col, (t, d, who) in zip(cols, flow):
        col.markdown(f'<div class="step"><b>{t}</b>{d}<div style="margin-top:6px"><span class="chip">{who}</span></div></div>', unsafe_allow_html=True)
    st.markdown("""
**왜 GitHub에 쌓나?**
- 회사에서는 "그때 그 컨셉, 누가 어떤 조건으로 테스트했지?"를 나중에 다시 찾는 일이 많다 → 커밋 = 자동 업무 기록
- 기록이 쌓이면 *AI 패널 점수가 높았던 컨셉이 실제 출시 후에도 잘 됐는지* 비교할 수 있다 → 패널 자체를 계속 검증
- 코드도 같은 저장소에 있어, 프롬프트를 바꾸면 언제 무엇이 바뀌었는지 남는다

**한계도 같이 적어 둔다 (꼼꼼함 포인트)**
- 패널은 *세포라 영어 리뷰어*를 닮았다 → 한국 시장에 쓰려면 올리브영·화해 리뷰로 다시 만들어야 한다
- 실제 조사를 *대체*하지 않고, 조사 전에 *거르는* 용도다
""")
