# AI 소비자 패널 — Claude 작업 안내 (팀원 누구의 Claude든 이 파일을 먼저 읽는다)

경희대 AI전략마케팅(장운덕 교수) 텀프로젝트, **주제 C: AI 소비자 패널**. 팀 3명: **정은 = 코드 실행·대시보드·발표·시연 전부**, **나연 = 조사**(`조사가이드_나연.md` → `조사/` 폴더), 지민 = PPT·디자인.

> 🔎 **나연의 Claude라면**: 조사만 한다. 노트북 실행·API 호출·코드 수정은 하지 않는다. `조사/README.md` 순서대로, 모든 숫자에 출처, 확인 못 한 건 "확인 못 함".
15주차(12/12) 문서 제출, 16주차(12/19) 발표 7분(PPT + 라이브 시연 + **각자 만든 코드 설명**).
> 팀 카톡 결정(12/7~9): PPT 본편 **3~5장**(시연·코드 설명이 메인, `PPT_구성안.md`) · 최종 **Vercel**("교수님 HF 앱 기반 + 제약 보완") · 팀 컬러 **민트**(`--accent`) · 지민에게 결과 전달 **12/10(수) 저녁** · 팀명 미정

## 꼭 지킬 것
- 주제는 **화장품**. 호텔·TripAdvisor 예시는 쓰지 않는다(그건 교수님 실습 예제).
- **API 키·토큰을 코드·문서·채팅에 쓰지 않는다.** Colab은 🔑 Secrets의 `ANTHROPIC_API_KEY`, 서버는 환경변수.
- Claude API를 부르는 실행은 **돈이 든다** → 실행 전에 예상 호출 수·비용을 사람에게 말하고 확인받는다. 노트북마다 `cost_report()`가 있다.
- 저장소는 **공개**다. 리뷰 원문 대량 파일(`raw_data/`, `results_ko/*.csv`)은 올리지 않는다(.gitignore). 개인정보도 쓰지 않는다.
- 사이트 크롤링은 하지 않는다: 올리브영은 봇 차단, 화해·글로우픽은 robots.txt가 리뷰 API를 막는다. 데이터는 공개 데이터셋·AI Hub·팀이 직접 모은 설문으로.
- 교수님 수업 방식에 맞춘다: 13주차(BERTopic + LLM 라벨링 + 코드 검증 + KPI PASS/FAIL), 14주차(Ch11 브랜드 보이스 임베딩 = 말투 유사도, 3계층 통제).

## 데이터 두 종류 (대시보드는 하나로 합침)
> **12/15**: 대시보드·라이브 테스트는 세포라판/한국판을 나누지 않는다. 패널 하나가 세포라 리뷰(별점·관심사) + 한국 리뷰(말투·관심사)를 함께 근거로 쓴다(`web/panel_core.py`). 민감성은 세포라에 분류가 없어 한국 리뷰만. 화면 오른쪽 위에서 **피부 타입별 / 나이대별**을 고른다. 나이대 패널(10·20대/30대/40대/50대 이상)은 세포라 리뷰 중 본문에 자기 나이를 밝힌 7,455건만 근거(`tools/age_personas.py`)이다. 12/16 채점(`tools/panel_check_live.py`, 구독 63회, `results/panel_live_summary.json`): 합친 패널 별점 오차 0.61(근거 없는 AI 0.68, 평균값 0.28), 나이대 1.29(1.35, 0.19). 주제 비중 차이는 합친 0.27(근거 없는 AI 0.21), 나이대 0.24(0.23)로 근거 없는 AI보다 낫지 않음 → 결과는 '조사에서 확인할 우려 후보'로만 쓴다. 나이대 프롬프트에는 별점 분포를 주지 않는다(주면 제품과 상관없이 4.12점으로 베낀다, 12/15 확인). 아래 표는 **분석·검증 노트북** 구분이고, 별점 채점(0.62 등)은 합치기 전 세포라 패널(팀당 5명)로 한 것이다.

| | 세포라판 | 한국판 |
|---|---|---|
| 노트북 | `01_리뷰분석_세그먼트.ipynb` → `03_가상패널_검증.ipynb` | `01_리뷰분석_세그먼트_한국.ipynb` → `03_가상패널_검증_한국.ipynb` |
| 데이터 | HF `eyachawechi/my-sephora-data`(Kaggle nadyinky 미러, CC BY 4.0) | HF `je1lee/aspect_with_reason_cosmetics_v0.1`(한국어 4.5만 건, 속성 라벨 O, 별점·제품명 X) 또는 `OWN_CSV` |
| 피부 타입 | `skin_type` 열 | 본문에서 찾기(`tools/korea_prepare.py`의 규칙, 머리·면도 제품 제외) |
| 별점 | 리뷰어가 준 별점 | **세포라 기준 추정**: 의미가 가장 비슷한 세포라 리뷰 20개의 별점 평균(다국어 임베딩 kNN) — `tools/rating_from_sephora.py` |
| 검증 | 평점 MAE + 토픽 JS + 말투 유사도 | 토픽 JS + 말투 유사도 + 피부 타입 키워드 비율 |
| 결과 | `results/` | `results_ko/` |

한국판 노트북은 `tools/make_korea_notebooks.py`가 만든다 → **노트북을 고칠 땐 이 생성기를 고치고 다시 실행**(`python -X utf8 tools/make_korea_notebooks.py`)해야 두 곳이 어긋나지 않는다.

## 이 PC 밖(다른 노트북·Colab)에서 처음 할 일
1. `git clone https://github.com/jjeong-ni/ai-consumer-panel.git`
2. 파이썬 3.10+ 에서 `pip install pandas scikit-learn scipy tabulate fastparquet huggingface_hub`
3. 공개 데이터 받기 → 표준 형식:
   ```
   python -c "from huggingface_hub import hf_hub_download as d; [d('je1lee/aspect_with_reason_cosmetics_v0.1', f'data/{s}-00000-of-00001.parquet', repo_type='dataset', local_dir='raw_data/korea_hf') for s in ['train','validation']]"
   python tools/korea_prepare.py --hf raw_data/korea_hf/data
   python tools/review_analysis_ko.py        # API 없이 기준선 → results_ko/분석요약_한국.md
   ```
4. GPU·API가 필요한 본 분석은 Colab에서 `01_리뷰분석_세그먼트_한국.ipynb` (런타임 T4, Secrets에 키).

## 새 한국 데이터를 넣을 때
- CSV 열 이름만 맞추면 된다: `python tools/korea_prepare.py --csv 파일.csv --map "리뷰내용=review_text,별점=rating,피부타입=skin_type,상품명=product_name"`
- 필수는 `review_text` 하나. `rating`이 있으면 노트북이 자동으로 별점 비교(정확도·MAE)까지 한다. `skin_type`이 있으면 본문 추정 대신 그걸 쓴다.
- 팀 설문으로 모을 땐 `data_templates/korea_reviews_template.csv` 형식.

## 파일 지도
- ✅ **최종 = `web/` Vercel 대시보드**(https://ai-consumer-panel.vercel.app) — 새 기능은 여기에만. `hf/src/` Streamlit판은 "HF 방식으로도 구현해 봄" 참고용(손대지 않아도 됨). `presenter/` 발표자 화면
- **발표 당일(12/19)**: 정은 노트북 → 빔(PPT + `시연시작.bat` = `tools/demo_local.py`, localhost:8770, Claude 구독으로 호출·API 요금 0원) / 학교 컴퓨터 → 대본 https://ai-consumer-panel.vercel.app/presenter.html. 대본은 `presenter/presenter.html`만 고치고 `python tools/build_offline.py` 실행(→ `web/presenter.html`, `dist/` 복사). 라이브 테스트 = **기획안 넣기**(파일 .docx·.pptx·.pdf·.txt → `api/brief`가 항목·마케팅 질문 3개 채움, AI 없으면 "항목: 값" 줄로 채움) → 패널 테스트 시작. 시연용 가상 기획안 6개 `web/samples/`(생성기 `tools/make_sample_briefs.py`, 회사 자료 아님). 저장 결과는 `web/data/demo_results.json`(12/10 실제 실행 2개 + 12/12 `tools/make_demo_set.py`로 구독 실행한 16개, 공개 주소·QR 방문자는 입력과 가장 비슷한 저장 결과를 본다)
- `tools/sync.py` `results/` → 대시보드 데이터. ⚠️ 실데이터가 준비되기 전에 돌리면 MOCK 표시가 지워진다
- `수정할점_신규강의.md` 13·14주차 수업 반영 목록, `WORKLOG.md` 작업 기록
