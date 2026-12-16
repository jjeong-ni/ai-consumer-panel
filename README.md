# AI 소비자 패널 (AI전략마케팅 텀프로젝트 · 주제 C · 화장품)

| 폴더/파일 | 담당 | 하는 일 |
|---|---|---|
| `01_리뷰분석_세그먼트.ipynb` | 정은 | **세포라판** 리뷰 → 80/20 분할 → 토픽·감성 → 피부 타입 세그먼트 → `reviews_labeled.csv` |
| `03_가상패널_검증.ipynb` | 정은 | **세포라판** 페르소나 카드 → 가상 패널 → holdout 실제 리뷰와 비교(MAE·JS·말투) → 결과 파일 |
| `01_리뷰분석_세그먼트_한국.ipynb` | 정은 | **한국판** 한국어 화장품 리뷰 → 피부 타입(본문에서) → BERTopic(다국어) + Claude 라벨 + LLM 감성 → `personas_ko.json` |
| `03_가상패널_검증_한국.ipynb` | 정은 | **한국판** 카테고리 × 피부 타입 패널(한국어·원화) → JS·말투·키워드 검증 + 한국 제품 컨셉 시연 |
| `tools/korea_prepare.py` | | 한국 리뷰(공개 데이터·우리가 모은 CSV)를 표준 형식으로 + 본문에서 피부 타입 찾기 |
| `tools/review_analysis_ko.py` | | 한국판 기준선(이 PC에서, API 없이) → `results_ko/` |
| `tools/rating_from_sephora.py` | | 한국 리뷰에 **세포라 기준 별점** 추정 (비슷한 세포라 리뷰 20개의 별점 평균) → `results_ko/별점추정_요약.md` |
| `조사가이드_나연.md` · `조사/` | 나연 | **조사 담당** — 선행연구·한국 시장·업계 사례·데이터 근거·한계 (나연 + 나연의 Claude) |
| `results/` | | 노트북 03 결과물을 여기에 넣는다 (personas_auto.json, panel_*.csv) |
| `web/` | 정은 | ✅ **Vercel 판 = 최종(발표·시연·제출)** — HTML 대시보드 + 파이썬 서버 함수(`api/`) · https://ai-consumer-panel.vercel.app |
| ↳ 합친 패널(12/15) | 정은 | 세포라판·한국판 전환을 없애고 **패널 하나**로 합침(세포라 + 한국 리뷰를 함께 근거로, 한국어·원화). 한국 페르소나 `web/data/personas_ko.json` = `results_ko/personas_ko.json` 복사(`tools/sync.py`가 함께 복사) |
| ↳ 나이대 패널(12/15) | 정은 | 피부 타입별 / **나이대별** 전환. 세포라 리뷰 중 본문에 자기 나이를 밝힌 7,455건으로 10·20대/30대/40대/50대 이상 페르소나(`tools/age_personas.py` → `web/data/personas_age.json`, API 안 씀). 12/16 채점(`tools/panel_check_live.py`, 구독 63회, `results/panel_live_summary.json`): 합친 패널 별점 오차 0.61(근거 없는 AI 0.68, 평균값 0.28), 나이대 1.29(1.35, 0.19). 주제 비중 차이는 합친 0.27(근거 없는 AI 0.21), 나이대 0.24(0.23)로 근거 없는 AI보다 낫지 않음 → 결과는 '조사에서 확인할 우려 후보'로만 쓴다 |
| `hf/` | 정은 | (참고용) **Hugging Face/Streamlit 판** — 10주차 방식으로도 구현해 봤다는 정도. Streamlit Community Cloud에 올라가 있음. 새 기능은 넣지 않음 |
| `presenter/presenter.html` | 정은 | 발표자 화면 (6분 30초 타이머 · 대본 · 클릭 안내 · 플랜 B), 인터넷 불필요 |
| `tools/sync.py` | | `results/` → `web/data`, `hf/src/data` 로 복사·변환 + 단계별 코드(code_steps.json) 생성 |
| `tools/build_offline.py` | | `dist/` 에 USB용 파일 2개: 대시보드_오프라인.html, 발표자화면.html |

## 분석·검증 노트북: 세포라판 vs 한국판
| | 세포라판 (메인 검증) | 한국판 (한국 적용) |
|---|---|---|
| 데이터 | 세포라 스킨케어 리뷰 80만 건, CC BY 4.0 | HF 공개 한국어 화장품 리뷰 4.5만 건(라이선스 표기 없음 → 수업 과제용) 또는 우리가 모은 CSV |
| 피부 타입 | 리뷰어가 고른 칸 | 본문에 직접 쓴 사람만(약 7%, 3,284건) |
| 정답(별점·제품) | 있음 → 평점 MAE까지 검증 | 없음 → 토픽 JS·말투·키워드로 검증 |
| 쓰임 | "방법이 맞다"를 증명 | "한국 제품에도 같은 코드가 돈다"를 보여 줌 + 한국어 라이브 시연 |

올리브영·화해·글로우픽 직접 크롤링은 하지 않았다: 올리브영은 봇 차단 화면, 화해·글로우픽은 robots.txt가 리뷰 API(`/api`)를 막는다.
더 큰 공식 데이터가 필요하면 **AI Hub '속성기반 감정분석 데이터'**(화장품 도메인 포함, 회원가입·신청 필요)를 받아 `tools/korea_prepare.py --csv`로 넣는다.

## 순서
1. 노트북 01 → `reviews_labeled.csv` → 노트북 03을 Colab에서 실행 (Secrets에 `ANTHROPIC_API_KEY` 직접 등록)
2. 노트북 03 결과물을 `results/`에 넣고: `python tools/sync.py`
3. 배포: **Vercel(`web/`)** — 환경변수:
   - `ANTHROPIC_API_KEY` (필수)
   - `DEMO_PASSCODE` (공개 주소에서 아무나 AI 요금을 못 쓰게)
   - `GITHUB_TOKEN`, `GITHUB_REPO` (테스트할 때마다 `runs/`에 기록 커밋 — 선택)
4. 발표 전: 라이브 결과 1~2개를 `web/data/demo_results.json`에 저장 → `python tools/build_offline.py` → `dist/`를 USB에 복사

## 배포 현황 (12-08)
- 코드: GitHub `jjeong-ni/ai-consumer-panel` (**공개**). `main`에 push하면 Vercel이 자동 배포
- 테스트 기록: 같은 저장소의 **`runs` 브랜치**에 쌓인다 (이 브랜치는 배포 안 함 → 기록할 때마다 재배포되지 않음)
- Vercel: 프로젝트 `ai-consumer-panel`, Root Directory = `web`, 공통 로직은 `web/panel_core.py`
- **12-09 확정: 최종은 Vercel판.** 발표 표현(팀 카톡 12/8): "**교수님이 보여주신 HF 앱을 기반으로, 제약을 보완해 Vercel로 만든 것**" — HF 무료는 만든 사람 PC에서만 보이고 공유하려면 유료(Docker Space = PRO). Hugging Face/Streamlit판은 "HF 방식으로도 구현해 보았다" 참고용 (Streamlit Community Cloud에 올림)
- 🎨 팀 컬러 = **민트**(12/8 카톡). 대시보드·발표자 화면 `--accent: #1b8574`(흰 글씨 대비 4.5:1) — 지민이 정확한 색코드를 주면 `web/index.html` 12번째 줄 한 줄만 바꾼다

## 디자인
- 팀 메인 컬러: `web/index.html`의 `--accent`, `hf/src/streamlit_app.py`의 `ACCENT`, `presenter.html`의 `--accent`

## 주의
- 이 PC(스마트 앱 컨트롤 켜짐)에서는 pandas가 막혀 Streamlit이 로컬로 안 돈다 → HF는 배포해서 확인
- 키·토큰은 코드·문서·카톡에 쓰지 말 것. 서버 환경변수에만.
- 지금 `web/data`, `hf/src/data`에는 **화면 확인용 가짜 데이터(MOCK)**가 들어 있다 — 화면 상단 경고가 뜨는 동안은 발표에 쓰지 말 것
