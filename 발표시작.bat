@echo off
chcp 65001 >nul
title AI Consumer Panel - SLIDES
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py -3
echo [발표 시작] 슬라이드 + 대시보드(한 화면). 끝낼 때는 이 창에서 아무 키나 누르세요.
%PY% -P -X utf8 tools\refresh_slides.py
%PY% -P -X utf8 tools\demo_local.py --open slides/ %*
pause
