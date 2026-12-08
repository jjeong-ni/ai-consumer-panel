---
title: AI Consumer Panel
emoji: 🧴
colorFrom: red
colorTo: yellow
sdk: docker
app_port: 8501
tags:
- streamlit
pinned: false
short_description: Skin-type consumer panels built from real Sephora reviews
license: mit
---

# AI 소비자 패널

실제 세포라 스킨케어 리뷰(Kaggle, CC BY 4.0)로 만든 피부 타입별 가상 소비자 패널.
출시 전 제품 컨셉을 넣으면 패널이 평점·추천·리뷰로 반응하고, 숨겨 둔 실제 리뷰로 정확도를 검증한다.

- 배포 틀: AI전략마케팅 10주차 Hugging Face 템플릿 (Dockerfile + `src/streamlit_app.py`)
- Space Secrets: `ANTHROPIC_API_KEY` (필수), `GITHUB_TOKEN`·`GITHUB_REPO` (테스트 기록 쌓기, 선택)
