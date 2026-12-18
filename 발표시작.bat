@echo off
chcp 65001 >nul
title AI Consumer Panel - PRESENTATION
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py -3
echo [Start] Slides + live dashboard. F = fullscreen, D = dashboard/capture, press any key here to quit.
%PY% -P -X utf8 tools\refresh_slides.py
%PY% -P -X utf8 tools\demo_local.py --open slides/ %*
pause
