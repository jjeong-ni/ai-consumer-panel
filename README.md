# AI 소비자 패널 (AI전략마케팅 텀프로젝트 · 주제 C · 화장품)

| 폴더/파일 | 담당 | 하는 일 |
|---|---|---|
| `01_리뷰분석_세그먼트.ipynb` | 나연 | 세포라 리뷰 → 80/20 분할 → 토픽·감성 → 피부 타입 세그먼트 → `reviews_labeled.csv` |
| `03_가상패널_검증.ipynb` | 정은 | 페르소나 카드 → 가상 패널 → holdout 실제 리뷰와 비교(MAE·JS) → 결과 파일 |
| `results/` | | 노트북 03 결과물을 여기에 넣는다 (personas_auto.json, panel_*.csv) |
| `web/` | 정은 | **Vercel 판** — HTML 대시보드 + 파이썬 서버 함수(`api/`) |
| `hf/` | 정은 | **Hugging Face 판** — Streamlit (교수님 10주차 Dockerfile 템플릿) |
| `presenter/presenter.html` | 정은 | 발표자 화면 (7분 타이머 · 대본 · 클릭 안내 · 플랜 B), 인터넷 불필요 |
| `tools/sync.py` | | `results/` → `web/data`, `hf/src/data` 로 복사·변환 + 단계별 코드(code_steps.json) 생성 |
| `tools/build_offline.py` | | `dist/` 에 USB용 파일 2개: 대시보드_오프라인.html, 발표자화면.html |

## 순서
1. 나연 노트북 → `reviews_labeled.csv` → 노트북 03을 Colab에서 실행 (Secrets에 `ANTHROPIC_API_KEY` 직접 등록)
2. 노트북 03 결과물을 `results/`에 넣고: `python tools/sync.py`
3. 배포: Vercel(`web/`) 또는 Hugging Face(`hf/`) — 환경변수/Secrets:
   - `ANTHROPIC_API_KEY` (필수)
   - `DEMO_PASSCODE` (공개 주소에서 아무나 AI 요금을 못 쓰게)
   - `GITHUB_TOKEN`, `GITHUB_REPO` (테스트할 때마다 `runs/`에 기록 커밋 — 선택)
4. 발표 전: 라이브 결과 1~2개를 `web/data/demo_results.json`에 저장 → `python tools/build_offline.py` → `dist/`를 USB에 복사

## 배포 현황 (12-08)
- 코드: GitHub `jjeong-ni/ai-consumer-panel` (비공개). `main`에 push하면 Vercel이 자동 배포
- 테스트 기록: 같은 저장소의 **`runs` 브랜치**에 쌓인다 (이 브랜치는 배포 안 함 → 기록할 때마다 재배포되지 않음)
- Vercel: 프로젝트 `ai-consumer-panel`, Root Directory = `web`, 공통 로직은 `web/panel_core.py`
- Hugging Face: Docker Space는 이제 **PRO(유료) 구독**이 있어야 무료 CPU에 올라간다 → 현재 보류. `hf/`는 그대로 둠

## 디자인
- 팀 메인 컬러: `web/index.html`의 `--accent`, `hf/src/streamlit_app.py`의 `ACCENT`, `presenter.html`의 `--accent`

## 주의
- 이 PC(스마트 앱 컨트롤 켜짐)에서는 pandas가 막혀 Streamlit이 로컬로 안 돈다 → HF는 배포해서 확인
- 키·토큰은 코드·문서·카톡에 쓰지 말 것. 서버 환경변수에만.
- 지금 `web/data`, `hf/src/data`에는 **화면 확인용 가짜 데이터(MOCK)**가 들어 있다 — 화면 상단 경고가 뜨는 동안은 발표에 쓰지 말 것
